from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from app.config import settings
from app.models.schemas import (
    CampusAnalysisReport,
    CorrectedEpoch,
    CorsStationSummary,
    FloodScenarioReport,
    NearbySchool,
    PointRole,
    ProcessCampusRequest,
    SurveyWaypointInput,
)
from app.services.campus_analyzer import analyze_campus_geometry
from app.services.cors_ingestor import discover_cors_station
from app.services.evacuation_graph import (
    build_evacuation_graph_and_geojson,
    generate_qgis_qml_style,
)
from app.services.geodesy import haversine_distance_m, make_coordinate_3d
from app.services.rtklib_ppk import run_ppk_postprocessing
from app.services.school_discovery import find_nearby_schools


def run_campus_pipeline(
    request: ProcessCampusRequest,
    cors: Optional[CorsStationSummary] = None,
) -> CampusAnalysisReport:
    active_cors = cors or discover_cors_station(station_id=request.cors_station_id)

    corrected_epochs: List[CorrectedEpoch] = []
    processing_mode = "SCHOOL_FOOTPRINT_SURVEY"

    if request.use_rover_file:
        rover_path = Path(request.use_rover_file)
        if not rover_path.is_absolute():
            rover_path = settings.rover_dir / request.use_rover_file
        if not rover_path.exists():
            raise FileNotFoundError(f"Rover file not found: {rover_path}")
        processing_mode, corrected_epochs = run_ppk_postprocessing(rover_path, active_cors)

    ref_lat = (
        sum(e.lat for e in corrected_epochs) / len(corrected_epochs)
        if corrected_epochs
        else active_cors.location.lat
    )
    ref_lon = (
        sum(e.lon for e in corrected_epochs) / len(corrected_epochs)
        if corrected_epochs
        else active_cors.location.lon
    )

    schools = find_nearby_schools(
        center_lat=active_cors.location.lat,
        center_lon=active_cors.location.lon,
        cors_msl_m=active_cors.location.orthometric_height_m,
        radius_km=12.0,
        water_override_msl_m=request.water_surface_elevation_msl_m,
    )

    selected_school: Optional[NearbySchool] = None
    if request.school_id:
        selected_school = next(
            (s for s in schools if s.school_id == request.school_id), None
        )
    if selected_school is None and schools:
        selected_school = min(
            schools,
            key=lambda s: haversine_distance_m(
                ref_lat, ref_lon, s.centroid.lat, s.centroid.lon
            ),
        )

    if selected_school is None:
        raise ValueError("No nearby schools discovered and no fallback available")

    water_surface = selected_school.nearest_water_body
    if request.water_surface_elevation_msl_m is not None:
        water_surface.water_surface_elevation_msl_m = round(
            request.water_surface_elevation_msl_m, 2
        )

    waypoints: List[SurveyWaypointInput] = list(request.waypoints)
    for idx, ep in enumerate(corrected_epochs):
        if ep.role and ep.label:
            c3d = make_coordinate_3d(
                ep.lat, ep.lon, ellipsoidal_height_m=ep.ellipsoidal_height_m
            )
            md = ep.metadata or {}
            waypoints.append(
                SurveyWaypointInput(
                    point_id=md.get("point_id") or f"gnss_{idx+1:03d}",
                    label=ep.label,
                    role=ep.role,
                    lat=c3d.lat,
                    lon=c3d.lon,
                    ellipsoidal_height_m=c3d.ellipsoidal_height_m,
                    orthometric_height_m=c3d.orthometric_height_m,
                    building_id=md.get("building_id"),
                    floor_number=md.get("floor_number"),
                    width_m=md.get("width_m"),
                    area_sqm=md.get("area_sqm"),
                    capacity=md.get("capacity"),
                    wheelchair_accessible=md.get("wheelchair_accessible", True),
                    timestamp_gps=ep.timestamp_gps,
                )
            )

    has_exits = any(w.role == PointRole.EXIT for w in waypoints)
    has_aps = any(w.role == PointRole.ASSEMBLY_POINT for w in waypoints)
    if not has_exits:
        waypoints.extend(selected_school.exits)
    if not has_aps:
        waypoints.extend(selected_school.assembly_points)

    if request.blocked_exit_ids:
        blocked_set = set(request.blocked_exit_ids)
        for wp in waypoints:
            if wp.role == PointRole.EXIT and wp.point_id in blocked_set:
                wp.is_blocked = True

    (
        campus_poly_wgs,
        dims,
        buildings,
        building_polys,
        exits_metrics,
        assembly_metrics,
    ) = analyze_campus_geometry(
        school=selected_school,
        waypoints=waypoints,
        corrected_epochs=corrected_epochs,
        water_surface=water_surface,
    )

    routes, geojson = build_evacuation_graph_and_geojson(
        school_name=selected_school.name,
        campus_poly_wgs=campus_poly_wgs,
        building_polys=building_polys,
        waypoints=waypoints,
        water_surface=water_surface,
        mean_ground_msl_m=dims.mean_ground_elevation_msl_m,
        walking_speed_mps=request.walking_speed_mps,
        campus_dimensions=dims.model_dump(),
        exits_metrics=exits_metrics,
        assembly_metrics=assembly_metrics,
        exclude_blocked_exits=request.exclude_blocked_exits,
    )

    if corrected_epochs:
        geojson["features"].append(
            {
                "type": "Feature",
                "id": "gnss_ppk_track",
                "properties": {
                    "feature_type": "gnss_ppk_track",
                    "processing_mode": processing_mode,
                    "epochs_count": len(corrected_epochs),
                    "cors_station": active_cors.station_id,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [ep.lon, ep.lat, ep.orthometric_height_m] for ep in corrected_epochs
                    ],
                },
            }
        )

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    geojson_path = settings.output_dir / "campus_graph.geojson"
    qml_path = settings.output_dir / "campus_graph.qml"
    geojson_path.write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    qml_path.write_text(generate_qgis_qml_style(), encoding="utf-8")

    baseline_km = round(
        haversine_distance_m(
            active_cors.location.lat,
            active_cors.location.lon,
            campus_poly_wgs.centroid.y,
            campus_poly_wgs.centroid.x,
        )
        / 1000.0,
        3,
    )

    total_ap_cap = sum(a.capacity_students for a in assembly_metrics)
    total_occ = sum(b.estimated_occupancy for b in buildings)

    return CampusAnalysisReport(
        generated_at_utc=datetime.now(timezone.utc),
        cors_station=active_cors,
        school_name=selected_school.name,
        school_id=selected_school.school_id,
        processing_mode=processing_mode,
        baseline_distance_km=baseline_km,
        water_surface=water_surface,
        campus_dimensions=dims,
        buildings=buildings,
        exits=exits_metrics,
        assembly_points=assembly_metrics,
        evacuation_routes=routes,
        nearest_safe_assembly=routes[0] if routes else None,
        total_assembly_capacity=total_ap_cap,
        total_estimated_occupancy=total_occ,
        capacity_sufficient=(total_ap_cap >= total_occ) if total_ap_cap > 0 else True,
        geojson_path=str(geojson_path),
        qgis_style_path=str(qml_path),
        geojson=geojson,
    )


def simulate_flood_scenarios(
    school_id: Optional[str] = None,
    rover_file: Optional[str] = None,
) -> List[FloodScenarioReport]:
    """Run Normal, Warning, and Danger water-surface flood evacuation simulations."""
    base_report = run_campus_pipeline(
        ProcessCampusRequest(school_id=school_id, use_rover_file=rover_file)
    )
    ws = base_report.water_surface
    scenarios = [
        ("Normal Water Level", ws.water_surface_elevation_msl_m),
        ("Warning Flood Level", ws.warning_level_msl_m or (ws.water_surface_elevation_msl_m + 1.8)),
        ("Danger Flood Level", ws.danger_level_msl_m or (ws.water_surface_elevation_msl_m + 3.1)),
        ("Severe Flash Flood (+5.0 m)", round(ws.water_surface_elevation_msl_m + 5.0, 2)),
    ]

    results: List[FloodScenarioReport] = []
    for name, water_msl in scenarios:
        rep = run_campus_pipeline(
            ProcessCampusRequest(
                school_id=base_report.school_id,
                use_rover_file=rover_file,
                water_surface_elevation_msl_m=water_msl,
            )
        )
        blocked = [e.exit_id for e in rep.exits if not e.is_passable] + [
            a.assembly_point_id for a in rep.assembly_points if not a.is_safe_above_water
        ]
        results.append(
            FloodScenarioReport(
                school_id=rep.school_id or "custom",
                school_name=rep.school_name,
                water_body_name=rep.water_surface.water_body_name,
                scenario_name=name,
                water_surface_elevation_msl_m=water_msl,
                campus_min_clearance_m=rep.campus_dimensions.min_height_above_water_m,
                overall_flood_risk=rep.campus_dimensions.overall_flood_risk,
                passable_exits_count=sum(1 for e in rep.exits if e.is_passable),
                total_exits_count=len(rep.exits),
                safe_assembly_points_count=sum(
                    1 for a in rep.assembly_points if a.is_safe_above_water
                ),
                total_assembly_points_count=len(rep.assembly_points),
                recommended_route=rep.nearest_safe_assembly,
                blocked_or_flooded_nodes=blocked,
            )
        )
    return results

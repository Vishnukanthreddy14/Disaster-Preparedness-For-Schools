from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from shapely.geometry import MultiPoint, Polygon

from app.models.schemas import (
    AssemblyPointMetrics,
    BuildingMetrics,
    CampusDimensions,
    CorrectedEpoch,
    ExitMetrics,
    NearbySchool,
    PointRole,
    SurveyWaypointInput,
    WaterSurfaceReference,
)
from app.services.geodesy import get_utm_transformers
from app.services.school_discovery import classify_flood_risk


def _mrr_dimensions(poly_utm: Polygon) -> Tuple[float, float, float, float]:
    if poly_utm.area <= 0:
        return 0.0, 0.0, poly_utm.length, 0.0
    mrr = poly_utm.minimum_rotated_rectangle
    coords = list(mrr.exterior.coords)
    if len(coords) < 4:
        return 0.0, 0.0, poly_utm.length, poly_utm.area
    d1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
    d2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
    return round(min(d1, d2), 2), round(max(d1, d2), 2), round(poly_utm.length, 2), round(poly_utm.area, 2)


def analyze_campus_geometry(
    school: Optional[NearbySchool],
    waypoints: Sequence[SurveyWaypointInput],
    corrected_epochs: Sequence[CorrectedEpoch],
    water_surface: WaterSurfaceReference,
) -> Tuple[
    Polygon,
    CampusDimensions,
    List[BuildingMetrics],
    List[Tuple[str, Polygon, BuildingMetrics]],
    List[ExitMetrics],
    List[AssemblyPointMetrics],
]:
    perim_wgs: List[Tuple[float, float, float]] = []
    for wp in waypoints:
        if wp.role == PointRole.PERIMETER and wp.lon is not None and wp.lat is not None:
            elev = wp.orthometric_height_m or (school.ground_elevation_msl_m if school else 143.0)
            perim_wgs.append((wp.lon, wp.lat, elev))

    if len(perim_wgs) < 3 and len(corrected_epochs) >= 3:
        perim_wgs = [(ep.lon, ep.lat, ep.orthometric_height_m) for ep in corrected_epochs]

    if len(perim_wgs) < 3 and school and len(school.footprint_coords) >= 3:
        perim_wgs = [
            (lon, lat, school.ground_elevation_msl_m) for lon, lat in school.footprint_coords
        ]

    if len(perim_wgs) < 3:
        raise ValueError("Need at least 3 perimeter points (from GNSS survey or school footprint)")

    ref_lat = sum(p[1] for p in perim_wgs) / len(perim_wgs)
    ref_lon = sum(p[0] for p in perim_wgs) / len(perim_wgs)
    epsg, to_utm, to_wgs = get_utm_transformers(ref_lat, ref_lon)

    utm_pts = [to_utm.transform(lon, lat) for lon, lat, _ in perim_wgs]
    if len(perim_wgs) <= 6 or (len(perim_wgs) >= 3 and perim_wgs[0][:2] == perim_wgs[-1][:2]):
        poly_utm = Polygon(utm_pts)
    else:
        poly_utm = MultiPoint(utm_pts).convex_hull

    if not poly_utm.is_valid:
        poly_utm = poly_utm.buffer(0)

    width_m, length_m, perim_m, area_sqm = _mrr_dimensions(poly_utm)
    poly_wgs_coords = [to_wgs.transform(x, y) for x, y in poly_utm.exterior.coords]
    campus_poly_wgs = Polygon(poly_wgs_coords)

    ground_elevs: List[float] = [p[2] for p in perim_wgs]
    for wp in waypoints:
        if wp.role in (PointRole.EXIT, PointRole.ASSEMBLY_POINT, PointRole.WALKWAY, PointRole.ROOM_ORIGIN):
            if wp.orthometric_height_m is not None and (wp.floor_number or 0) == 0:
                ground_elevs.append(wp.orthometric_height_m)
    for ep in corrected_epochs:
        if ep.role != PointRole.BUILDING_ROOF:
            ground_elevs.append(ep.orthometric_height_m)

    min_elev = round(min(ground_elevs), 2)
    max_elev = round(max(ground_elevs), 2)
    mean_elev = round(sum(ground_elevs) / len(ground_elevs), 2)

    buildings_out: List[BuildingMetrics] = []
    building_polys: List[Tuple[str, Polygon, BuildingMetrics]] = []

    b_groups: Dict[str, List[SurveyWaypointInput]] = {}
    for wp in waypoints:
        if wp.role in (PointRole.BUILDING_CORNER, PointRole.BUILDING_ROOF) and wp.building_id:
            b_groups.setdefault(wp.building_id, []).append(wp)

    if b_groups:
        for bid, b_wps in b_groups.items():
            corners = [w for w in b_wps if w.role == PointRole.BUILDING_CORNER and w.lon is not None and w.lat is not None]
            roofs = [w for w in b_wps if w.role == PointRole.BUILDING_ROOF]
            if len(corners) >= 3:
                b_utm = Polygon([to_utm.transform(w.lon, w.lat) for w in corners])  # type: ignore[arg-type]
                bw, bl, bp, ba = _mrr_dimensions(b_utm)
                b_wgs = Polygon([to_wgs.transform(x, y) for x, y in b_utm.exterior.coords])
            else:
                bw, bl, bp, ba = 24.0, 42.0, 132.0, 1008.0
                b_wgs = campus_poly_wgs.buffer(-0.0001)

            base_h = min(
                (w.orthometric_height_m for w in corners if w.orthometric_height_m is not None),
                default=mean_elev,
            )
            if roofs and any(r.orthometric_height_m is not None for r in roofs):
                roof_h = max(r.orthometric_height_m for r in roofs if r.orthometric_height_m is not None)
                b_height = max(3.2, round(roof_h - base_h, 2))
                floors = max(1, round(b_height / 3.5))
            else:
                floors = max((w.floor_number or 2) for w in b_wps)
                b_height = round(floors * 3.5, 2)
                roof_h = round(base_h + b_height, 2)

            occ = next((w.capacity for w in b_wps if w.capacity), None)
            if occ is None:
                occ = max(120, int(ba * floors * 0.25))

            clearance = round(base_h - water_surface.water_surface_elevation_msl_m, 2)
            bm = BuildingMetrics(
                building_id=bid,
                name=b_wps[0].metadata.get("building_name", bid.replace("_", " ").title()),
                width_m=bw,
                length_m=bl,
                perimeter_m=bp,
                footprint_area_sqm=ba,
                base_elevation_msl_m=round(base_h, 2),
                roof_elevation_msl_m=round(roof_h, 2),
                building_height_m=b_height,
                floors=floors,
                floor_height_m=round(b_height / max(1, floors), 2),
                estimated_occupancy=occ,
                height_above_water_surface_m=clearance,
                flood_risk=classify_flood_risk(clearance),
            )
            buildings_out.append(bm)
            building_polys.append((bid, b_wgs, bm))
    else:
        cx, cy = poly_utm.centroid.x, poly_utm.centroid.y
        sid = school.school_id if school else "lakh_lps_gola"
        b_height = school.building_height_m if school else 10.5
        floors = school.floors if school else 3
        occ = school.estimated_occupancy if school else 800

        if sid == "lakh_greenfield":
            b_specs = [
                ("bldg_main_academic", "Green Field Main Wing", cx - length_m * 0.12, cy - width_m * 0.08, max(12.0, width_m * 0.28), max(18.0, length_m * 0.34), b_height, floors, int(occ * 0.65)),
                ("bldg_junior_wing", "Junior Science Wing", cx + length_m * 0.20, cy - width_m * 0.15, max(10.0, width_m * 0.22), max(14.0, length_m * 0.24), round(b_height * 0.7, 2), max(2, floors - 1), int(occ * 0.35)),
            ]
        elif sid == "lakh_kv_ssb":
            b_specs = [
                ("bldg_senior_wing", "KV Senior Academic Block", cx, cy + width_m * 0.10, max(13.0, width_m * 0.26), max(24.0, length_m * 0.48), b_height, floors, int(occ * 0.7)),
                ("bldg_admin_block", "Admin & Library Block", cx + length_m * 0.18, cy - width_m * 0.20, max(10.0, width_m * 0.20), max(16.0, length_m * 0.26), round(b_height * 0.65, 2), 2, int(occ * 0.3)),
            ]
        elif sid == "lakh_childrens_academy":
            b_specs = [
                ("bldg_courtyard", "Children's Academy Block", cx - length_m * 0.06, cy + width_m * 0.04, max(14.0, width_m * 0.34), max(20.0, length_m * 0.40), b_height, floors, occ),
            ]
        elif sid == "lakh_ajmani_intl":
            b_specs = [
                ("bldg_intl_academic", "Ajmani International Block", cx - length_m * 0.10, cy + width_m * 0.05, max(14.0, width_m * 0.30), max(24.0, length_m * 0.44), b_height, floors, int(occ * 0.75)),
                ("bldg_sports_pavilion", "Auditorium & Sports Wing", cx + length_m * 0.22, cy + width_m * 0.18, max(11.0, width_m * 0.22), max(15.0, length_m * 0.22), round(b_height * 0.6, 2), 2, int(occ * 0.25)),
            ]
        else:
            b_specs = [
                ("bldg_main_academic", "Main Academic Block", cx, cy, max(14.0, width_m * 0.35), max(22.0, length_m * 0.45), b_height, floors, occ),
            ]

        for bid, bname, bx, by, bw_raw, bl_raw, bh, bfl, bocc in b_specs:
            bw = round(bw_raw, 2)
            bl = round(bl_raw, 2)
            b_utm = Polygon(
                [
                    (bx - bl / 2, by - bw / 2),
                    (bx + bl / 2, by - bw / 2),
                    (bx + bl / 2, by + bw / 2),
                    (bx - bl / 2, by + bw / 2),
                    (bx - bl / 2, by - bw / 2),
                ]
            )
            b_wgs = Polygon([to_wgs.transform(x, y) for x, y in b_utm.exterior.coords])
            base_h = round(mean_elev + 0.35, 2)
            roof_h = round(base_h + bh, 2)
            clearance = round(base_h - water_surface.water_surface_elevation_msl_m, 2)
            bm = BuildingMetrics(
                building_id=bid,
                name=bname,
                width_m=bw,
                length_m=bl,
                perimeter_m=round(2 * (bw + bl), 2),
                footprint_area_sqm=round(bw * bl, 2),
                base_elevation_msl_m=base_h,
                roof_elevation_msl_m=roof_h,
                building_height_m=round(bh, 2),
                floors=bfl,
                floor_height_m=round(bh / max(1, bfl), 2),
                estimated_occupancy=bocc,
                height_above_water_surface_m=clearance,
                flood_risk=classify_flood_risk(clearance),
            )
            buildings_out.append(bm)
            building_polys.append((bid, b_wgs, bm))

    water_elev = water_surface.water_surface_elevation_msl_m

    exits_out: List[ExitMetrics] = []
    assemblies_out: List[AssemblyPointMetrics] = []
    for wp in waypoints:
        if wp.lon is None or wp.lat is None:
            continue
        elev = wp.orthometric_height_m if wp.orthometric_height_m is not None else mean_elev
        clr = round(elev - water_elev, 2)
        risk = classify_flood_risk(clr)
        if wp.role == PointRole.EXIT:
            exits_out.append(
                ExitMetrics(
                    exit_id=wp.point_id,
                    label=wp.label,
                    lat=wp.lat,
                    lon=wp.lon,
                    orthometric_height_m=round(elev, 2),
                    height_above_water_surface_m=clr,
                    gate_width_m=wp.width_m or 3.5,
                    wheelchair_accessible=wp.wheelchair_accessible,
                    is_passable=(not wp.is_blocked) and (clr >= 0.3),
                    flood_risk=risk,
                )
            )
        elif wp.role == PointRole.ASSEMBLY_POINT:
            area_ap = wp.area_sqm or 450.0
            cap_ap = wp.capacity or int(area_ap / 0.55)
            assemblies_out.append(
                AssemblyPointMetrics(
                    assembly_point_id=wp.point_id,
                    label=wp.label,
                    lat=wp.lat,
                    lon=wp.lon,
                    orthometric_height_m=round(elev, 2),
                    height_above_water_surface_m=clr,
                    area_sqm=round(area_ap, 1),
                    capacity_students=cap_ap,
                    is_safe_above_water=(clr >= 0.75),
                    flood_risk=risk,
                )
            )

    min_clearance = round(min_elev - water_elev, 2)
    mean_clearance = round(mean_elev - water_elev, 2)
    max_struct_h = max((b.building_height_m for b in buildings_out), default=0.0)

    dims = CampusDimensions(
        width_m=width_m,
        length_m=length_m,
        perimeter_m=perim_m,
        area_sqm=area_sqm,
        utm_epsg=epsg,
        min_ground_elevation_msl_m=min_elev,
        max_ground_elevation_msl_m=max_elev,
        mean_ground_elevation_msl_m=mean_elev,
        max_structure_height_m=max_struct_h,
        min_height_above_water_m=min_clearance,
        mean_height_above_water_m=mean_clearance,
        overall_flood_risk=classify_flood_risk(min_clearance),
    )

    return campus_poly_wgs, dims, buildings_out, building_polys, exits_out, assemblies_out

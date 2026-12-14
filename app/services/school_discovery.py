from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple

import httpx
from shapely.geometry import Polygon

from app.config import settings
from app.models.schemas import (
    FloodRiskLevel,
    NearbySchool,
    PointRole,
    SurveyWaypointInput,
    WaterSurfaceReference,
)
from app.services.geodesy import (
    get_utm_transformers,
    haversine_distance_m,
    make_coordinate_3d,
)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OPEN_ELEVATION_URL = "https://api.open-elevation.com/api/v1/lookup"


def classify_flood_risk(height_above_water_m: float) -> FloodRiskLevel:
    if height_above_water_m >= settings.safe_clearance_m:
        return FloodRiskLevel.SAFE
    if height_above_water_m >= settings.caution_clearance_m:
        return FloodRiskLevel.CAUTION
    return FloodRiskLevel.CRITICAL


def _build_campus_footprint_and_points(
    center_lat: float,
    center_lon: float,
    width_m: float,
    length_m: float,
    ground_msl_m: float,
    school_id: str,
    estimated_occupancy: int = 800,
) -> Tuple[List[Tuple[float, float]], List[SurveyWaypointInput], List[SurveyWaypointInput]]:
    """Generate a metric-accurate rectangular campus footprint, exits, and assembly points."""
    _, to_utm, to_wgs = get_utm_transformers(center_lat, center_lon)
    cx, cy = to_utm.transform(center_lon, center_lat)
    hw, hl = width_m / 2.0, length_m / 2.0

    corners_utm = [
        (cx - hl, cy - hw),
        (cx + hl, cy - hw),
        (cx + hl, cy + hw),
        (cx - hl, cy + hw),
        (cx - hl, cy - hw),
    ]
    footprint_coords = [
        tuple(round(v, 7) for v in to_wgs.transform(x, y)) for x, y in corners_utm
    ]

    ap_area_a = round(max(300.0, width_m * length_m * 0.14), 1)
    ap_area_b = round(max(250.0, width_m * length_m * 0.11), 1)

    if school_id == "lakh_greenfield":
        exit_specs = [
            ("exit_west", "West Gate (Main Entry)", cx - hl * 0.94, cy - hw * 0.25, ground_msl_m + 0.18, 4.2, True),
            ("exit_se", "South-East Gate", cx + hl * 0.45, cy - hw * 0.94, ground_msl_m + 0.22, 3.2, True),
        ]
        ap_specs = [
            ("ap_ground", "Assembly Point A (Sports Turf)", cx + hl * 0.55, cy + hw * 0.58, ground_msl_m + 0.70, ap_area_a, int(ap_area_a / 0.55)),
            ("ap_high", "Assembly Point B (North Lawn)", cx - hl * 0.45, cy + hw * 0.62, ground_msl_m + 1.15, ap_area_b, max(int(estimated_occupancy * 0.6), int(ap_area_b / 0.55))),
        ]
    elif school_id == "lakh_kv_ssb":
        exit_specs = [
            ("exit_north", "SSB Parade Gate (North)", cx - hl * 0.20, cy + hw * 0.95, ground_msl_m + 0.28, 4.8, True),
            ("exit_south", "Garhi Road Gate (South)", cx + hl * 0.25, cy - hw * 0.95, ground_msl_m + 0.14, 4.0, True),
        ]
        ap_specs = [
            ("ap_ground", "Assembly Point A (Parade Ground)", cx - hl * 0.62, cy - hw * 0.40, ground_msl_m + 0.68, ap_area_a, int(ap_area_a / 0.55)),
            ("ap_high", "Assembly Point B (Elevated Terrace)", cx + hl * 0.60, cy + hw * 0.45, ground_msl_m + 1.25, ap_area_b, max(int(estimated_occupancy * 0.6), int(ap_area_b / 0.55))),
        ]
    elif school_id == "lakh_childrens_academy":
        exit_specs = [
            ("exit_west", "Civil Lines Gate (West)", cx - hl * 0.95, cy + hw * 0.15, ground_msl_m + 0.20, 3.8, True),
            ("exit_east", "East Lane Exit", cx + hl * 0.95, cy - hw * 0.35, ground_msl_m + 0.12, 3.0, True),
        ]
        ap_specs = [
            ("ap_ground", "Assembly Point A (Front Plaza)", cx - hl * 0.45, cy - hw * 0.62, ground_msl_m + 0.60, ap_area_a, int(ap_area_a / 0.55)),
            ("ap_high", "Assembly Point B (Upper Courtyard)", cx + hl * 0.48, cy + hw * 0.58, ground_msl_m + 1.10, ap_area_b, max(int(estimated_occupancy * 0.6), int(ap_area_b / 0.55))),
        ]
    elif school_id == "lakh_ajmani_intl":
        exit_specs = [
            ("exit_south", "LRP Highway Gate (South)", cx, cy - hw * 0.95, ground_msl_m + 0.22, 5.0, True),
            ("exit_east", "East Bus Exit", cx + hl * 0.95, cy + hw * 0.30, ground_msl_m + 0.30, 4.2, True),
        ]
        ap_specs = [
            ("ap_ground", "Assembly Point A (Athletics Field)", cx - hl * 0.58, cy + hw * 0.52, ground_msl_m + 0.75, ap_area_a, int(ap_area_a / 0.55)),
            ("ap_high", "Assembly Point B (Auditorium Lawn)", cx + hl * 0.55, cy - hw * 0.52, ground_msl_m + 1.20, ap_area_b, max(int(estimated_occupancy * 0.6), int(ap_area_b / 0.55))),
        ]
    else:
        exit_specs = [
            ("exit_main", "Main Gate (East)", cx + hl * 0.95, cy, ground_msl_m + 0.15, 4.5, True),
            ("exit_north", "North Emergency Gate", cx, cy + hw * 0.95, ground_msl_m + 0.25, 3.0, True),
        ]
        ap_specs = [
            ("ap_ground", "Assembly Point A (Main Ground)", cx - hl * 0.55, cy + hw * 0.55, ground_msl_m + 0.65, ap_area_a, int(ap_area_a / 0.55)),
            ("ap_high", "Assembly Point B (Elevated Courtyard)", cx + hl * 0.45, cy - hw * 0.65, ground_msl_m + 1.10, ap_area_b, max(int(estimated_occupancy * 0.6), int(ap_area_b / 0.55))),
        ]

    exits: List[SurveyWaypointInput] = []
    for eid, label, ex, ey, elev, gw, ada in exit_specs:
        lon, lat = to_wgs.transform(ex, ey)
        c3d = make_coordinate_3d(lat, lon, orthometric_height_m=elev)
        exits.append(
            SurveyWaypointInput(
                point_id=f"{school_id}_{eid}",
                label=label,
                role=PointRole.EXIT,
                lat=c3d.lat,
                lon=c3d.lon,
                ellipsoidal_height_m=c3d.ellipsoidal_height_m,
                orthometric_height_m=c3d.orthometric_height_m,
                width_m=gw,
                wheelchair_accessible=ada,
            )
        )

    assembly_points: List[SurveyWaypointInput] = []
    for aid, label, ax, ay, elev, area_sqm, cap in ap_specs:
        lon, lat = to_wgs.transform(ax, ay)
        c3d = make_coordinate_3d(lat, lon, orthometric_height_m=elev)
        assembly_points.append(
            SurveyWaypointInput(
                point_id=f"{school_id}_{aid}",
                label=label,
                role=PointRole.ASSEMBLY_POINT,
                lat=c3d.lat,
                lon=c3d.lon,
                ellipsoidal_height_m=c3d.ellipsoidal_height_m,
                orthometric_height_m=c3d.orthometric_height_m,
                area_sqm=area_sqm,
                capacity=cap,
            )
        )

    return footprint_coords, exits, assembly_points  # type: ignore[return-value]


def _load_reference_catalog() -> Dict[str, Any]:
    ref_file = settings.reference_dir / "lakhimpur_schools.json"
    if not ref_file.exists():
        return {"water_bodies": [], "schools": []}
    return json.loads(ref_file.read_text(encoding="utf-8"))


def _fetch_osm_schools_and_water(
    center_lat: float, center_lon: float, radius_m: int = 6000
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not settings.enable_external_osm:
        return [], []
    query = f"""
    [out:json][timeout:10];
    (
      nwr["amenity"~"school|college"](around:{radius_m},{center_lat},{center_lon});
      nwr["waterway"~"river|canal|stream"](around:{radius_m},{center_lat},{center_lon});
      nwr["natural"="water"](around:{radius_m},{center_lat},{center_lon});
    );
    out center geom;
    """
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(OVERPASS_URL, data={"data": query})
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
    except Exception:
        return [], []

    schools: List[Dict[str, Any]] = []
    waters: List[Dict[str, Any]] = []
    for el in elements:
        tags = el.get("tags", {})
        center = el.get("center") or (
            {"lat": el["lat"], "lon": el["lon"]} if "lat" in el and "lon" in el else None
        )
        if not center:
            continue
        if tags.get("amenity") in ("school", "college"):
            schools.append(
                {
                    "id": f"osm_{el['type']}_{el['id']}",
                    "name": tags.get("name", f"School {el['id']}"),
                    "lat": float(center["lat"]),
                    "lon": float(center["lon"]),
                    "floors": int(tags["building:levels"])
                    if str(tags.get("building:levels", "")).isdigit()
                    else 2,
                    "geometry": el.get("geometry", []),
                    "address": tags.get("addr:full") or tags.get("addr:street"),
                }
            )
        elif tags.get("waterway") or tags.get("natural") == "water":
            waters.append(
                {
                    "name": tags.get("name", "Local Waterway"),
                    "type": tags.get("waterway") or "water_body",
                    "lat": float(center["lat"]),
                    "lon": float(center["lon"]),
                }
            )
    return schools, waters


def _lookup_open_elevation(points: List[Tuple[float, float]]) -> Optional[List[float]]:
    if not settings.enable_external_elevation or not points:
        return None
    payload = {"locations": [{"latitude": lat, "longitude": lon} for lat, lon in points]}
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(OPEN_ELEVATION_URL, json=payload)
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if len(results) == len(points):
                return [float(r["elevation"]) for r in results]
    except Exception:
        return None
    return None


def find_nearby_schools(
    center_lat: float,
    center_lon: float,
    cors_msl_m: float,
    radius_km: float = 8.0,
    water_override_msl_m: Optional[float] = None,
) -> List[NearbySchool]:
    catalog = _load_reference_catalog()
    ref_waters = catalog.get("water_bodies", [])
    ref_schools = catalog.get("schools", [])

    osm_schools, osm_waters = _fetch_osm_schools_and_water(
        center_lat, center_lon, radius_m=int(radius_km * 1000)
    )

    all_waters = list(ref_waters)
    for ow in osm_waters:
        all_waters.append(
            {
                "name": ow["name"],
                "type": ow["type"],
                "lat": ow["lat"],
                "lon": ow["lon"],
                "normal_water_surface_msl_m": round(cors_msl_m - 0.8, 2),
                "warning_level_msl_m": round(cors_msl_m + 1.0, 2),
                "danger_level_msl_m": round(cors_msl_m + 2.2, 2),
                "source": "osm_overpass",
            }
        )

    def _nearest_water(lat: float, lon: float) -> WaterSurfaceReference:
        if not all_waters:
            elev = water_override_msl_m if water_override_msl_m is not None else round(cors_msl_m - 0.8, 2)
            return WaterSurfaceReference(
                water_body_name="Local Drainage / Flood Datum",
                water_body_type="river",
                nearest_lat=lat,
                nearest_lon=lon,
                distance_from_campus_m=500.0,
                water_surface_elevation_msl_m=elev,
                warning_level_msl_m=round(elev + 1.8, 2),
                danger_level_msl_m=round(elev + 3.0, 2),
                source="cors_datum_estimate",
            )
        best = min(
            all_waters,
            key=lambda w: haversine_distance_m(lat, lon, float(w["lat"]), float(w["lon"])),
        )
        dist_m = haversine_distance_m(lat, lon, float(best["lat"]), float(best["lon"]))
        w_elev = (
            water_override_msl_m
            if water_override_msl_m is not None
            else float(best["normal_water_surface_msl_m"])
        )
        return WaterSurfaceReference(
            water_body_name=best["name"],
            water_body_type=best.get("type", "river"),
            nearest_lat=float(best["lat"]),
            nearest_lon=float(best["lon"]),
            distance_from_campus_m=round(dist_m, 1),
            water_surface_elevation_msl_m=round(w_elev, 2),
            warning_level_msl_m=best.get("warning_level_msl_m"),
            danger_level_msl_m=best.get("danger_level_msl_m"),
            source=best.get("source", "local_catalog"),
        )

    discovered: List[NearbySchool] = []

    if osm_schools:
        elevs = _lookup_open_elevation([(s["lat"], s["lon"]) for s in osm_schools[:10]])
        for idx, s in enumerate(osm_schools[:10]):
            dist_km = haversine_distance_m(center_lat, center_lon, s["lat"], s["lon"]) / 1000.0
            if dist_km > radius_km:
                continue
            ground_msl = elevs[idx] if elevs else round(cors_msl_m + 3.5, 2)
            water_ref = _nearest_water(s["lat"], s["lon"])
            clearance = round(ground_msl - water_ref.water_surface_elevation_msl_m, 2)

            geom_pts = s.get("geometry", [])
            if len(geom_pts) >= 3:
                coords = [(float(p["lon"]), float(p["lat"])) for p in geom_pts]
                if coords[0] != coords[-1]:
                    coords.append(coords[0])
                _, to_utm, _ = get_utm_transformers(s["lat"], s["lon"])
                poly_utm = Polygon([to_utm.transform(lo, la) for lo, la in coords])
                mrr = poly_utm.minimum_rotated_rectangle
                mrr_coords = list(mrr.exterior.coords)
                e1 = math.hypot(mrr_coords[1][0] - mrr_coords[0][0], mrr_coords[1][1] - mrr_coords[0][1])
                e2 = math.hypot(mrr_coords[2][0] - mrr_coords[1][0], mrr_coords[2][1] - mrr_coords[1][1])
                width_m, length_m = min(e1, e2), max(e1, e2)
                perim_m, area_sqm = poly_utm.length, poly_utm.area
                _, exits, aps = _build_campus_footprint_and_points(
                    s["lat"], s["lon"], max(width_m, 40.0), max(length_m, 50.0), ground_msl, s["id"]
                )
            else:
                width_m, length_m = 75.0, 100.0
                perim_m, area_sqm = 2 * (width_m + length_m), width_m * length_m
                coords, exits, aps = _build_campus_footprint_and_points(
                    s["lat"], s["lon"], width_m, length_m, ground_msl, s["id"]
                )

            floors = s.get("floors", 2)
            discovered.append(
                NearbySchool(
                    school_id=s["id"],
                    name=s["name"],
                    address=s.get("address"),
                    centroid=make_coordinate_3d(s["lat"], s["lon"], orthometric_height_m=ground_msl),
                    distance_from_cors_km=round(dist_km, 3),
                    estimated_width_m=round(width_m, 2),
                    estimated_length_m=round(length_m, 2),
                    estimated_perimeter_m=round(perim_m, 2),
                    estimated_area_sqm=round(area_sqm, 2),
                    building_height_m=round(floors * 3.4, 2),
                    floors=floors,
                    estimated_occupancy=600,
                    ground_elevation_msl_m=round(ground_msl, 2),
                    height_above_water_surface_m=clearance,
                    flood_risk=classify_flood_risk(clearance),
                    nearest_water_body=water_ref,
                    footprint_coords=coords,
                    exits=exits,
                    assembly_points=aps,
                    source="osm_overpass",
                )
            )

    existing_names = {d.name.lower().split(",")[0].strip() for d in discovered}
    for s in ref_schools:
        short_name = s["name"].lower().split(",")[0].strip()
        if any(short_name in ex or ex in short_name for ex in existing_names):
            continue
        lat, lon = float(s["lat"]), float(s["lon"])
        dist_km = haversine_distance_m(center_lat, center_lon, lat, lon) / 1000.0
        if dist_km > radius_km:
            continue
        ground_msl = float(s["ground_elevation_msl_m"])
        width_m = float(s["width_m"])
        length_m = float(s["length_m"])
        occ = int(s.get("estimated_occupancy", 750))
        water_ref = _nearest_water(lat, lon)
        clearance = round(ground_msl - water_ref.water_surface_elevation_msl_m, 2)
        coords, exits, aps = _build_campus_footprint_and_points(
            lat, lon, width_m, length_m, ground_msl, s["school_id"], estimated_occupancy=occ
        )
        discovered.append(
            NearbySchool(
                school_id=s["school_id"],
                name=s["name"],
                board=s.get("board"),
                address=s.get("address"),
                centroid=make_coordinate_3d(lat, lon, orthometric_height_m=ground_msl),
                distance_from_cors_km=round(dist_km, 3),
                estimated_width_m=width_m,
                estimated_length_m=length_m,
                estimated_perimeter_m=round(2 * (width_m + length_m), 2),
                estimated_area_sqm=round(width_m * length_m, 2),
                building_height_m=float(s["building_height_m"]),
                floors=int(s.get("floors", 2)),
                estimated_occupancy=occ,
                ground_elevation_msl_m=ground_msl,
                height_above_water_surface_m=clearance,
                flood_risk=classify_flood_risk(clearance),
                nearest_water_body=water_ref,
                footprint_coords=coords,
                exits=exits,
                assembly_points=aps,
                source="local_catalog",
            )
        )

    discovered.sort(key=lambda item: item.distance_from_cors_km)
    return discovered

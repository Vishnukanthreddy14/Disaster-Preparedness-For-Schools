#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings
from app.models.schemas import ProcessCampusRequest
from app.services.cors_ingestor import discover_cors_station
from app.services.gnss_logger_generator import generate_gnss_logger_file_for_school
from app.services.gnss_logger_parser import (
    parse_gnss_logger_file,
    write_rinex3_from_gnss_logger,
)
from app.services.pipeline import run_campus_pipeline, simulate_flood_scenarios


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run SoI CORS + Android GNSS Logger School Evacuation Pipeline"
    )
    parser.add_argument("--school-id", default="lakh_lps_gola", help="Target school ID")
    parser.add_argument("--rover-file", default=None, help="Existing GNSS Logger or RINEX file")
    parser.add_argument(
        "--water-level-msl", type=float, default=None, help="Water surface elevation (MSL m)"
    )
    args = parser.parse_args()

    cors = discover_cors_station()
    print(f"Active SoI CORS Station: {cors.station_name} ({cors.station_id})")
    print(
        f"  Location: {cors.location.lat:.6f} N, {cors.location.lon:.6f} E | "
        f"Ellip h={cors.location.ellipsoidal_height_m:.3f} m | "
        f"MSL H={cors.location.orthometric_height_m:.3f} m (N={cors.location.geoid_undulation_m:.2f} m)"
    )

    rover_name = args.rover_file
    if not rover_name:
        log_path, target_school, wp_count = generate_gnss_logger_file_for_school(
            school_id=args.school_id, cors=cors
        )
        rover_name = log_path.name
        parsed = parse_gnss_logger_file(log_path)
        rinex_path = write_rinex3_from_gnss_logger(
            parsed,
            settings.output_dir / f"{log_path.stem}_rover.obs",
            approx_xyz=cors.approx_xyz_m,
        )
        print(f"\nGenerated Modeled Android GNSS Logger File: {log_path}")
        print(f"  Target School: {target_school.name} ({wp_count} evacuation waypoints)")
        print(f"  Converted RINEX 3.04 File: {rinex_path}")

    report = run_campus_pipeline(
        ProcessCampusRequest(
            school_id=args.school_id,
            use_rover_file=rover_name,
            water_surface_elevation_msl_m=args.water_level_msl,
        ),
        cors=cors,
    )
    print(f"\nPost-Processing Mode: {report.processing_mode} (Baseline: {report.baseline_distance_km} km)")
    print(
        f"Campus Dimensions: {report.campus_dimensions.width_m}m x {report.campus_dimensions.length_m}m "
        f"(Perimeter {report.campus_dimensions.perimeter_m}m, Area {report.campus_dimensions.area_sqm} m²)"
    )
    print(
        f"Water Surface ({report.water_surface.water_body_name} @ "
        f"{report.water_surface.water_surface_elevation_msl_m} m MSL): "
        f"Min Clearance={report.campus_dimensions.min_height_above_water_m} m | "
        f"Mean Clearance={report.campus_dimensions.mean_height_above_water_m} m "
        f"[{report.campus_dimensions.overall_flood_risk.value}]"
    )
    for b in report.buildings:
        print(
            f"  Building [{b.building_id}]: {b.width_m}m x {b.length_m}m, "
            f"Height={b.building_height_m}m ({b.floors} floors), "
            f"Occupancy={b.estimated_occupancy}, Clearance={b.height_above_water_surface_m}m [{b.flood_risk.value}]"
        )
    for ex in report.exits:
        print(
            f"  Exit [{ex.exit_id}]: {ex.label} | Gate Width={ex.gate_width_m}m | "
            f"Clearance={ex.height_above_water_surface_m}m | Passable={ex.is_passable}"
        )
    for ap in report.assembly_points:
        print(
            f"  Assembly [{ap.assembly_point_id}]: {ap.label} | Area={ap.area_sqm} m² | "
            f"Capacity={ap.capacity_students} students | Clearance={ap.height_above_water_surface_m}m [{ap.flood_risk.value}]"
        )
    print(
        f"  Capacity Check: {report.total_assembly_capacity} assembly capacity vs "
        f"{report.total_estimated_occupancy} occupancy (Sufficient={report.capacity_sufficient})"
    )

    print("\nTop Evacuation Routes:")
    for rt in report.evacuation_routes[:4]:
        print(
            f"  - {rt.origin_label} -> {rt.assembly_point_label}: "
            f"{rt.total_distance_m} m (horiz={rt.horizontal_distance_m} m, descent={rt.vertical_descent_m} m) | "
            f"Time={rt.estimated_time_sec} s | Bottleneck={rt.bottleneck_width_m} m | "
            f"Clearance={rt.assembly_height_above_water_m} m"
        )

    print("\nFlood Scenario Simulations:")
    for sc in simulate_flood_scenarios(school_id=args.school_id, rover_file=rover_name):
        print(
            f"  - {sc.scenario_name} ({sc.water_surface_elevation_msl_m} m MSL): "
            f"Clearance={sc.campus_min_clearance_m} m [{sc.overall_flood_risk.value}] | "
            f"Exits={sc.passable_exits_count}/{sc.total_exits_count} | "
            f"Safe APs={sc.safe_assembly_points_count}/{sc.total_assembly_points_count}"
        )

    print(f"\nExported QGIS GeoJSON: {report.geojson_path}")
    print(f"Exported QGIS Style:   {report.qgis_style_path}")


if __name__ == "__main__":
    main()

from __future__ import annotations

from pathlib import Path

from app.models.schemas import PointRole, ProcessCampusRequest, SurveyWaypointInput
from app.services.cors_ingestor import discover_cors_station
from app.services.pipeline import run_campus_pipeline
from app.services.school_discovery import find_nearby_schools


def test_nearby_school_discovery_and_water_clearance() -> None:
    cors = discover_cors_station()
    schools = find_nearby_schools(
        cors.location.lat, cors.location.lon, cors.location.orthometric_height_m
    )
    assert len(schools) >= 5
    nearest = schools[0]
    assert nearest.distance_from_cors_km < 3.0
    assert nearest.estimated_width_m > 0
    assert nearest.estimated_length_m > 0
    assert nearest.height_above_water_surface_m > 0
    assert nearest.nearest_water_body.water_body_name


def test_full_campus_pipeline_and_geojson_export() -> None:
    # Build custom surveyed waypoints for a school campus
    waypoints = [
        SurveyWaypointInput(
            point_id="p1", label="Perimeter NW", role=PointRole.PERIMETER,
            lat=27.9609, lon=80.7906, orthometric_height_m=143.9,
        ),
        SurveyWaypointInput(
            point_id="p2", label="Perimeter NE", role=PointRole.PERIMETER,
            lat=27.9609, lon=80.7918, orthometric_height_m=144.0,
        ),
        SurveyWaypointInput(
            point_id="p3", label="Perimeter SE", role=PointRole.PERIMETER,
            lat=27.9600, lon=80.7918, orthometric_height_m=143.7,
        ),
        SurveyWaypointInput(
            point_id="p4", label="Perimeter SW", role=PointRole.PERIMETER,
            lat=27.9600, lon=80.7906, orthometric_height_m=143.6,
        ),
        SurveyWaypointInput(
            point_id="b1_c1", label="Block A C1", role=PointRole.BUILDING_CORNER,
            building_id="block_a", lat=27.9606, lon=80.7909, orthometric_height_m=144.1,
            metadata={"building_name": "Science & Classrooms Block"},
        ),
        SurveyWaypointInput(
            point_id="b1_c2", label="Block A C2", role=PointRole.BUILDING_CORNER,
            building_id="block_a", lat=27.9606, lon=80.7914, orthometric_height_m=144.1,
        ),
        SurveyWaypointInput(
            point_id="b1_c3", label="Block A C3", role=PointRole.BUILDING_CORNER,
            building_id="block_a", lat=27.9603, lon=80.7914, orthometric_height_m=144.1,
        ),
        SurveyWaypointInput(
            point_id="b1_c4", label="Block A C4", role=PointRole.BUILDING_CORNER,
            building_id="block_a", lat=27.9603, lon=80.7909, orthometric_height_m=144.1,
        ),
        SurveyWaypointInput(
            point_id="b1_roof", label="Block A Roof", role=PointRole.BUILDING_ROOF,
            building_id="block_a", lat=27.96045, lon=80.79115, orthometric_height_m=154.6,
        ),
        SurveyWaypointInput(
            point_id="exit_east", label="East Gate", role=PointRole.EXIT,
            lat=27.96045, lon=80.79175, orthometric_height_m=143.9,
        ),
        SurveyWaypointInput(
            point_id="ap_safe", label="Elevated Assembly Ground", role=PointRole.ASSEMBLY_POINT,
            lat=27.96015, lon=80.7908, orthometric_height_m=144.6,
        ),
    ]

    report = run_campus_pipeline(
        ProcessCampusRequest(
            school_id="lakh_lps_gola",
            water_surface_elevation_msl_m=138.4,
            waypoints=waypoints,
        )
    )

    assert 95.0 <= report.campus_dimensions.width_m <= 105.0
    assert 110.0 <= report.campus_dimensions.length_m <= 125.0
    assert report.campus_dimensions.min_height_above_water_m >= 5.0
    assert len(report.buildings) == 1
    assert abs(report.buildings[0].building_height_m - 10.5) < 0.2
    assert report.nearest_safe_assembly is not None
    assert report.nearest_safe_assembly.routing_algorithm == "A*"
    assert report.nearest_safe_assembly.total_distance_m > 10.0
    assert Path(report.geojson_path).exists()
    assert Path(report.qgis_style_path).exists()
    assert report.geojson["type"] == "FeatureCollection"

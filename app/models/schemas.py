from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field


class PointRole(str, Enum):
    PERIMETER = "perimeter"
    BUILDING_CORNER = "building_corner"
    BUILDING_ROOF = "building_roof"
    ROOM_ORIGIN = "room_origin"
    EXIT = "exit"
    WALKWAY = "walkway"
    ASSEMBLY_POINT = "assembly_point"
    WATER_SURFACE = "water_surface"


class FloodRiskLevel(str, Enum):
    SAFE = "SAFE"
    CAUTION = "CAUTION"
    CRITICAL = "CRITICAL"


class Coordinate3D(BaseModel):
    lat: float = Field(..., description="WGS84 latitude in decimal degrees")
    lon: float = Field(..., description="WGS84 longitude in decimal degrees")
    ellipsoidal_height_m: float = Field(
        ..., description="Height above WGS84 ellipsoid (meters)"
    )
    orthometric_height_m: float = Field(
        ..., description="Height above Mean Sea Level / Geoid (meters)"
    )
    geoid_undulation_m: float = Field(
        ..., description="Geoid separation N = h - H (meters)"
    )


class CorsStationSummary(BaseModel):
    station_id: str
    station_name: str
    order_id: Optional[str] = None
    rinex_version: str
    receiver_type: Optional[str] = None
    antenna_type: Optional[str] = None
    approx_xyz_m: Tuple[float, float, float]
    location: Coordinate3D
    start_time_gps: Optional[datetime] = None
    end_time_gps: Optional[datetime] = None
    interval_sec: Optional[float] = None
    available_epochs: Optional[int] = None
    observation_types: List[str] = Field(default_factory=list)
    obs_file: str
    gps_nav_file: Optional[str] = None
    glonass_nav_file: Optional[str] = None
    summary_file: Optional[str] = None


class SurveyWaypointInput(BaseModel):
    point_id: str
    label: str
    role: PointRole
    lat: Optional[float] = None
    lon: Optional[float] = None
    ellipsoidal_height_m: Optional[float] = None
    orthometric_height_m: Optional[float] = None
    building_id: Optional[str] = None
    floor_number: Optional[int] = None
    width_m: Optional[float] = Field(
        default=None, description="Gate/corridor/walkway width in meters"
    )
    area_sqm: Optional[float] = Field(
        default=None, description="Assembly point area in square meters"
    )
    capacity: Optional[int] = Field(
        default=None, description="Student/person capacity for assembly point or building"
    )
    wheelchair_accessible: bool = True
    is_blocked: bool = False
    timestamp_gps: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CorrectedEpoch(BaseModel):
    timestamp_gps: datetime
    lat: float
    lon: float
    ellipsoidal_height_m: float
    orthometric_height_m: float
    solution_type: Literal[
        "RTKLIB_FIX", "RTKLIB_FLOAT", "PYTHON_DGNSS", "SINGLE_SPP", "GNSS_LOGGER_FIX"
    ]
    num_satellites: int = 0
    pdop: Optional[float] = None
    sigma_e_m: Optional[float] = None
    sigma_n_m: Optional[float] = None
    sigma_u_m: Optional[float] = None
    baseline_distance_m: Optional[float] = None
    label: Optional[str] = None
    role: Optional[PointRole] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WaterSurfaceReference(BaseModel):
    water_body_name: str
    water_body_type: str = "river"
    nearest_lat: float
    nearest_lon: float
    distance_from_campus_m: float
    water_surface_elevation_msl_m: float
    warning_level_msl_m: Optional[float] = None
    danger_level_msl_m: Optional[float] = None
    source: str = "reference"


class NearbySchool(BaseModel):
    school_id: str
    name: str
    board: Optional[str] = None
    address: Optional[str] = None
    centroid: Coordinate3D
    distance_from_cors_km: float
    estimated_width_m: float
    estimated_length_m: float
    estimated_perimeter_m: float
    estimated_area_sqm: float
    building_height_m: float
    floors: int = 2
    estimated_occupancy: int = 600
    ground_elevation_msl_m: float
    height_above_water_surface_m: float
    flood_risk: FloodRiskLevel
    nearest_water_body: WaterSurfaceReference
    footprint_coords: List[Tuple[float, float]] = Field(
        default_factory=list, description="Closed polygon [(lon, lat), ...]"
    )
    exits: List[SurveyWaypointInput] = Field(default_factory=list)
    assembly_points: List[SurveyWaypointInput] = Field(default_factory=list)
    source: str = "local_catalog"


class BuildingMetrics(BaseModel):
    building_id: str
    name: str
    width_m: float
    length_m: float
    perimeter_m: float
    footprint_area_sqm: float
    base_elevation_msl_m: float
    roof_elevation_msl_m: float
    building_height_m: float
    floors: int
    floor_height_m: float = 3.4
    estimated_occupancy: int = 300
    height_above_water_surface_m: float
    flood_risk: FloodRiskLevel


class ExitMetrics(BaseModel):
    exit_id: str
    label: str
    lat: float
    lon: float
    orthometric_height_m: float
    height_above_water_surface_m: float
    gate_width_m: float = 3.0
    wheelchair_accessible: bool = True
    is_passable: bool = True
    flood_risk: FloodRiskLevel


class AssemblyPointMetrics(BaseModel):
    assembly_point_id: str
    label: str
    lat: float
    lon: float
    orthometric_height_m: float
    height_above_water_surface_m: float
    area_sqm: float = 450.0
    capacity_students: int = 600
    is_safe_above_water: bool = True
    flood_risk: FloodRiskLevel


class EvacuationRouteResult(BaseModel):
    origin_id: str
    origin_label: str
    exit_id: Optional[str] = None
    exit_label: Optional[str] = None
    assembly_point_id: str
    assembly_point_label: str
    horizontal_distance_m: float = 0.0
    vertical_descent_m: float = 0.0
    total_distance_m: float
    euclidean_distance_m: float
    estimated_time_sec: float
    elevation_gain_m: float
    bottleneck_width_m: float = 2.0
    min_clearance_above_water_m: float
    assembly_height_above_water_m: float
    is_flood_passable: bool = True
    flood_risk: FloodRiskLevel
    routing_algorithm: str = "A*"
    path_node_ids: List[str]
    path_coords: List[Tuple[float, float, float]]


class CampusDimensions(BaseModel):
    width_m: float
    length_m: float
    perimeter_m: float
    area_sqm: float
    utm_epsg: int
    min_ground_elevation_msl_m: float
    max_ground_elevation_msl_m: float
    mean_ground_elevation_msl_m: float
    max_structure_height_m: float
    min_height_above_water_m: float
    mean_height_above_water_m: float
    overall_flood_risk: FloodRiskLevel


class CampusAnalysisReport(BaseModel):
    generated_at_utc: datetime
    cors_station: CorsStationSummary
    school_name: str
    school_id: Optional[str] = None
    processing_mode: str
    baseline_distance_km: float
    water_surface: WaterSurfaceReference
    campus_dimensions: CampusDimensions
    buildings: List[BuildingMetrics] = Field(default_factory=list)
    exits: List[ExitMetrics] = Field(default_factory=list)
    assembly_points: List[AssemblyPointMetrics] = Field(default_factory=list)
    evacuation_routes: List[EvacuationRouteResult] = Field(default_factory=list)
    nearest_safe_assembly: Optional[EvacuationRouteResult] = None
    total_assembly_capacity: int = 0
    total_estimated_occupancy: int = 0
    capacity_sufficient: bool = True
    geojson_path: str
    qgis_style_path: str
    geojson: Dict[str, Any]


class ProcessCampusRequest(BaseModel):
    school_id: Optional[str] = Field(
        default=None,
        description="Optional school_id from /api/v1/schools/nearby; if omitted, uses nearest school or rover survey bounds",
    )
    cors_station_id: str = "LAKH"
    water_surface_elevation_msl_m: Optional[float] = Field(
        default=None,
        description="Optional override for current river/water surface MSL height (m)",
    )
    walking_speed_mps: float = 1.25
    waypoints: List[SurveyWaypointInput] = Field(default_factory=list)
    use_rover_file: Optional[str] = Field(
        default=None,
        description="Optional filename inside data/rover/ to post-process",
    )
    exclude_blocked_exits: bool = True
    blocked_exit_ids: List[str] = Field(
        default_factory=list,
        description="Exit IDs manually marked blocked/unsafe during disaster simulation",
    )


class DisasterType(str, Enum):
    FLOOD = "flood"
    EARTHQUAKE = "earthquake"
    FIRE = "fire"
    CYCLONE = "cyclone"
    DRILL = "drill"


class AlertLevel(str, Enum):
    NORMAL = "NORMAL"
    WATCH = "WATCH"
    EVACUATE = "EVACUATE"


class LiveSimulationUpdateRequest(BaseModel):
    school_id: Optional[str] = None
    rover_file: Optional[str] = None
    disaster_type: DisasterType = DisasterType.FLOOD
    alert_level: AlertLevel = AlertLevel.NORMAL
    water_surface_elevation_msl_m: Optional[float] = None
    blocked_exit_ids: List[str] = Field(default_factory=list)
    walking_speed_mps: float = 1.25
    custom_message: Optional[str] = None
    custom_precautions: List[str] = Field(default_factory=list)


class FloodScenarioReport(BaseModel):
    school_id: str
    school_name: str
    water_body_name: str
    scenario_name: str
    water_surface_elevation_msl_m: float
    campus_min_clearance_m: float
    overall_flood_risk: FloodRiskLevel
    passable_exits_count: int
    total_exits_count: int
    safe_assembly_points_count: int
    total_assembly_points_count: int
    recommended_route: Optional[EvacuationRouteResult] = None
    blocked_or_flooded_nodes: List[str] = Field(default_factory=list)

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.config import settings
from app.models.schemas import (
    CampusAnalysisReport,
    CorsStationSummary,
    FloodScenarioReport,
    LiveSimulationUpdateRequest,
    NearbySchool,
    ProcessCampusRequest,
)
from app.services.cors_ingestor import discover_cors_station, ingest_cors_zip
from app.services.disaster_state import disaster_state
from app.services.gnss_logger_generator import generate_gnss_logger_file_for_school
from app.services.gnss_logger_parser import (
    parse_gnss_logger_file,
    write_rinex3_from_gnss_logger,
)
from app.services.pipeline import run_campus_pipeline, simulate_flood_scenarios
from app.services.rtklib_ppk import run_ppk_postprocessing
from app.services.school_discovery import find_nearby_schools

router = APIRouter(prefix="/api/v1", tags=["gnss-campus-backend"])


@router.get("/health")
def health_check() -> Dict[str, Any]:
    rnx_bin = settings.resolve_rnx2rtkp()
    cors_loaded = False
    station_id = None
    try:
        cors = discover_cors_station()
        cors_loaded = True
        station_id = cors.station_id
    except FileNotFoundError:
        pass
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "rtklib_rnx2rtkp": rnx_bin or "not_installed (using built-in Python DGNSS fallback)",
        "cors_loaded": cors_loaded,
        "active_cors_station": station_id,
    }


@router.post("/cors/upload", response_model=CorsStationSummary)
async def upload_cors_zip(file: UploadFile = File(...)) -> CorsStationSummary:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a SoI CORS .zip archive")
    dest_zip = settings.cors_dir / Path(file.filename).name
    with dest_zip.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    try:
        return ingest_cors_zip(dest_zip, settings.cors_dir)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CORS archive: {exc}") from exc


@router.get("/cors", response_model=CorsStationSummary)
def get_active_cors(station_id: Optional[str] = None) -> CorsStationSummary:
    try:
        return discover_cors_station(settings.cors_dir, station_id=station_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/schools/nearby", response_model=List[NearbySchool])
def get_nearby_schools(
    radius_km: float = Query(default=8.0, ge=0.5, le=50.0),
    water_surface_elevation_msl_m: Optional[float] = Query(default=None),
    station_id: Optional[str] = Query(default=None),
) -> List[NearbySchool]:
    try:
        cors = discover_cors_station(settings.cors_dir, station_id=station_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return find_nearby_schools(
        center_lat=cors.location.lat,
        center_lon=cors.location.lon,
        cors_msl_m=cors.location.orthometric_height_m,
        radius_km=radius_km,
        water_override_msl_m=water_surface_elevation_msl_m,
    )


@router.post("/rover/upload")
async def upload_and_process_rover(
    file: UploadFile = File(...),
    cors_station_id: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing rover filename")
    safe_name = Path(file.filename).name
    dest = settings.rover_dir / safe_name
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    cors = discover_cors_station(settings.cors_dir, station_id=cors_station_id)
    rinex_exported = None
    if dest.suffix.lower() in {".txt", ".csv"}:
        parsed = parse_gnss_logger_file(dest)
        if parsed.raw_epochs:
            rinex_path = write_rinex3_from_gnss_logger(
                parsed,
                settings.output_dir / f"{dest.stem}_rover.obs",
                approx_xyz=cors.approx_xyz_m,
            )
            rinex_exported = str(rinex_path)

    mode, epochs = run_ppk_postprocessing(dest, cors)
    return {
        "rover_file": safe_name,
        "cors_station": cors.station_id,
        "processing_mode": mode,
        "rinex3_exported_path": rinex_exported,
        "epochs_count": len(epochs),
        "epochs": [e.model_dump() for e in epochs[:100]],
    }


@router.post("/campus/process", response_model=CampusAnalysisReport)
def process_campus(request: ProcessCampusRequest) -> CampusAnalysisReport:
    try:
        return run_campus_pipeline(request)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/campus/process-upload", response_model=CampusAnalysisReport)
async def process_campus_with_uploads(
    rover_file: UploadFile = File(...),
    cors_zip: Optional[UploadFile] = File(default=None),
    school_id: Optional[str] = Form(default=None),
    water_surface_elevation_msl_m: Optional[float] = Form(default=None),
    walking_speed_mps: float = Form(default=1.25),
) -> CampusAnalysisReport:
    if cors_zip is not None and cors_zip.filename:
        zpath = settings.cors_dir / Path(cors_zip.filename).name
        with zpath.open("wb") as out:
            shutil.copyfileobj(cors_zip.file, out)
        ingest_cors_zip(zpath, settings.cors_dir)

    if not rover_file.filename:
        raise HTTPException(status_code=400, detail="Missing rover_file")
    rname = Path(rover_file.filename).name
    rpath = settings.rover_dir / rname
    with rpath.open("wb") as out:
        shutil.copyfileobj(rover_file.file, out)

    req = ProcessCampusRequest(
        school_id=school_id,
        water_surface_elevation_msl_m=water_surface_elevation_msl_m,
        walking_speed_mps=walking_speed_mps,
        use_rover_file=rname,
    )
    return run_campus_pipeline(req)


@router.get("/campus/geojson")
def download_campus_geojson() -> FileResponse:
    path = settings.output_dir / "campus_graph.geojson"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="campus_graph.geojson not generated yet. Call POST /api/v1/campus/process first.",
        )
    return FileResponse(path, media_type="application/geo+json", filename="campus_graph.geojson")


@router.get("/campus/qgis-style")
def download_qgis_style() -> FileResponse:
    path = settings.output_dir / "campus_graph.qml"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="campus_graph.qml not generated yet. Call POST /api/v1/campus/process first.",
        )
    return FileResponse(path, media_type="application/xml", filename="campus_graph.qml")


@router.get("/app/android-apk")
def download_android_apk() -> FileResponse:
    """Serve the compiled Flutter Android release APK for direct phone installation."""
    candidates = [
        settings.output_dir / "SchoolEvac.apk",
        Path(__file__).resolve().parent.parent.parent
        / "flutter_app"
        / "build"
        / "app"
        / "outputs"
        / "flutter-apk"
        / "app-release.apk",
    ]
    apk_path = next((p for p in candidates if p.exists()), None)
    if apk_path is None:
        raise HTTPException(status_code=404, detail="Android APK has not been built yet.")
    return FileResponse(
        apk_path,
        media_type="application/vnd.android.package-archive",
        filename="SchoolEvac.apk",
    )


@router.post("/rover/generate-sample")
def generate_sample_gnss_logger(
    school_id: str = Query(default="lakh_lps_gola"),
) -> Dict[str, Any]:
    """
    Generate a CORS-synchronized Google GNSS Logger `.txt` file for a nearby school
    when no physical field walk file is available yet, and return its path + details.
    """
    try:
        out_path, school, wp_count = generate_gnss_logger_file_for_school(school_id=school_id)
        return {
            "generated_file": str(out_path),
            "filename": out_path.name,
            "school_id": school.school_id,
            "school_name": school.name,
            "waypoints_count": wp_count,
            "note": "Synthesized from real SoI CORS LAKH191I.26n/.26o satellite geometry for testing/demo.",
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/campus/flood-simulation", response_model=List[FloodScenarioReport])
def run_flood_simulation(
    school_id: Optional[str] = Query(default=None),
    rover_file: Optional[str] = Query(default=None),
) -> List[FloodScenarioReport]:
    """Simulate Normal, Warning, Danger, and Severe Flash-Flood water surface levels."""
    try:
        return simulate_flood_scenarios(school_id=school_id, rover_file=rover_file)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/rover/requirements")
def get_gnss_logger_requirements() -> Dict[str, Any]:
    """Return all hardware, app settings, SoI CORS sync, and evacuation survey requirements."""
    cors = discover_cors_station()
    return {
        "cors_station": {
            "station_id": cors.station_id,
            "station_name": cors.station_name,
            "time_window_gps": {
                "start": cors.start_time_gps.isoformat() if cors.start_time_gps else None,
                "end": cors.end_time_gps.isoformat() if cors.end_time_gps else None,
            },
            "interval_sec": cors.interval_sec,
            "max_recommended_baseline_km": 15.0,
        },
        "android_app_requirements": {
            "recommended_apps": ["Google GNSS Logger (v3.x+)", "Geo++ RINEX Logger"],
            "phone_requirements": [
                "Android 8.0+ with Raw GNSS Measurements support",
                "Dual-frequency L1 + L5 GNSS chipset preferred (e.g., Snapdragon 8/7 series, Tensor, Dimensity)",
                "Duty-cycling DISABLED in Developer Options ('Force full GNSS measurements' = ON)",
            ],
            "gnss_logger_switches": {
                "Raw Measurements": True,
                "Location / Fix": True,
                "Navigation Messages": True,
                "NMEA": False,
                "RINEX Export (if enabled)": "RINEX 3.04",
            },
        },
        "evacuation_survey_points_required": [
            {"role": "perimeter", "count": "4+ corners", "dwell_sec": 30, "purpose": "Campus width, length, perimeter, area"},
            {"role": "building_corner", "count": "4 corners per block", "dwell_sec": 30, "purpose": "Building footprint & base MSL height"},
            {"role": "building_roof", "count": "1+ top floor/terrace point", "dwell_sec": 45, "purpose": "Exact building height & floor count"},
            {"role": "room_origin", "count": "1 per floor/wing stairwell", "dwell_sec": 20, "purpose": "Classroom evacuation origins & vertical descent"},
            {"role": "exit", "count": "All campus/building gates", "dwell_sec": 30, "purpose": "Exit coordinates, elevation, gate_width_m, accessibility"},
            {"role": "walkway", "count": "Key corridor/path junctions", "dwell_sec": 15, "purpose": "Walkable evacuation edges & width_m"},
            {"role": "assembly_point", "count": "All safe assembly grounds", "dwell_sec": 60, "purpose": "Area (m2), student capacity, flood clearance above water surface"},
            {"role": "water_surface", "count": "1 riverbank/canal water edge or gauge", "dwell_sec": 30, "purpose": "Baseline water surface MSL height for freeboard calculation"},
        ],
    }


@router.get("/live/state")
def get_live_disaster_state() -> Dict[str, Any]:
    """Return live evacuation state, safe routes, assembly points, precautions, and LAN URLs."""
    return disaster_state.get_payload()


@router.post("/live/simulate")
async def update_live_disaster_simulation(
    request: LiveSimulationUpdateRequest,
) -> Dict[str, Any]:
    """
    Update disaster type, water level, blocked exits, or custom alert message from the
    Host Simulator, recalculate safe routes, and push live updates to all mobile clients.
    """
    try:
        payload = disaster_state.apply_update(request)
        await disaster_state.broadcast()
        return payload
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

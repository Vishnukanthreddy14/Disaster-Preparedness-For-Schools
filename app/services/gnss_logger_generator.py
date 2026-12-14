from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.config import settings
from app.models.schemas import CorsStationSummary, NearbySchool, PointRole
from app.services.cors_ingestor import discover_cors_station, parse_rinex2_obs_epochs
from app.services.geodesy import (
    get_utm_transformers,
    orthometric_to_ellipsoidal,
    wgs84_to_ecef,
)
from app.services.gnss_logger_parser import GPS_EPOCH, SPEED_OF_LIGHT, WEEK_NANOS
from app.services.rtklib_ppk import (
    OMEGA_EARTH,
    _compute_base_prc_table,
    _datetime_to_gps_tow,
    _select_ephemeris,
    compute_gps_sat_pos_clock,
    parse_rinex2_gps_nav,
)
from app.services.school_discovery import find_nearby_schools


def _build_school_survey_waypoints(school: NearbySchool) -> List[Dict]:
    """Build a complete evacuation survey walk plan for a school campus."""
    clat, clon = school.centroid.lat, school.centroid.lon
    ground_h = school.ground_elevation_msl_m
    _, to_utm, to_wgs = get_utm_transformers(clat, clon)
    cx, cy = to_utm.transform(clon, clat)
    hl = school.estimated_length_m / 2.0
    hw = school.estimated_width_m / 2.0

    # Building dimensions inside campus
    bl_h = max(18.0, school.estimated_length_m * 0.42) / 2.0
    bw_h = max(12.0, school.estimated_width_m * 0.30) / 2.0
    b_elev = ground_h + 0.35
    roof_elev = b_elev + school.building_height_m
    floor2_elev = b_elev + (school.building_height_m * 0.66)

    plan_utm = [
        # 1. Campus Perimeter (4 corners)
        ("perim_nw", "Campus Perimeter NW", PointRole.PERIMETER, cx - hl, cy + hw, ground_h + 0.05, None, 0, None, None, None),
        ("perim_ne", "Campus Perimeter NE", PointRole.PERIMETER, cx + hl, cy + hw, ground_h + 0.10, None, 0, None, None, None),
        ("perim_se", "Campus Perimeter SE", PointRole.PERIMETER, cx + hl, cy - hw, ground_h - 0.15, None, 0, None, None, None),
        ("perim_sw", "Campus Perimeter SW", PointRole.PERIMETER, cx - hl, cy - hw, ground_h - 0.10, None, 0, None, None, None),
        # 2. Main Academic Building Footprint + Roof + Classroom Origins
        ("bldg_main_c1", "Main Block NW Corner", PointRole.BUILDING_CORNER, cx - bl_h, cy + bw_h, b_elev, "bldg_main_academic", 0, None, None, 950),
        ("bldg_main_c2", "Main Block NE Corner", PointRole.BUILDING_CORNER, cx + bl_h, cy + bw_h, b_elev, "bldg_main_academic", 0, None, None, None),
        ("bldg_main_c3", "Main Block SE Corner", PointRole.BUILDING_CORNER, cx + bl_h, cy - bw_h, b_elev, "bldg_main_academic", 0, None, None, None),
        ("bldg_main_c4", "Main Block SW Corner", PointRole.BUILDING_CORNER, cx - bl_h, cy - bw_h, b_elev, "bldg_main_academic", 0, None, None, None),
        ("bldg_main_roof", "Main Block Roof Reference", PointRole.BUILDING_ROOF, cx, cy, roof_elev, "bldg_main_academic", school.floors, None, None, None),
        ("room_gf_lobby", "Ground Floor Main Lobby", PointRole.ROOM_ORIGIN, cx + bl_h * 0.6, cy, b_elev, "bldg_main_academic", 0, 2.8, None, 400),
        ("room_2f_class", "2nd Floor Classrooms Stairwell", PointRole.ROOM_ORIGIN, cx - bl_h * 0.4, cy + bw_h * 0.3, floor2_elev, "bldg_main_academic", 2, 2.2, None, 550),
        # 3. Walkways
        ("wk_courtyard", "Central Courtyard Walkway", PointRole.WALKWAY, cx, cy + hw * 0.45, ground_h + 0.25, None, 0, 3.2, None, None),
        ("wk_east_lane", "East Driveway Walkway", PointRole.WALKWAY, cx + hl * 0.65, cy, ground_h + 0.20, None, 0, 4.0, None, None),
        # 4. Exits
        ("exit_main", "Main Gate (East)", PointRole.EXIT, cx + hl * 0.96, cy, ground_h + 0.15, None, 0, 4.5, None, None),
        ("exit_north", "North Emergency Gate", PointRole.EXIT, cx, cy + hw * 0.96, ground_h + 0.25, None, 0, 3.0, None, None),
        # 5. Assembly Points
        ("ap_ground", "Assembly Point A (Main Ground)", PointRole.ASSEMBLY_POINT, cx - hl * 0.55, cy + hw * 0.55, ground_h + 0.65, None, 0, None, 1400.0, 1200),
        ("ap_high", "Assembly Point B (Elevated Courtyard)", PointRole.ASSEMBLY_POINT, cx + hl * 0.45, cy - hw * 0.65, ground_h + 1.10, None, 0, None, 1100.0, 900),
    ]

    waypoints: List[Dict] = []
    for pid, label, role, x, y, elev_msl, bid, floor_no, width_m, area_sqm, cap in plan_utm:
        lon, lat = to_wgs.transform(x, y)
        h_ellip, _ = orthometric_to_ellipsoidal(lat, lon, elev_msl)
        waypoints.append(
            {
                "point_id": pid,
                "label": label,
                "role": role,
                "lat": round(lat, 8),
                "lon": round(lon, 8),
                "orthometric_height_m": round(elev_msl, 3),
                "ellipsoidal_height_m": round(h_ellip, 3),
                "building_id": bid,
                "floor_number": floor_no,
                "width_m": width_m,
                "area_sqm": area_sqm,
                "capacity": cap,
            }
        )
    return waypoints


def generate_gnss_logger_file_for_school(
    school_id: Optional[str] = "lakh_lps_gola",
    out_path: Optional[Path] = None,
    cors: Optional[CorsStationSummary] = None,
) -> Tuple[Path, NearbySchool, int]:
    """
    Create a physically valid, SoI-CORS-synchronized Google GNSS Logger `.txt` file
    for a nearby school evacuation walk (using real GPS satellites and ephemeris from
    `LAKH191I.26n` & `LAKH191I.26o`).
    """
    active_cors = cors or discover_cors_station()
    if not active_cors.gps_nav_file:
        raise ValueError("CORS GPS nav file is required to synthesize realistic Raw GNSS epochs")

    schools = find_nearby_schools(
        active_cors.location.lat,
        active_cors.location.lon,
        active_cors.location.orthometric_height_m,
    )
    target = next((s for s in schools if s.school_id == school_id), schools[0])
    waypoints = _build_school_survey_waypoints(target)

    ephs = parse_rinex2_gps_nav(Path(active_cors.gps_nav_file))
    prc_table = _compute_base_prc_table(active_cors, ephs)
    _, cors_epochs = parse_rinex2_obs_epochs(Path(active_cors.obs_file))

    if len(cors_epochs) < len(waypoints):
        raise ValueError("CORS file has fewer epochs than survey waypoints")

    dest = out_path or (settings.rover_dir / f"gnss_log_{target.school_id}_walk.txt")
    dest.parent.mkdir(parents=True, exist_ok=True)

    lines: List[str] = [
        "# Version: v3.0.6.4 Platform: 14 Model: Pixel 8 Pro (Dual-Frequency L1+L5)",
        f"# Note: Modeled Android GNSS Logger walk for {target.name} synchronized to SoI CORS {active_cors.station_id} ({active_cors.obs_file})",
        f"# Note: Contains L1 (1575.42 MHz) + L5 (1176.45 MHz) Raw observations & tagged evacuation Fix points",
        (
            "# Raw,utcTimeMillis,TimeNanos,LeapSecond,TimeUncertaintyNanos,"
            "FullBiasNanos,BiasNanos,BiasUncertaintyNanos,DriftNanosPerSecond,"
            "DriftUncertaintyNanosPerSecond,HardwareClockDiscontinuityCount,"
            "Svid,TimeOffsetNanos,State,ReceivedSvTimeNanos,ReceivedSvTimeUncertaintyNanos,"
            "Cn0DbHz,PseudorangeRateMetersPerSecond,PseudorangeRateUncertaintyMetersPerSecond,"
            "AccumulatedDeltaRangeState,AccumulatedDeltaRangeMeters,AccumulatedDeltaRangeUncertaintyMeters,"
            "CarrierFrequencyHz,CarrierCycles,CarrierPhase,CarrierPhaseUncertainty,"
            "MultipathIndicator,SnrInDb,ConstellationType,AgcDb,BasebandCn0DbHz"
        ),
        (
            "# Fix,Provider,LatitudeDegrees,LongitudeDegrees,AltitudeMeters,"
            "SpeedMps,AccuracyMeters,BearingDegrees,UnixTimeMillis,"
            "PointId,Role,Label,BuildingId,FloorNumber,WidthMeters,AreaSqm,Capacity,WheelchairAccessible"
        ),
    ]

    for idx, wp in enumerate(waypoints):
        ep = cors_epochs[idx]
        ts_gps: datetime = ep["timestamp"]
        ts_utc = ts_gps - timedelta(seconds=18)
        unix_ms = int((ts_utc - datetime(1970, 1, 1)).total_seconds() * 1000)
        gps_week, rx_tow = _datetime_to_gps_tow(ts_gps)
        full_bias_ns = -gps_week * WEEK_NANOS
        time_nanos = int(round(rx_tow * 1e9))
        prc_map = prc_table[idx][1] if idx < len(prc_table) else {}

        rover_xyz = np.array(
            wgs84_to_ecef(wp["lat"], wp["lon"], wp["ellipsoidal_height_m"])
        )

        # Emit Raw L1 + L5 rows for every GPS satellite visible in CORS epoch
        for sv, obs in ep["sats"].items():
            if not sv.startswith("G") or sv not in ephs or sv not in prc_map:
                continue
            eph = _select_ephemeris(ephs[sv], rx_tow)
            sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, rx_tow - 0.075)
            for _ in range(3):
                flight = float(np.linalg.norm(sat_pos - rover_xyz)) / SPEED_OF_LIGHT
                sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, rx_tow - flight - sv_clk)

            flight = float(np.linalg.norm(sat_pos - rover_xyz)) / SPEED_OF_LIGHT
            rot = OMEGA_EARTH * flight
            sat_rot = np.array(
                [
                    sat_pos[0] * math.cos(rot) + sat_pos[1] * math.sin(rot),
                    -sat_pos[0] * math.sin(rot) + sat_pos[1] * math.cos(rot),
                    sat_pos[2],
                ]
            )
            true_rho = float(np.linalg.norm(sat_rot - rover_xyz))
            measured_pr = true_rho - SPEED_OF_LIGHT * sv_clk - prc_map[sv]
            rx_sv_time_ns = int(round((rx_tow - measured_pr / SPEED_OF_LIGHT) * 1e9))
            svid = int(sv[1:])

            # L1 (1575.42 MHz)
            cn0_1 = obs.get("S1", 41.5)
            adr_1 = measured_pr * 0.01
            lines.append(
                f"Raw,{unix_ms},{time_nanos},18,5.0,{full_bias_ns},0.0,8.0,0.0,0.1,0,"
                f"{svid},0.0,9,{rx_sv_time_ns},5,{cn0_1:.1f},-240.0,0.5,1,{adr_1:.4f},0.01,"
                f"1575420000.0,,,,,,1,-10.0,{cn0_1:.1f}"
            )

            # L5 (1176.45 MHz) if observed by CORS
            if "C5" in obs:
                cn0_5 = obs.get("S5", 43.0)
                adr_5 = measured_pr * 0.01
                lines.append(
                    f"Raw,{unix_ms},{time_nanos},18,5.0,{full_bias_ns},0.0,8.0,0.0,0.1,0,"
                    f"{svid},0.0,9,{rx_sv_time_ns},5,{cn0_5:.1f},-180.0,0.5,1,{adr_5:.4f},0.01,"
                    f"1176450000.0,,,,,,1,-10.0,{cn0_5:.1f}"
                )

        # Emit tagged Fix row for this evacuation waypoint
        lines.append(
            f"Fix,GPS,{wp['lat']:.8f},{wp['lon']:.8f},{wp['ellipsoidal_height_m']:.3f},"
            f"0.0,1.8,0.0,{unix_ms},{wp['point_id']},{wp['role'].value},{wp['label']},"
            f"{wp['building_id'] or ''},{wp['floor_number']},"
            f"{wp['width_m'] if wp['width_m'] is not None else ''},"
            f"{wp['area_sqm'] if wp['area_sqm'] is not None else ''},"
            f"{wp['capacity'] if wp['capacity'] is not None else ''},true"
        )

    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest, target, len(waypoints)

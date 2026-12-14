from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import numpy as np

from app.services.cors_ingestor import discover_cors_station, parse_rinex2_obs_epochs
from app.services.geodesy import haversine_distance_m, wgs84_to_ecef
from app.services.gnss_logger_parser import (
    GPS_EPOCH,
    SPEED_OF_LIGHT,
    WEEK_NANOS,
    parse_gnss_logger_file,
    write_rinex3_from_gnss_logger,
)
from app.services.rtklib_ppk import (
    OMEGA_EARTH,
    _compute_base_prc_table,
    _datetime_to_gps_tow,
    _select_ephemeris,
    compute_gps_sat_pos_clock,
    parse_rinex2_gps_nav,
    run_ppk_postprocessing,
)


def _generate_synthetic_gnss_logger_at_school(out_path: Path) -> tuple[float, float, float]:
    """
    Generate a realistic Google GNSS Logger file at Lucknow Public School, Lakhimpur
    (27.9604 N, 80.7912 E, 143.8 m MSL -> ~80.6 m ellipsoidal) using the REAL GPS
    satellites and broadcast ephemeris from LAKH191I.26n and common atmospheric bias.
    """
    target_lat, target_lon, target_h_ellip = 27.9604, 80.7912, 80.6
    rover_xyz = np.array(wgs84_to_ecef(target_lat, target_lon, target_h_ellip))

    cors = discover_cors_station()
    ephs = parse_rinex2_gps_nav(Path(cors.gps_nav_file))  # type: ignore[arg-type]
    prc_table = _compute_base_prc_table(cors, ephs)
    _, cors_epochs = parse_rinex2_obs_epochs(Path(cors.obs_file))

    header_raw = (
        "# Raw,utcTimeMillis,TimeNanos,LeapSecond,TimeUncertaintyNanos,"
        "FullBiasNanos,BiasNanos,BiasUncertaintyNanos,DriftNanosPerSecond,"
        "DriftUncertaintyNanosPerSecond,HardwareClockDiscontinuityCount,"
        "Svid,TimeOffsetNanos,State,ReceivedSvTimeNanos,ReceivedSvTimeUncertaintyNanos,"
        "Cn0DbHz,PseudorangeRateMetersPerSecond,PseudorangeRateUncertaintyMetersPerSecond,"
        "AccumulatedDeltaRangeState,AccumulatedDeltaRangeMeters,AccumulatedDeltaRangeUncertaintyMeters,"
        "CarrierFrequencyHz,CarrierCycles,CarrierPhase,CarrierPhaseUncertainty,"
        "MultipathIndicator,SnrInDb,ConstellationType,AgcDb,BasebandCn0DbHz"
    )
    lines = ["# Version: v3.0.6.4 Platform: 14 Model: Pixel 8 Pro", header_raw]

    # Use first 4 epochs of the real SoI CORS observation window
    for ep_idx in range(4):
        ep = cors_epochs[ep_idx]
        ts: datetime = ep["timestamp"]
        gps_week, rx_tow = _datetime_to_gps_tow(ts)
        full_bias_ns = -gps_week * WEEK_NANOS
        time_nanos = int(round(rx_tow * 1e9))
        prc_map = prc_table[ep_idx][1]

        for sv, obs in ep["sats"].items():
            if not sv.startswith("G") or sv not in ephs or sv not in prc_map:
                continue
            eph = _select_ephemeris(ephs[sv], rx_tow)
            t_tx_guess = rx_tow - 0.075
            sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, t_tx_guess)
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
            # Apply inverse of CORS PRC so rover experiences realistic ionosphere/tropo delay
            measured_pr = true_rho - SPEED_OF_LIGHT * sv_clk - prc_map[sv]
            rx_sv_time_ns = int(round((rx_tow - measured_pr / SPEED_OF_LIGHT) * 1e9))
            svid = int(sv[1:])
            cn0 = obs.get("S1", 40.0)
            adr_m = measured_pr * 0.001

            lines.append(
                f"Raw,1783670400000,{time_nanos},18,5.0,{full_bias_ns},0.0,10.0,0.0,0.1,0,"
                f"{svid},0.0,9,{rx_sv_time_ns},5,{cn0:.1f},-250.0,0.5,1,{adr_m:.4f},0.01,"
                f"1575420000.0,,,,,,1,-10.0,{cn0:.1f}"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target_lat, target_lon, target_h_ellip


def test_gnss_logger_rinex3_and_dgnss_ppk(tmp_path: Path) -> None:
    log_path = tmp_path / "gnss_log_lps_school.txt"
    true_lat, true_lon, true_h = _generate_synthetic_gnss_logger_at_school(log_path)

    parsed = parse_gnss_logger_file(log_path)
    assert len(parsed.raw_epochs) == 4
    assert parsed.device_model == "Pixel 8 Pro"

    rinex_out = write_rinex3_from_gnss_logger(parsed, tmp_path / "rover.obs")
    rinex_text = rinex_out.read_text(encoding="utf-8")
    assert "3.04           OBSERVATION DATA" in rinex_text
    assert "C1C L1C D1C S1C" in rinex_text

    cors = discover_cors_station()
    mode, epochs = run_ppk_postprocessing(log_path, cors, work_dir=tmp_path)
    assert mode in ("PYTHON_DGNSS", "RTKLIB_PPK")
    assert len(epochs) == 4

    for ep in epochs:
        err_m = haversine_distance_m(true_lat, true_lon, ep.lat, ep.lon)
        assert err_m < 1.5, f"DGNSS horizontal error too large: {err_m} m"
        assert abs(ep.ellipsoidal_height_m - true_h) < 1.5
        assert ep.baseline_distance_m is not None and ep.baseline_distance_m > 1500.0

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.config import settings
from app.models.schemas import CorrectedEpoch, CorsStationSummary
from app.services.cors_ingestor import parse_rinex2_obs_epochs
from app.services.geodesy import (
    ecef_to_wgs84,
    ellipsoidal_to_orthometric,
    haversine_distance_m,
)
from app.services.gnss_logger_parser import (
    GPS_EPOCH,
    SPEED_OF_LIGHT,
    WEEK_SECONDS,
    ParsedGnssLoggerData,
    parse_gnss_logger_file,
    write_rinex3_from_gnss_logger,
)

MU_EARTH = 3.986005e14
OMEGA_EARTH = 7.2921151467e-5
F_REL = -4.442807633e-10


@dataclass
class GpsEphemeris:
    sv: str
    toc: datetime
    toc_tow: float
    af0: float
    af1: float
    af2: float
    crs: float
    delta_n: float
    m0: float
    cuc: float
    e: float
    cus: float
    sqrt_a: float
    toe: float
    cic: float
    omega0: float
    cis: float
    i0: float
    crc: float
    omega: float
    omega_dot: float
    idot: float
    week: int
    tgd: float


def _parse_float19(s: str) -> float:
    cleaned = s.strip().replace("D", "E").replace("d", "e")
    return float(cleaned) if cleaned else 0.0


def _datetime_to_gps_tow(ts: datetime) -> tuple[int, float]:
    dt = ts.replace(tzinfo=timezone.utc) - GPS_EPOCH
    total_sec = dt.total_seconds()
    week = int(total_sec // WEEK_SECONDS)
    tow = total_sec - week * WEEK_SECONDS
    return week, tow


def parse_rinex2_gps_nav(nav_path: Path) -> dict[str, list[GpsEphemeris]]:
    """Parse RINEX 2.11 GPS navigation file into per-SV ephemeris lists."""
    ephs: dict[str, list[GpsEphemeris]] = {}
    with nav_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line[60:].strip() == "END OF HEADER":
                break
        lines = [ln.rstrip("\r\n") for ln in f if ln.strip()]

    idx = 0
    while idx + 7 < len(lines):
        l0 = lines[idx]
        l1 = lines[idx + 1]
        l2 = lines[idx + 2]
        l3 = lines[idx + 3]
        l4 = lines[idx + 4]
        l5 = lines[idx + 5]
        l6 = lines[idx + 6]
        l7 = lines[idx + 7]
        idx += 8

        try:
            prn = int(l0[0:2])
            yy = int(l0[3:5])
            yr = 2000 + yy if yy < 80 else 1900 + yy
            mo = int(l0[6:8])
            dy = int(l0[9:11])
            hr = int(l0[12:14])
            mn = int(l0[15:17])
            sec = float(l0[17:22])
            toc = datetime(yr, mo, dy, hr, mn, int(sec))
            _, toc_tow = _datetime_to_gps_tow(toc)

            sv = f"G{prn:02d}"
            eph = GpsEphemeris(
                sv=sv,
                toc=toc,
                toc_tow=toc_tow,
                af0=_parse_float19(l0[22:41]),
                af1=_parse_float19(l0[41:60]),
                af2=_parse_float19(l0[60:79]),
                crs=_parse_float19(l1[22:41]),
                delta_n=_parse_float19(l1[41:60]),
                m0=_parse_float19(l1[60:79]),
                cuc=_parse_float19(l2[3:22]),
                e=_parse_float19(l2[22:41]),
                cus=_parse_float19(l2[41:60]),
                sqrt_a=_parse_float19(l2[60:79]),
                toe=_parse_float19(l3[3:22]),
                cic=_parse_float19(l3[22:41]),
                omega0=_parse_float19(l3[41:60]),
                cis=_parse_float19(l3[60:79]),
                i0=_parse_float19(l4[3:22]),
                crc=_parse_float19(l4[22:41]),
                omega=_parse_float19(l4[41:60]),
                omega_dot=_parse_float19(l4[60:79]),
                idot=_parse_float19(l5[3:22]),
                week=int(_parse_float19(l5[41:60])),
                tgd=_parse_float19(l6[41:60]),
            )
            ephs.setdefault(sv, []).append(eph)
        except ValueError:
            continue

    return ephs


def _select_ephemeris(eph_list: list[GpsEphemeris], tow_sec: float) -> GpsEphemeris:
    return min(eph_list, key=lambda ep: abs(ep.toe - tow_sec))


def compute_gps_sat_pos_clock(eph: GpsEphemeris, t_tx_tow: float) -> tuple[np.ndarray, float]:
    """Compute GPS satellite ECEF (m) and clock bias (sec) at transmission GPS TOW."""
    a = eph.sqrt_a ** 2
    n0 = math.sqrt(MU_EARTH / (a ** 3))
    tk = t_tx_tow - eph.toe
    if tk > 302400.0:
        tk -= 604800.0
    elif tk < -302400.0:
        tk += 604800.0

    n = n0 + eph.delta_n
    m_k = eph.m0 + n * tk

    e_k = m_k
    for _ in range(10):
        e_next = m_k + eph.e * math.sin(e_k)
        if abs(e_next - e_k) < 1e-12:
            e_k = e_next
            break
        e_k = e_next

    sin_e = math.sin(e_k)
    cos_e = math.cos(e_k)
    v_k = math.atan2(math.sqrt(1.0 - eph.e ** 2) * sin_e, cos_e - eph.e)
    phi_k = v_k + eph.omega

    sin_2phi = math.sin(2.0 * phi_k)
    cos_2phi = math.cos(2.0 * phi_k)

    du = eph.cus * sin_2phi + eph.cuc * cos_2phi
    dr = eph.crs * sin_2phi + eph.crc * cos_2phi
    di = eph.cis * sin_2phi + eph.cic * cos_2phi

    u_k = phi_k + du
    r_k = a * (1.0 - eph.e * cos_e) + dr
    i_k = eph.i0 + di + eph.idot * tk

    x_orb = r_k * math.cos(u_k)
    y_orb = r_k * math.sin(u_k)

    omega_k = eph.omega0 + (eph.omega_dot - OMEGA_EARTH) * tk - OMEGA_EARTH * eph.toe
    cos_om = math.cos(omega_k)
    sin_om = math.sin(omega_k)
    cos_i = math.cos(i_k)
    sin_i = math.sin(i_k)

    x = x_orb * cos_om - y_orb * cos_i * sin_om
    y = x_orb * sin_om + y_orb * cos_i * cos_om
    z = y_orb * sin_i

    dt_clk = t_tx_tow - eph.toc_tow
    if dt_clk > 302400.0:
        dt_clk -= 604800.0
    elif dt_clk < -302400.0:
        dt_clk += 604800.0
    dt_rel = F_REL * eph.e * eph.sqrt_a * sin_e
    sv_clock_bias = eph.af0 + eph.af1 * dt_clk + eph.af2 * (dt_clk ** 2) + dt_rel - eph.tgd

    return np.array([x, y, z], dtype=float), sv_clock_bias


def generate_rtklib_config(cors: CorsStationSummary, out_conf_path: Path) -> Path:
    """Write an RTKLIB rnx2rtkp PPK configuration file tailored to the SoI CORS base."""
    bx, by, bz = cors.approx_xyz_m
    conf = f"""# Auto-generated RTKLIB PPK configuration for Android Dual-Freq + SoI CORS
pos1-posmode       =kinematic
pos1-frequency     =l1+l5
pos1-soltype       =combined
pos1-elmask        =12
pos1-snrmask_r     =on
pos1-snrmask_L1    =20,20,20,20,20,20,20,20,20
pos1-dynamics      =on
pos1-tidecorr      =off
pos1-ionoopt       =brdc
pos1-tropopt       =saas
pos1-sateph        =brdc
pos1-navsys        =1
pos2-armode        =fix-and-hold
pos2-gloarmode     =off
pos2-arthres       =3.0
pos2-arlockcnt     =5
pos2-arelmask      =15
pos2-minfix        =10
pos2-maxage        =90
pos2-slipthres     =0.05
out-solformat      =llh
out-outhead        =on
out-outopt         =on
out-timesys        =gpst
out-timeform       =tow
out-height         =ellipsoidal
ant2-postype       =xyz
ant2-pos1          ={bx:.4f}
ant2-pos2          ={by:.4f}
ant2-pos3          ={bz:.4f}
"""
    out_conf_path.parent.mkdir(parents=True, exist_ok=True)
    out_conf_path.write_text(conf, encoding="utf-8")
    return out_conf_path


def parse_rtklib_pos_file(pos_path: Path, cors: CorsStationSummary) -> list[CorrectedEpoch]:
    """Parse RTKLIB .pos output (llh format) into CorrectedEpoch list."""
    epochs: list[CorrectedEpoch] = []
    q_map = {1: "RTKLIB_FIX", 2: "RTKLIB_FLOAT", 5: "SINGLE_SPP"}
    with pos_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("%"):
                continue
            parts = s.split()
            if len(parts) < 7:
                continue
            try:
                # Could be YYYY/MM/DD HH:MM:SS.SSS or GPST week tow
                if "/" in parts[0]:
                    ts = datetime.strptime(f"{parts[0]} {parts[1]}", "%Y/%m/%d %H:%M:%S.%f")
                    offset = 2
                else:
                    week = int(parts[0])
                    tow = float(parts[1])
                    ts = (GPS_EPOCH + timedelta(weeks=week, seconds=tow)).replace(tzinfo=None)
                    offset = 2
                lat = float(parts[offset])
                lon = float(parts[offset + 1])
                h_ellip = float(parts[offset + 2])
                q = int(parts[offset + 3])
                ns = int(parts[offset + 4])
                sdn = float(parts[offset + 5]) if len(parts) > offset + 5 else None
                sde = float(parts[offset + 6]) if len(parts) > offset + 6 else None
                sdu = float(parts[offset + 7]) if len(parts) > offset + 7 else None
                h_msl, _ = ellipsoidal_to_orthometric(lat, lon, h_ellip)
                baseline = haversine_distance_m(cors.location.lat, cors.location.lon, lat, lon)
                epochs.append(
                    CorrectedEpoch(
                        timestamp_gps=ts,
                        lat=lat,
                        lon=lon,
                        ellipsoidal_height_m=round(h_ellip, 3),
                        orthometric_height_m=h_msl,
                        solution_type=q_map.get(q, "RTKLIB_FLOAT"),  # type: ignore[arg-type]
                        num_satellites=ns,
                        sigma_n_m=sdn,
                        sigma_e_m=sde,
                        sigma_u_m=sdu,
                        baseline_distance_m=round(baseline, 2),
                    )
                )
            except (ValueError, IndexError):
                continue
    return epochs


def _compute_base_prc_table(
    cors: CorsStationSummary, ephs: dict[str, list[GpsEphemeris]]
) -> list[tuple[datetime, dict[str, float]]]:
    """
    Compute Pseudorange Corrections (PRC_i = rho_geom - (P_base - c * dt_sv))
    for every epoch in the SoI CORS RINEX observation file.
    """
    _, obs_epochs = parse_rinex2_obs_epochs(Path(cors.obs_file))
    base_xyz = np.array(cors.approx_xyz_m, dtype=float)
    prc_table: list[tuple[datetime, dict[str, float]]] = []

    for ep in obs_epochs:
        ts: datetime = ep["timestamp"]
        _, rx_tow = _datetime_to_gps_tow(ts)
        sats: dict[str, dict[str, float]] = ep["sats"]
        ep_prc: dict[str, float] = {}

        for sv, obs_map in sats.items():
            if not sv.startswith("G") or sv not in ephs:
                continue
            pr = obs_map.get("C1") or obs_map.get("P1")
            if pr is None or pr <= 0:
                continue
            eph = _select_ephemeris(ephs[sv], rx_tow)
            t_tx = rx_tow - pr / SPEED_OF_LIGHT
            sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, t_tx)
            t_tx_corr = t_tx - sv_clk
            sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, t_tx_corr)

            flight_time = np.linalg.norm(sat_pos - base_xyz) / SPEED_OF_LIGHT
            rot = OMEGA_EARTH * flight_time
            sat_rot = np.array(
                [
                    sat_pos[0] * math.cos(rot) + sat_pos[1] * math.sin(rot),
                    -sat_pos[0] * math.sin(rot) + sat_pos[1] * math.cos(rot),
                    sat_pos[2],
                ]
            )
            geom_range = float(np.linalg.norm(sat_rot - base_xyz))
            # PRC cancels satellite clock, ionosphere, troposphere, and broadcast orbit radial errors
            prc = geom_range - (pr + SPEED_OF_LIGHT * sv_clk)
            ep_prc[sv] = prc

        if ep_prc:
            prc_table.append((ts, ep_prc))
    return prc_table


def _lookup_prc(prc_table: list[tuple[datetime, dict[str, float]]], ts: datetime) -> dict[str, float]:
    if not prc_table:
        return {}
    # Find nearest CORS epoch (within e.g. 15 min)
    best_ts, best_map = min(prc_table, key=lambda item: abs((item[0] - ts).total_seconds()))
    if abs((best_ts - ts).total_seconds()) > 1800.0:
        return {}
    return best_map


def solve_python_dgnss(
    parsed_rover: ParsedGnssLoggerData,
    cors: CorsStationSummary,
) -> list[CorrectedEpoch]:
    """
    Pure-Python Differential GNSS (DGNSS) post-processing solver using SoI CORS
    pseudorange corrections + GPS broadcast ephemeris.
    """
    if not parsed_rover.raw_epochs:
        return []
    if not cors.gps_nav_file:
        raise ValueError("CORS station GPS navigation (.26n/.nav) file is required for DGNSS")

    ephs = parse_rinex2_gps_nav(Path(cors.gps_nav_file))
    prc_table = _compute_base_prc_table(cors, ephs)
    init_xyz = np.array(cors.approx_xyz_m, dtype=float)

    corrected: list[CorrectedEpoch] = []
    for ts in sorted(parsed_rover.raw_epochs.keys()):
        meas_list = parsed_rover.raw_epochs[ts]
        # Prefer L1 measurements for code DGNSS (one per SV)
        by_sv: dict[str, Any] = {}
        for m in meas_list:
            if m.sv.startswith("G") and m.sv in ephs:
                if m.sv not in by_sv or m.band == "1":
                    by_sv[m.sv] = m

        if len(by_sv) < 4:
            continue

        _, rx_tow = _datetime_to_gps_tow(ts)
        prc_map = _lookup_prc(prc_table, ts)
        used_dgnss = sum(1 for sv in by_sv if sv in prc_map) >= 4

        x_est = init_xyz.copy()
        clk_bias_m = 0.0
        n_sats = len(by_sv)
        pdop: float | None = None
        residuals = np.zeros(n_sats)

        for _ in range(10):
            h_rows = []
            y_vec = []
            weights = []
            for sv, m in by_sv.items():
                eph = _select_ephemeris(ephs[sv], rx_tow)
                t_tx = rx_tow - m.pseudorange_m / SPEED_OF_LIGHT
                sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, t_tx)
                sat_pos, sv_clk = compute_gps_sat_pos_clock(eph, t_tx - sv_clk)

                geom = float(np.linalg.norm(sat_pos - x_est))
                flight_time = geom / SPEED_OF_LIGHT
                rot = OMEGA_EARTH * flight_time
                sat_rot = np.array(
                    [
                        sat_pos[0] * math.cos(rot) + sat_pos[1] * math.sin(rot),
                        -sat_pos[0] * math.sin(rot) + sat_pos[1] * math.cos(rot),
                        sat_pos[2],
                    ]
                )
                diff = x_est - sat_rot
                rho = float(np.linalg.norm(diff))
                los = diff / rho

                prc_corr = prc_map.get(sv, 0.0) if used_dgnss else 0.0
                pr_corr = m.pseudorange_m + SPEED_OF_LIGHT * sv_clk + prc_corr
                pred = rho + clk_bias_m

                h_rows.append([los[0], los[1], los[2], 1.0])
                y_vec.append(pr_corr - pred)
                w = max(0.25, min(4.0, (m.cn0_dbhz / 35.0) ** 2))
                weights.append(w)

            h_mat = np.array(h_rows, dtype=float)
            y_arr = np.array(y_vec, dtype=float)
            w_mat = np.diag(weights)
            htw = h_mat.T @ w_mat
            try:
                cov = np.linalg.inv(htw @ h_mat)
                dx = cov @ (htw @ y_arr)
            except np.linalg.LinAlgError:
                break

            x_est += dx[:3]
            clk_bias_m += dx[3]
            residuals = y_arr - h_mat @ dx
            pdop = float(math.sqrt(max(0.0, np.trace(cov[:3, :3]))))
            if np.linalg.norm(dx[:3]) < 1e-4:
                break

        lat, lon, h_ellip = ecef_to_wgs84(float(x_est[0]), float(x_est[1]), float(x_est[2]))
        h_msl, _ = ellipsoidal_to_orthometric(lat, lon, h_ellip)
        rms = float(np.sqrt(np.mean(residuals ** 2))) if len(residuals) else 1.5
        baseline = haversine_distance_m(cors.location.lat, cors.location.lon, lat, lon)
        init_xyz = x_est.copy()

        tag = None
        if parsed_rover.epoch_tags:
            best_tag_ts, candidate = min(
                parsed_rover.epoch_tags.items(),
                key=lambda item: abs((item[0] - ts).total_seconds()),
            )
            if abs((best_tag_ts - ts).total_seconds()) <= 5.0:
                tag = candidate

        tag_meta = {}
        if tag is not None:
            tag_meta = {
                "point_id": tag.point_id,
                "building_id": tag.building_id,
                "floor_number": tag.floor_number,
                "width_m": tag.width_m,
                "area_sqm": tag.area_sqm,
                "capacity": tag.capacity,
                "wheelchair_accessible": tag.wheelchair_accessible,
            }

        corrected.append(
            CorrectedEpoch(
                timestamp_gps=ts,
                lat=round(lat, 8),
                lon=round(lon, 8),
                ellipsoidal_height_m=round(h_ellip, 3),
                orthometric_height_m=h_msl,
                solution_type="PYTHON_DGNSS" if used_dgnss else "SINGLE_SPP",
                num_satellites=n_sats,
                pdop=round(pdop, 2) if pdop is not None else None,
                sigma_e_m=round(rms * 0.8, 3),
                sigma_n_m=round(rms * 0.8, 3),
                sigma_u_m=round(rms * 1.4, 3),
                baseline_distance_m=round(baseline, 2),
                label=tag.label if tag else None,
                role=tag.role if tag else None,
                metadata=tag_meta,
            )
        )

    return corrected


def run_ppk_postprocessing(
    rover_path: Path,
    cors: CorsStationSummary,
    work_dir: Path | None = None,
) -> tuple[str, list[CorrectedEpoch]]:
    """
    Post-process a rover file (Google GNSS Logger .txt/.csv OR RINEX .obs/.26o)
    against a SoI CORS station using RTKLIB `rnx2rtkp` if installed, or the
    built-in Python DGNSS solver.
    """
    out_dir = work_dir or settings.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    is_rinex = rover_path.suffix.lower() in {".obs", ".rnx", ".26o", ".25o", ".24o", ".o"}
    parsed_rover: ParsedGnssLoggerData | None = None

    if is_rinex:
        rover_obs_path = rover_path
    else:
        parsed_rover = parse_gnss_logger_file(rover_path)
        if parsed_rover.raw_epochs:
            rover_obs_path = write_rinex3_from_gnss_logger(
                parsed_rover,
                out_dir / f"{rover_path.stem}_rover.obs",
                approx_xyz=cors.approx_xyz_m,
            )
        elif parsed_rover.fixes:
            # No raw pseudorange rows; normalize Fix rows
            epochs = []
            for fix in parsed_rover.fixes:
                h_msl, _ = ellipsoidal_to_orthometric(fix.lat, fix.lon, fix.altitude_m)
                epochs.append(
                    CorrectedEpoch(
                        timestamp_gps=fix.timestamp_utc,
                        lat=fix.lat,
                        lon=fix.lon,
                        ellipsoidal_height_m=round(fix.altitude_m, 3),
                        orthometric_height_m=h_msl,
                        solution_type="GNSS_LOGGER_FIX",
                        num_satellites=0,
                        sigma_e_m=fix.accuracy_m,
                        sigma_n_m=fix.accuracy_m,
                        baseline_distance_m=round(
                            haversine_distance_m(
                                cors.location.lat, cors.location.lon, fix.lat, fix.lon
                            ),
                            2,
                        ),
                        label=fix.label,
                        role=fix.role,
                    )
                )
            return "GNSS_LOGGER_FIX", epochs
        else:
            raise ValueError(f"No Raw or Fix records found in {rover_path.name}")

    rnx2rtkp_bin = settings.resolve_rnx2rtkp()
    if rnx2rtkp_bin and cors.gps_nav_file:
        conf_path = generate_rtklib_config(cors, out_dir / "rtklib_ppk.conf")
        pos_path = out_dir / f"{rover_path.stem}_ppk.pos"
        cmd = [
            rnx2rtkp_bin,
            "-k",
            str(conf_path),
            "-o",
            str(pos_path),
            str(rover_obs_path),
            str(cors.obs_file),
            str(cors.gps_nav_file),
        ]
        if cors.glonass_nav_file:
            cmd.append(str(cors.glonass_nav_file))

        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0 and pos_path.exists():
            epochs = parse_rtklib_pos_file(pos_path, cors)
            if epochs:
                return "RTKLIB_PPK", epochs

    if parsed_rover is not None and parsed_rover.raw_epochs:
        epochs = solve_python_dgnss(parsed_rover, cors)
        return "PYTHON_DGNSS", epochs

    raise RuntimeError(
        "RTKLIB `rnx2rtkp` is not installed and rover file is already RINEX; "
        "install RTKLIB (`brew install rtklib` or build `rnx2rtkp`) or upload Google GNSS Logger raw `.txt`."
    )

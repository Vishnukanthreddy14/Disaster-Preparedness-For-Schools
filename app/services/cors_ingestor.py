from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import settings
from app.models.schemas import CorsStationSummary
from app.services.geodesy import ecef_to_wgs84, make_coordinate_3d

OBS_EXTENSIONS = {".26o", ".25o", ".24o", ".23o", ".obs", ".rnx", ".o"}
GPS_NAV_EXTENSIONS = {".26n", ".25n", ".24n", ".23n", ".nav", ".n"}
GLO_NAV_EXTENSIONS = {".26g", ".25g", ".24g", ".23g", ".g"}


def _parse_rinex_header(obs_path: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "rinex_version": "2.11",
        "marker_name": obs_path.stem[:4].upper(),
        "marker_number": "",
        "receiver_type": None,
        "antenna_type": None,
        "approx_xyz": (0.0, 0.0, 0.0),
        "interval_sec": None,
        "first_obs": None,
        "obs_types": [],
    }
    obs_types: list[str] = []
    with obs_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            label = line[60:].strip()
            body = line[:60]
            if label == "RINEX VERSION / TYPE":
                meta["rinex_version"] = body[:20].strip()
            elif label == "MARKER NAME":
                meta["marker_name"] = body.strip() or meta["marker_name"]
            elif label == "MARKER NUMBER":
                meta["marker_number"] = body.strip()
            elif label == "REC # / TYPE / VERS":
                meta["receiver_type"] = body[20:40].strip() or body.strip()
            elif label == "ANT # / TYPE":
                meta["antenna_type"] = body[20:40].strip() or body.strip()
            elif label == "APPROX POSITION XYZ":
                parts = body.split()
                if len(parts) >= 3:
                    meta["approx_xyz"] = (float(parts[0]), float(parts[1]), float(parts[2]))
            elif label == "INTERVAL":
                try:
                    meta["interval_sec"] = float(body.strip())
                except ValueError:
                    pass
            elif label == "TIME OF FIRST OBS":
                parts = body[:43].split()
                if len(parts) >= 6:
                    yr, mo, dy, hr, mn = map(int, parts[:5])
                    sec = float(parts[5])
                    sec_i = int(sec)
                    usec = int(round((sec - sec_i) * 1e6))
                    meta["first_obs"] = datetime(yr, mo, dy, hr, mn, sec_i, usec)
            elif label == "# / TYPES OF OBSERV":
                tokens = body.split()
                if not obs_types and tokens and tokens[0].isdigit():
                    tokens = tokens[1:]
                obs_types.extend(tokens)
            elif label == "END OF HEADER":
                break
    meta["obs_types"] = obs_types
    return meta


def _parse_soi_summary_txt(txt_path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {}
    if not txt_path.exists():
        return info
    text = txt_path.read_text(encoding="utf-8", errors="ignore")
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = [p.strip() for p in line.split(":", 1)]
        kl = k.lower()
        if kl == "order id":
            info["order_id"] = v
        elif kl == "station":
            info["station_name"] = v
        elif kl == "available epochs":
            try:
                info["available_epochs"] = int(v)
            except ValueError:
                pass
        elif kl == "interval [sec]":
            try:
                info["interval_sec"] = float(v)
            except ValueError:
                pass
        elif kl == "start time (gps)":
            try:
                info["start_time_gps"] = datetime.strptime(v, "%d-%m-%Y %H:%M:%S")
            except ValueError:
                pass
        elif kl == "end time (gps)":
            try:
                info["end_time_gps"] = datetime.strptime(v, "%d-%m-%Y %H:%M:%S")
            except ValueError:
                pass
    return info


def ingest_cors_zip(zip_path: Path, target_dir: Path | None = None) -> CorsStationSummary:
    """Extract an uploaded SoI CORS .zip archive and parse its station metadata."""
    dest = target_dir or settings.cors_dir
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            safe_name = Path(member.filename).name
            if not safe_name:
                continue
            with zf.open(member) as src, (dest / safe_name).open("wb") as out:
                out.write(src.read())
    return discover_cors_station(dest)


def discover_cors_station(cors_dir: Path | None = None, station_id: str | None = None) -> CorsStationSummary:
    """Locate RINEX observation, navigation, and summary files in cors_dir."""
    directory = cors_dir or settings.cors_dir
    if not directory.exists():
        raise FileNotFoundError(f"CORS directory not found: {directory}")

    files = sorted(p for p in directory.iterdir() if p.is_file())
    obs_candidates = [
        p for p in files
        if p.suffix.lower() in OBS_EXTENSIONS or re.match(r"^\.\d{2}o$", p.suffix.lower())
    ]
    if station_id:
        filtered = [p for p in obs_candidates if station_id.lower() in p.name.lower()]
        if filtered:
            obs_candidates = filtered

    if not obs_candidates:
        raise FileNotFoundError(f"No RINEX observation file found in {directory}")

    obs_path = obs_candidates[0]
    stem = obs_path.stem
    gps_nav = next(
        (
            p for p in files
            if p.stem == stem and (p.suffix.lower() in GPS_NAV_EXTENSIONS or re.match(r"^\.\d{2}n$", p.suffix.lower()))
        ),
        None,
    )
    glo_nav = next(
        (
            p for p in files
            if p.stem == stem and (p.suffix.lower() in GLO_NAV_EXTENSIONS or re.match(r"^\.\d{2}g$", p.suffix.lower()))
        ),
        None,
    )
    txt_summary = next((p for p in files if p.stem == stem and p.suffix.lower() == ".txt"), None)

    header = _parse_rinex_header(obs_path)
    txt_info = _parse_soi_summary_txt(txt_summary) if txt_summary else {}

    x, y, z = header["approx_xyz"]
    lat, lon, h_ellip = ecef_to_wgs84(x, y, z)
    coord = make_coordinate_3d(lat, lon, ellipsoidal_height_m=h_ellip)

    station_code = header["marker_name"] or stem[:4].upper()
    station_name = txt_info.get("station_name") or header["marker_number"] or station_code

    return CorsStationSummary(
        station_id=station_code,
        station_name=station_name,
        order_id=txt_info.get("order_id"),
        rinex_version=header["rinex_version"],
        receiver_type=header["receiver_type"],
        antenna_type=header["antenna_type"],
        approx_xyz_m=(x, y, z),
        location=coord,
        start_time_gps=txt_info.get("start_time_gps") or header["first_obs"],
        end_time_gps=txt_info.get("end_time_gps"),
        interval_sec=txt_info.get("interval_sec") or header["interval_sec"],
        available_epochs=txt_info.get("available_epochs"),
        observation_types=header["obs_types"],
        obs_file=str(obs_path),
        gps_nav_file=str(gps_nav) if gps_nav else None,
        glonass_nav_file=str(glo_nav) if glo_nav else None,
        summary_file=str(txt_summary) if txt_summary else None,
    )


def parse_rinex2_obs_epochs(obs_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Fast, zero-dependency RINEX 2.11 observation epoch parser.
    Returns (header_meta, [{"timestamp": datetime, "sats": {sv: {obs_type: float}}}])
    """
    header = _parse_rinex_header(obs_path)
    obs_types: list[str] = header["obs_types"]
    n_obs = len(obs_types)
    lines_per_sv = (n_obs + 4) // 5  # 5 obs per 80-char line (16 chars per obs: 14.3f + LLI + SSI)

    epochs: list[dict[str, Any]] = []
    with obs_path.open("r", encoding="utf-8", errors="ignore") as f:
        # Skip header
        for line in f:
            if line[60:].strip() == "END OF HEADER":
                break

        lines = f.readlines()

    idx = 0
    total = len(lines)
    while idx < total:
        line = lines[idx]
        idx += 1
        if len(line.strip()) == 0:
            continue
        # Epoch header line: yy mm dd hh mm ss.sssssss  flag nsat [sat list...]
        try:
            yy = int(line[1:3])
            yr = 2000 + yy if yy < 80 else 1900 + yy
            mo = int(line[4:6])
            dy = int(line[7:9])
            hr = int(line[10:12])
            mn = int(line[13:15])
            sec = float(line[15:26])
            flag = int(line[28:29])
            nsat = int(line[29:32])
        except ValueError:
            continue

        if flag not in (0, 1):
            # Skip event/special lines
            idx += nsat
            continue

        sec_i = int(sec)
        usec = int(round((sec - sec_i) * 1e6))
        ts = datetime(yr, mo, dy, hr, mn, sec_i, usec)

        sat_chunk = line[32:68].rstrip("\r\n")
        sats: list[str] = []
        for k in range(0, len(sat_chunk), 3):
            sv = sat_chunk[k : k + 3].strip()
            if sv:
                sats.append(sv.replace(" ", "0"))

        while len(sats) < nsat and idx < total:
            cont = lines[idx][32:68].rstrip("\r\n")
            idx += 1
            for k in range(0, len(cont), 3):
                sv = cont[k : k + 3].strip()
                if sv:
                    sats.append(sv.replace(" ", "0"))

        sat_obs: dict[str, dict[str, float]] = {}
        for sv in sats[:nsat]:
            obs_map: dict[str, float] = {}
            for line_no in range(lines_per_sv):
                if idx >= total:
                    break
                oline = lines[idx].rstrip("\r\n")
                idx += 1
                for col in range(5):
                    obs_idx = line_no * 5 + col
                    if obs_idx >= n_obs:
                        break
                    val_str = oline[col * 16 : col * 16 + 14].strip()
                    if val_str:
                        try:
                            obs_map[obs_types[obs_idx]] = float(val_str)
                        except ValueError:
                            pass
            sat_obs[sv] = obs_map

        epochs.append({"timestamp": ts, "sats": sat_obs})

    return header, epochs

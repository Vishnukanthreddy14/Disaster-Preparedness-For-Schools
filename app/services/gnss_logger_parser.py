from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.models.schemas import PointRole, SurveyWaypointInput
from app.services.geodesy import make_coordinate_3d

SPEED_OF_LIGHT = 299792458.0
GPS_EPOCH = datetime(1980, 1, 6, 0, 0, 0, tzinfo=timezone.utc)
WEEK_SECONDS = 604800
WEEK_NANOS = WEEK_SECONDS * 1_000_000_000

CONSTELLATION_MAP = {
    "1": "G",  # GPS
    "3": "R",  # GLONASS
    "4": "J",  # QZSS
    "5": "C",  # BeiDou
    "6": "E",  # Galileo
    "7": "I",  # IRNSS / NavIC
}


@dataclass
class GnssRawMeasurement:
    timestamp_gps: datetime
    gps_week: int
    gps_tow_sec: float
    sv: str
    band: str  # "1" (L1), "5" (L5), etc.
    pseudorange_m: float
    carrier_phase_cycles: Optional[float]
    doppler_hz: Optional[float]
    cn0_dbhz: float
    carrier_freq_hz: float


@dataclass
class GnssFixRecord:
    timestamp_utc: datetime
    lat: float
    lon: float
    altitude_m: float
    accuracy_m: Optional[float] = None
    provider: str = "GPS"
    label: Optional[str] = None
    role: Optional[PointRole] = None
    point_id: Optional[str] = None
    building_id: Optional[str] = None
    floor_number: Optional[int] = None
    width_m: Optional[float] = None
    area_sqm: Optional[float] = None
    capacity: Optional[int] = None
    wheelchair_accessible: bool = True


@dataclass
class ParsedGnssLoggerData:
    raw_epochs: Dict[datetime, List[GnssRawMeasurement]] = field(default_factory=dict)
    fixes: List[GnssFixRecord] = field(default_factory=list)
    epoch_tags: Dict[datetime, GnssFixRecord] = field(default_factory=dict)
    source_format: str = "gnss_logger_txt"
    device_model: Optional[str] = None
    notes: List[str] = field(default_factory=list)


def _band_from_freq(freq_hz: float) -> str:
    if freq_hz <= 0 or abs(freq_hz - 1575.42e6) < 30e6:
        return "1"
    if abs(freq_hz - 1176.45e6) < 25e6:
        return "5"
    if abs(freq_hz - 1227.60e6) < 25e6:
        return "2"
    return "1"


def _gps_time_from_raw(
    time_nanos: float,
    time_offset_nanos: float,
    full_bias_nanos: float,
    bias_nanos: float,
) -> Tuple[int, float, datetime]:
    t_rx_gps_ns = time_nanos + time_offset_nanos - (full_bias_nanos + bias_nanos)
    gps_week = int(math.floor(t_rx_gps_ns / WEEK_NANOS))
    tow_ns = t_rx_gps_ns - gps_week * WEEK_NANOS
    tow_sec = tow_ns * 1e-9
    ts = (GPS_EPOCH + timedelta(weeks=gps_week, seconds=tow_sec)).replace(tzinfo=None)
    return gps_week, tow_sec, ts


def parse_gnss_logger_file(file_path: Path) -> ParsedGnssLoggerData:
    """
    Parse Google's Android GNSS Logger output file (`gnss_log_*.txt`).
    Extracts `Raw` GNSS measurements, `Fix` rows, and optional `# Waypoint` /
    extended Fix evacuation tags (`point_id`, `role`, `label`, `building_id`,
    `floor_number`, `width_m`, `area_sqm`, `capacity`).
    """
    result = ParsedGnssLoggerData()
    raw_headers: Optional[List[str]] = None
    fix_headers: Optional[List[str]] = None
    valid_roles = {r.value for r in PointRole}

    with file_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                if "Model:" in line:
                    result.device_model = line.split("Model:", 1)[1].strip()
                if line.startswith("# Note:"):
                    result.notes.append(line[7:].strip())
                if line.startswith("# Raw,"):
                    raw_headers = [c.strip() for c in line[2:].split(",")]
                elif line.startswith("# Fix,"):
                    fix_headers = [c.strip() for c in line[2:].split(",")]
                continue

            parts = next(csv.reader([line]))
            if not parts:
                continue
            rec_type = parts[0].strip()

            if rec_type == "Raw":
                if raw_headers is None:
                    raw_headers = [
                        "Raw", "utcTimeMillis", "TimeNanos", "LeapSecond", "TimeUncertaintyNanos",
                        "FullBiasNanos", "BiasNanos", "BiasUncertaintyNanos", "DriftNanosPerSecond",
                        "DriftUncertaintyNanosPerSecond", "HardwareClockDiscontinuityCount",
                        "Svid", "TimeOffsetNanos", "State", "ReceivedSvTimeNanos",
                        "ReceivedSvTimeUncertaintyNanos", "Cn0DbHz", "PseudorangeRateMetersPerSecond",
                        "PseudorangeRateUncertaintyMetersPerSecond", "AccumulatedDeltaRangeState",
                        "AccumulatedDeltaRangeMeters", "AccumulatedDeltaRangeUncertaintyMeters",
                        "CarrierFrequencyHz", "CarrierCycles", "CarrierPhase",
                        "CarrierPhaseUncertainty", "MultipathIndicator", "SnrInDb",
                        "ConstellationType", "AgcDb", "BasebandCn0DbHz",
                    ]
                row = dict(zip(raw_headers, parts))
                try:
                    const_code = CONSTELLATION_MAP.get(str(row.get("ConstellationType", "1")).strip())
                    if const_code is None:
                        continue
                    svid = int(float(row["Svid"]))
                    sv = f"{const_code}{svid:02d}"

                    state = int(float(row.get("State", "0") or 0))
                    if const_code == "G" and not (state & 0x01 and state & 0x08):
                        continue

                    time_nanos = float(row["TimeNanos"])
                    time_offset = float(row.get("TimeOffsetNanos") or 0.0)
                    full_bias = float(row["FullBiasNanos"])
                    bias = float(row.get("BiasNanos") or 0.0)
                    rx_sv_time_ns = float(row["ReceivedSvTimeNanos"])

                    gps_week, tow_sec, _ = _gps_time_from_raw(
                        time_nanos, time_offset, full_bias, bias
                    )
                    rounded_tow = round(tow_sec, 1)
                    ts_epoch = (GPS_EPOCH + timedelta(weeks=gps_week, seconds=rounded_tow)).replace(
                        tzinfo=None
                    )

                    t_rx_tow_ns = tow_sec * 1e9
                    dt_ns = t_rx_tow_ns - rx_sv_time_ns
                    if dt_ns > WEEK_NANOS / 2:
                        dt_ns -= WEEK_NANOS
                    elif dt_ns < -WEEK_NANOS / 2:
                        dt_ns += WEEK_NANOS

                    pr_m = dt_ns * 1e-9 * SPEED_OF_LIGHT
                    if not (15_000_000.0 <= pr_m <= 30_000_000.0):
                        continue

                    freq_hz = float(row.get("CarrierFrequencyHz") or 1575.42e6)
                    if freq_hz <= 0:
                        freq_hz = 1575.42e6
                    wavelength = SPEED_OF_LIGHT / freq_hz
                    band = _band_from_freq(freq_hz)

                    adr_state = int(float(row.get("AccumulatedDeltaRangeState") or 0))
                    adr_m = row.get("AccumulatedDeltaRangeMeters", "")
                    carrier_cycles: Optional[float] = None
                    if adr_m not in ("", None) and (adr_state & 0x01):
                        carrier_cycles = float(adr_m) / wavelength

                    pr_rate = row.get("PseudorangeRateMetersPerSecond", "")
                    doppler_hz = (-float(pr_rate) / wavelength) if pr_rate not in ("", None) else None
                    cn0 = float(row.get("Cn0DbHz") or 0.0)

                    meas = GnssRawMeasurement(
                        timestamp_gps=ts_epoch,
                        gps_week=gps_week,
                        gps_tow_sec=rounded_tow,
                        sv=sv,
                        band=band,
                        pseudorange_m=pr_m,
                        carrier_phase_cycles=carrier_cycles,
                        doppler_hz=doppler_hz,
                        cn0_dbhz=cn0,
                        carrier_freq_hz=freq_hz,
                    )
                    result.raw_epochs.setdefault(ts_epoch, []).append(meas)
                except (KeyError, ValueError):
                    continue

            elif rec_type == "Fix":
                if fix_headers is None:
                    fix_headers = [
                        "Fix", "Provider", "LatitudeDegrees", "LongitudeDegrees",
                        "AltitudeMeters", "SpeedMps", "AccuracyMeters", "BearingDegrees",
                        "UnixTimeMillis",
                    ]
                row = dict(zip(fix_headers, parts))
                try:
                    lat = float(row["LatitudeDegrees"])
                    lon = float(row["LongitudeDegrees"])
                    alt = float(row.get("AltitudeMeters") or 0.0)
                    acc = float(row["AccuracyMeters"]) if row.get("AccuracyMeters") else None
                    unix_ms = float(row.get("UnixTimeMillis") or 0.0)
                    ts_utc = (
                        datetime.fromtimestamp(unix_ms / 1000.0, tz=timezone.utc).replace(tzinfo=None)
                        if unix_ms > 0
                        else datetime.utcnow()
                    )
                    role_str = (row.get("Role") or "").strip()
                    role = PointRole(role_str) if role_str in valid_roles else None
                    fix_rec = GnssFixRecord(
                        timestamp_utc=ts_utc,
                        lat=lat,
                        lon=lon,
                        altitude_m=alt,
                        accuracy_m=acc,
                        provider=row.get("Provider", "GPS"),
                        label=(row.get("Label") or "").strip() or None,
                        role=role,
                        point_id=(row.get("PointId") or "").strip() or None,
                        building_id=(row.get("BuildingId") or "").strip() or None,
                        floor_number=int(row["FloorNumber"]) if row.get("FloorNumber") else None,
                        width_m=float(row["WidthMeters"]) if row.get("WidthMeters") else None,
                        area_sqm=float(row["AreaSqm"]) if row.get("AreaSqm") else None,
                        capacity=int(row["Capacity"]) if row.get("Capacity") else None,
                        wheelchair_accessible=(
                            str(row.get("WheelchairAccessible", "true")).lower() != "false"
                        ),
                    )
                    result.fixes.append(fix_rec)
                    # GPS time = UTC + 18s leap seconds (current epoch)
                    ts_gps_approx = (ts_utc + timedelta(seconds=18)).replace(microsecond=0)
                    result.epoch_tags[ts_gps_approx] = fix_rec
                except (KeyError, ValueError):
                    continue

    return result


def write_rinex3_from_gnss_logger(
    parsed: ParsedGnssLoggerData,
    output_obs_path: Path,
    approx_xyz: Optional[Tuple[float, float, float]] = None,
    marker_name: str = "ROVER",
) -> Path:
    if not parsed.raw_epochs:
        raise ValueError("No valid Raw GNSS epochs found to export RINEX 3.04")

    sorted_epochs = sorted(parsed.raw_epochs.keys())
    first_ts = sorted_epochs[0]
    if approx_xyz is None:
        if parsed.fixes:
            from app.services.geodesy import wgs84_to_ecef

            f0 = parsed.fixes[0]
            approx_xyz = wgs84_to_ecef(f0.lat, f0.lon, f0.altitude_m)
        else:
            approx_xyz = (0.0, 0.0, 0.0)

    lines: List[str] = []
    lines.append(f"     3.04           OBSERVATION DATA    M: Mixed            RINEX VERSION / TYPE")
    lines.append(f"GNSS-LOGGER-BE      ANTIGRAVITY         {datetime.utcnow():%Y%m%d %H%M%S} UTC PGM / RUN BY / DATE ")
    lines.append(f"{marker_name:<60}MARKER NAME         ")
    lines.append(f"{'ANDROID':<20}{'GNSS_LOGGER':<20}{parsed.device_model or 'DUAL_FREQ':<20}REC # / TYPE / VERS ")
    lines.append(f"{'':<20}{'ANDROID_INTERNAL':<40}ANT # / TYPE        ")
    lines.append(
        f"{approx_xyz[0]:14.4f}{approx_xyz[1]:14.4f}{approx_xyz[2]:14.4f}                  APPROX POSITION XYZ "
    )
    lines.append(f"        0.0000        0.0000        0.0000                  ANTENNA: DELTA H/E/N")
    lines.append(f"G    8 C1C L1C D1C S1C C5Q L5Q D5Q S5Q                      SYS / # / OBS TYPES ")
    lines.append(
        f"  {first_ts.year:4d}    {first_ts.month:02d}    {first_ts.day:02d}    "
        f"{first_ts.hour:02d}    {first_ts.minute:02d}   {first_ts.second + first_ts.microsecond * 1e-6:10.7f}     GPS         TIME OF FIRST OBS   "
    )
    lines.append(f"                                                            END OF HEADER       ")

    def _fmt_val(val: Optional[float]) -> str:
        if val is None:
            return "                "
        return f"{val:14.3f}  "

    for ts in sorted_epochs:
        meas_list = parsed.raw_epochs[ts]
        by_sv: Dict[str, Dict[str, GnssRawMeasurement]] = {}
        for m in meas_list:
            if m.sv.startswith("G"):
                by_sv.setdefault(m.sv, {})[m.band] = m
        if not by_sv:
            continue

        sec_float = ts.second + ts.microsecond * 1e-6
        lines.append(
            f"> {ts.year:4d} {ts.month:02d} {ts.day:02d} {ts.hour:02d} {ts.minute:02d} {sec_float:10.7f}  0 {len(by_sv):2d}"
        )
        for sv in sorted(by_sv.keys()):
            bands = by_sv[sv]
            m1 = bands.get("1")
            m5 = bands.get("5")
            row = sv
            for m in (m1, m5):
                if m is None:
                    row += " " * 64
                else:
                    row += (
                        _fmt_val(m.pseudorange_m)
                        + _fmt_val(m.carrier_phase_cycles)
                        + _fmt_val(m.doppler_hz)
                        + _fmt_val(m.cn0_dbhz)
                    )
            lines.append(row)

    output_obs_path.parent.mkdir(parents=True, exist_ok=True)
    output_obs_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_obs_path


def gnss_fixes_to_waypoints(parsed: ParsedGnssLoggerData) -> List[SurveyWaypointInput]:
    waypoints: List[SurveyWaypointInput] = []
    for idx, fix in enumerate(parsed.fixes):
        coord = make_coordinate_3d(fix.lat, fix.lon, ellipsoidal_height_m=fix.altitude_m)
        waypoints.append(
            SurveyWaypointInput(
                point_id=fix.point_id or f"wp_{idx+1:03d}",
                label=fix.label or f"Waypoint {idx+1}",
                role=fix.role or PointRole.PERIMETER,
                lat=coord.lat,
                lon=coord.lon,
                ellipsoidal_height_m=coord.ellipsoidal_height_m,
                orthometric_height_m=coord.orthometric_height_m,
                building_id=fix.building_id,
                floor_number=fix.floor_number,
                width_m=fix.width_m,
                area_sqm=fix.area_sqm,
                capacity=fix.capacity,
                wheelchair_accessible=fix.wheelchair_accessible,
                timestamp_gps=fix.timestamp_utc,
                metadata={"accuracy_m": fix.accuracy_m, "provider": fix.provider},
            )
        )
    return waypoints

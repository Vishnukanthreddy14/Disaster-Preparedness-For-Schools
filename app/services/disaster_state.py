from __future__ import annotations

import socket
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket

from app.models.schemas import (
    AlertLevel,
    CampusAnalysisReport,
    DisasterType,
    LiveSimulationUpdateRequest,
    ProcessCampusRequest,
)
from app.services.pipeline import run_campus_pipeline

DISASTER_PRECAUTIONS: Dict[DisasterType, List[str]] = {
    DisasterType.FLOOD: [
        "Move immediately to elevated assembly points with > 2.0 m clearance above water surface.",
        "Avoid low-lying gates or flooded walkways (< 0.30 m clearance) marked RED on your route.",
        "Never walk or drive through fast-moving floodwater; stay on paved elevated paths.",
        "Keep emergency kits, attendance rosters, and drinking water on the upper floor or safe zone.",
    ],
    DisasterType.EARTHQUAKE: [
        "DROP, COVER, and HOLD ON until shaking stops, then evacuate calmly via stairwells.",
        "Stay clear of tall masonry walls, glass facades, and overhead power lines along exits.",
        "Do NOT use elevators; follow the green verified GNSS evacuation route to open assembly grounds.",
        "Account for all students at the assigned Assembly Point before re-entry.",
    ],
    DisasterType.FIRE: [
        "Stay low beneath smoke and evacuate immediately using the nearest unblocked exit gate.",
        "Do NOT re-enter the building or use blocked exits marked RED by the control desk.",
        "Teachers: take classroom attendance sheets and lead students upwind to the Assembly Point.",
    ],
    DisasterType.CYCLONE: [
        "If wind speed is severe, shelter in reinforced ground/1st-floor interior rooms away from glass.",
        "When directed to evacuate, avoid trees and weak roofing; use reinforced elevated safe zones.",
        "Monitor host evacuation status for sudden water-level rise or gate obstructions.",
    ],
    DisasterType.DRILL: [
        "Routine preparedness drill: walk briskly in single file to your assigned Assembly Point.",
        "Verify exit gate clearance and measure actual evacuation time against the GNSS route ETA.",
    ],
}


def get_host_lan_ips() -> List[str]:
    """Discover non-loopback IPv4 LAN addresses for Android / cross-origin clients."""
    ips: List[str] = []
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        sock.close()
        if ip and not ip.startswith("127."):
            ips.append(ip)
    except Exception:
        pass
    try:
        hostname_ips = socket.gethostbyname_ex(socket.gethostname())[2]
        for ip in hostname_ips:
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips


class DisasterStateManager:
    """Holds live disaster simulation state and broadcasts updates to mobile WebSocket clients."""

    def __init__(self) -> None:
        self.school_id: str = "lakh_lps_gola"
        self.rover_file: Optional[str] = "gnss_log_lakh_lps_gola_walk.txt"
        self.disaster_type: DisasterType = DisasterType.FLOOD
        self.alert_level: AlertLevel = AlertLevel.NORMAL
        self.water_surface_elevation_msl_m: Optional[float] = None
        self.blocked_exit_ids: List[str] = []
        self.walking_speed_mps: float = 1.25
        self.custom_message: str = "System Normal. Campus routes & assembly points verified via SoI CORS."
        self.custom_precautions: List[str] = []
        self.updated_at_utc: datetime = datetime.now(timezone.utc)
        self._cached_report: Optional[CampusAnalysisReport] = None
        self._ws_clients: Set[WebSocket] = set()

    def _ensure_report(self) -> CampusAnalysisReport:
        if self._cached_report is None:
            self.recompute()
        assert self._cached_report is not None
        return self._cached_report

    def recompute(self) -> CampusAnalysisReport:
        rover_to_use = self.rover_file
        try:
            report = run_campus_pipeline(
                ProcessCampusRequest(
                    school_id=self.school_id,
                    use_rover_file=rover_to_use,
                    water_surface_elevation_msl_m=self.water_surface_elevation_msl_m,
                    walking_speed_mps=self.walking_speed_mps,
                    blocked_exit_ids=self.blocked_exit_ids,
                )
            )
        except FileNotFoundError:
            report = run_campus_pipeline(
                ProcessCampusRequest(
                    school_id=self.school_id,
                    water_surface_elevation_msl_m=self.water_surface_elevation_msl_m,
                    walking_speed_mps=self.walking_speed_mps,
                    blocked_exit_ids=self.blocked_exit_ids,
                )
            )
        self._cached_report = report
        if self.water_surface_elevation_msl_m is None:
            self.water_surface_elevation_msl_m = report.water_surface.water_surface_elevation_msl_m
        self.updated_at_utc = datetime.now(timezone.utc)
        return report

    def apply_update(self, req: LiveSimulationUpdateRequest) -> Dict[str, Any]:
        if req.school_id and req.school_id != self.school_id:
            self.school_id = req.school_id
            if req.rover_file is None:
                self.rover_file = (
                    "gnss_log_lakh_lps_gola_walk.txt"
                    if self.school_id == "lakh_lps_gola"
                    else None
                )
        elif req.school_id:
            self.school_id = req.school_id
        if req.rover_file is not None:
            self.rover_file = req.rover_file or None
        self.disaster_type = req.disaster_type
        self.alert_level = req.alert_level
        self.water_surface_elevation_msl_m = req.water_surface_elevation_msl_m
        self.blocked_exit_ids = list(req.blocked_exit_ids)
        self.walking_speed_mps = req.walking_speed_mps
        self.custom_precautions = list(req.custom_precautions)

        report = self.recompute()
        risk = report.campus_dimensions.overall_flood_risk.value
        # Auto-escalate alert_level when simulated water level causes CAUTION or CRITICAL flood risk
        if risk == "CRITICAL":
            self.alert_level = AlertLevel.EVACUATE
        elif risk == "CAUTION" and self.alert_level == AlertLevel.NORMAL:
            self.alert_level = AlertLevel.WATCH

        if req.custom_message is not None and req.custom_message.strip():
            self.custom_message = req.custom_message.strip()
        else:
            if self.alert_level == AlertLevel.EVACUATE or risk == "CRITICAL":
                self.custom_message = (
                    f"EVACUATE NOW ({self.disaster_type.value.upper()}): Proceed to "
                    f"{report.nearest_safe_assembly.assembly_point_label if report.nearest_safe_assembly else 'Safe Assembly Point'}."
                )
            elif self.alert_level == AlertLevel.WATCH or risk == "CAUTION":
                self.custom_message = (
                    f"ALERT WATCH ({self.disaster_type.value.upper()}): Prepare classes for orderly evacuation."
                )
            else:
                self.custom_message = (
                    f"Status Normal ({self.disaster_type.value.upper()}): All primary evacuation routes verified."
                )
        return self.get_payload()

    def get_payload(self, port: int = 8001) -> Dict[str, Any]:
        report = self._ensure_report()
        precautions = list(DISASTER_PRECAUTIONS.get(self.disaster_type, []))
        for cp in self.custom_precautions:
            if cp.strip() and cp not in precautions:
                precautions.insert(0, cp.strip())

        lan_ips = get_host_lan_ips()
        return {
            "updated_at_utc": self.updated_at_utc.isoformat(),
            "host_lan_ips": lan_ips,
            "mobile_urls": [f"http://{ip}:{port}/mobile" for ip in lan_ips],
            "websocket_urls": [f"ws://{ip}:{port}/ws/alerts" for ip in lan_ips],
            "disaster_type": self.disaster_type.value,
            "alert_level": self.alert_level.value,
            "alert_message": self.custom_message,
            "precautions": precautions,
            "blocked_exit_ids": self.blocked_exit_ids,
            "water_surface_elevation_msl_m": report.water_surface.water_surface_elevation_msl_m,
            "report": report.model_dump(mode="json"),
        }

    async def register_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        self._ws_clients.add(ws)
        await ws.send_json(self.get_payload())

    def unregister_ws(self, ws: WebSocket) -> None:
        self._ws_clients.discard(ws)

    async def broadcast(self) -> None:
        payload = self.get_payload()
        dead: List[WebSocket] = []
        for ws in list(self._ws_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._ws_clients.discard(ws)


disaster_state = DisasterStateManager()

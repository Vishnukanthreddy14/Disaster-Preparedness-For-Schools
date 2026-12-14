from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api.routes import router
from app.config import settings
from app.services.disaster_state import disaster_state

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Disaster Preparedness for Schools: SoI CORS + Android Raw GNSS Post-Processing, "
        "Host Disaster Simulator, and Cross-Origin Mobile Evacuation App Backend."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
@app.get("/host")
def host_simulator_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "host_simulator.html", media_type="text/html")


@app.get("/mobile")
def mobile_evacuation_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "mobile_app.html", media_type="text/html")


@app.get("/manifest.webmanifest")
def pwa_manifest() -> JSONResponse:
    return JSONResponse(
        content={
            "name": "School Evacuation App (CORS GNSS)",
            "short_name": "SchoolEvac",
            "start_url": "/mobile",
            "display": "standalone",
            "background_color": "#0f172a",
            "theme_color": "#0284c7",
            "description": "Real-time school safe routes and assembly points powered by SoI CORS GNSS.",
        },
        media_type="application/manifest+json",
    )


@app.get("/api/info")
def api_info() -> Dict[str, str]:
    return {
        "service": settings.app_name,
        "host_simulator": "/host",
        "mobile_app": "/mobile",
        "docs": "/docs",
        "websocket": "/ws/alerts",
        "live_state": "/api/v1/live/state",
    }


@app.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket) -> None:
    await disaster_state.register_ws(websocket)
    try:
        while True:
            # Keep socket alive; clients may send ping or location updates
            await websocket.receive_text()
    except WebSocketDisconnect:
        disaster_state.unregister_ws(websocket)
    except Exception:
        disaster_state.unregister_ws(websocket)

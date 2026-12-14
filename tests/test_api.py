from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from tests.test_gnss_logger_to_rinex_and_ppk import _generate_synthetic_gnss_logger_at_school

client = TestClient(app)


def test_api_health_cors_schools_and_campus_process() -> None:
    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["cors_loaded"] is True
    assert r_health.json()["active_cors_station"] == "LAKH"

    r_cors = client.get("/api/v1/cors")
    assert r_cors.status_code == 200
    assert r_cors.json()["station_name"] == "LAKHIMPUR"

    r_schools = client.get("/api/v1/schools/nearby?radius_km=8")
    assert r_schools.status_code == 200
    schools = r_schools.json()
    assert len(schools) >= 5

    r_proc = client.post(
        "/api/v1/campus/process",
        json={"school_id": schools[0]["school_id"], "water_surface_elevation_msl_m": 138.4},
    )
    assert r_proc.status_code == 200
    body = r_proc.json()
    assert body["campus_dimensions"]["width_m"] > 0
    assert body["campus_dimensions"]["min_height_above_water_m"] > 0
    assert body["nearest_safe_assembly"]["total_distance_m"] > 0

    r_geo = client.get("/api/v1/campus/geojson")
    assert r_geo.status_code == 200
    assert r_geo.json()["type"] == "FeatureCollection"

    r_qml = client.get("/api/v1/campus/qgis-style")
    assert r_qml.status_code == 200
    assert "<qgis" in r_qml.text


def test_api_rover_upload_and_process_upload(tmp_path: Path) -> None:
    log_path = tmp_path / "gnss_log_upload_test.txt"
    _generate_synthetic_gnss_logger_at_school(log_path)

    with log_path.open("rb") as f:
        r_up = client.post(
            "/api/v1/rover/upload",
            files={"file": ("gnss_log_upload_test.txt", f, "text/plain")},
        )
    assert r_up.status_code == 200
    up_body = r_up.json()
    assert up_body["processing_mode"] in ("PYTHON_DGNSS", "RTKLIB_PPK")
    assert up_body["epochs_count"] == 4
    assert up_body["rinex3_exported_path"] is not None

    with log_path.open("rb") as f:
        r_full = client.post(
            "/api/v1/campus/process-upload",
            files={"rover_file": ("gnss_log_upload_test.txt", f, "text/plain")},
            data={"water_surface_elevation_msl_m": "139.1", "walking_speed_mps": "1.25"},
        )
    assert r_full.status_code == 200
    full_body = r_full.json()
    assert full_body["processing_mode"] in ("PYTHON_DGNSS", "RTKLIB_PPK")
    assert any(
        feat["properties"].get("feature_type") == "gnss_ppk_track"
        for feat in full_body["geojson"]["features"]
    )


def test_api_sample_generator_requirements_and_flood_simulation(tmp_path: Path) -> None:
    r_req = client.get("/api/v1/rover/requirements")
    assert r_req.status_code == 200
    req_body = r_req.json()
    assert req_body["cors_station"]["station_id"] == "LAKH"
    assert len(req_body["evacuation_survey_points_required"]) >= 8

    r_gen = client.post("/api/v1/rover/generate-sample?school_id=lakh_lps_gola")
    assert r_gen.status_code == 200
    gen_body = r_gen.json()
    assert gen_body["waypoints_count"] >= 15
    gen_file = Path(gen_body["generated_file"])
    assert gen_file.exists()

    r_sim = client.get(
        f"/api/v1/campus/flood-simulation?school_id=lakh_lps_gola&rover_file={gen_body['filename']}"
    )
    assert r_sim.status_code == 200
    scenarios = r_sim.json()
    assert len(scenarios) == 4
    assert scenarios[0]["overall_flood_risk"] == "SAFE"
    assert scenarios[-1]["overall_flood_risk"] in ("CAUTION", "CRITICAL")


def test_host_mobile_ui_live_simulate_and_websocket() -> None:
    assert client.get("/").status_code == 200
    assert client.get("/mobile").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200
    r_apk = client.get("/api/v1/app/android-apk")
    assert r_apk.status_code == 200
    assert r_apk.headers["content-type"] == "application/vnd.android.package-archive"

    r_state = client.get("/api/v1/live/state")
    assert r_state.status_code == 200
    assert r_state.json()["report"]["school_id"] == "lakh_lps_gola"

    with client.websocket_connect("/ws/alerts") as ws:
        initial = ws.receive_json()
        assert initial["alert_level"] == "NORMAL"

        r_upd = client.post(
            "/api/v1/live/simulate",
            json={
                "school_id": "lakh_lps_gola",
                "disaster_type": "flood",
                "alert_level": "EVACUATE",
                "water_surface_elevation_msl_m": 143.4,
                "blocked_exit_ids": ["exit_main"],
                "custom_precautions": ["Proceed immediately to Assembly Point B"],
            },
        )
        assert r_upd.status_code == 200
        pushed = ws.receive_json()
        assert pushed["alert_level"] == "EVACUATE"
        assert pushed["report"]["campus_dimensions"]["overall_flood_risk"] == "CRITICAL"
        assert "Proceed immediately to Assembly Point B" in pushed["precautions"]

    # Reset state back to normal after test
    client.post(
        "/api/v1/live/simulate",
        json={
            "school_id": "lakh_lps_gola",
            "disaster_type": "flood",
            "alert_level": "NORMAL",
            "water_surface_elevation_msl_m": 138.4,
            "blocked_exit_ids": [],
        },
    )

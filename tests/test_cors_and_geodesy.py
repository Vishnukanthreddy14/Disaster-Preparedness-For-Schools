from __future__ import annotations

from pathlib import Path

from app.services.cors_ingestor import discover_cors_station, parse_rinex2_obs_epochs
from app.services.geodesy import ecef_to_wgs84, ellipsoidal_to_orthometric, wgs84_to_ecef


def test_lakhimpur_cors_discovery() -> None:
    cors = discover_cors_station()
    assert cors.station_id == "LAKH"
    assert cors.station_name == "LAKHIMPUR"
    assert cors.order_id == "225920"
    assert abs(cors.location.lat - 27.969552) < 1e-4
    assert abs(cors.location.lon - 80.808952) < 1e-4
    assert abs(cors.location.ellipsoidal_height_m - 75.167) < 0.05
    # Orthometric height in Lakhimpur Kheri (~138.4 m MSL)
    assert 135.0 <= cors.location.orthometric_height_m <= 145.0
    assert cors.available_epochs == 120
    assert "C1" in cors.observation_types
    assert "L5" in cors.observation_types


def test_rinex2_obs_epochs_parsing() -> None:
    cors = discover_cors_station()
    _, epochs = parse_rinex2_obs_epochs(Path(cors.obs_file))
    assert len(epochs) == 120
    first = epochs[0]
    assert "G08" in first["sats"]
    assert first["sats"]["G08"]["C1"] > 20_000_000.0


def test_ecef_wgs84_roundtrip() -> None:
    x, y, z = wgs84_to_ecef(27.9604, 80.7912, 80.6)
    lat, lon, h = ecef_to_wgs84(x, y, z)
    assert abs(lat - 27.9604) < 1e-7
    assert abs(lon - 80.7912) < 1e-7
    assert abs(h - 80.6) < 1e-4
    h_msl, n_m = ellipsoidal_to_orthometric(lat, lon, h)
    assert n_m < -60.0
    assert abs(h_msl - 143.8) < 0.5

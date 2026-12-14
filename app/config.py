from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "GNSS Campus Safety & Evacuation Backend"
    app_version: str = "1.0.0"

    data_dir: Path = BASE_DIR / "data"
    cors_dir: Path = BASE_DIR / "data" / "cors"
    rover_dir: Path = BASE_DIR / "data" / "rover"
    output_dir: Path = BASE_DIR / "data" / "outputs"
    reference_dir: Path = BASE_DIR / "data" / "reference"

    rtklib_rnx2rtkp_bin: str = ""
    enable_external_osm: bool = True
    enable_external_elevation: bool = True

    default_walking_speed_mps: float = 1.25
    safe_clearance_m: float = 2.0
    caution_clearance_m: float = 0.75

    def resolve_rnx2rtkp(self) -> Optional[str]:
        if self.rtklib_rnx2rtkp_bin and Path(self.rtklib_rnx2rtkp_bin).exists():
            return self.rtklib_rnx2rtkp_bin
        return shutil.which("rnx2rtkp")


settings = Settings()

for _d in (
    settings.cors_dir,
    settings.rover_dir,
    settings.output_dir,
    settings.reference_dir,
):
    _d.mkdir(parents=True, exist_ok=True)

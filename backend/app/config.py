"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime settings for AlphaBooth backend."""

    data_dir: Path
    frontend_dist_dir: Path
    admin_pin: str = "1234"
    camera_provider: str = "mock"
    printer_provider: str = "mock"
    disk_warning_gb: float = 20.0
    server_port: int = 8000
    mock_print_delay_seconds: float = 1.2
    dnp_queue_4x6: str = "DNP_RX1HS_4x6"
    dnp_queue_2x6_cut: str = "DNP_RX1HS_2x6_Cut"
    sony_crsdk_dll: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    share_poll_interval_seconds: float = 30.0

    @property
    def db_path(self) -> Path:
        return self.data_dir / "alphabooth.db"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def overlays_dir(self) -> Path:
        return self.data_dir / "overlays"

    @property
    def bgm_dir(self) -> Path:
        return self.data_dir / "bgm"

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip())


def load_settings(data_dir_override: Path | None = None) -> Settings:
    """Build Settings from environment with sensible offline defaults."""
    repo_root = Path(__file__).resolve().parents[2]
    default_data_dir = Path(os.getenv("ALPHABOOTH_DATA_DIR", str(repo_root / "data")))
    data_dir = data_dir_override if data_dir_override is not None else default_data_dir
    frontend_dist_dir = Path(
        os.getenv("ALPHABOOTH_FRONTEND_DIST", str(repo_root / "frontend" / "dist"))
    )

    return Settings(
        data_dir=data_dir,
        frontend_dist_dir=frontend_dist_dir,
        admin_pin=os.getenv("ALPHABOOTH_ADMIN_PIN", "1234"),
        camera_provider=os.getenv("ALPHABOOTH_CAMERA_PROVIDER", "mock"),
        printer_provider=os.getenv("ALPHABOOTH_PRINTER_PROVIDER", "mock"),
        disk_warning_gb=float(os.getenv("ALPHABOOTH_DISK_WARNING_GB", "20.0")),
        server_port=int(os.getenv("ALPHABOOTH_PORT", "8000")),
        mock_print_delay_seconds=float(os.getenv("ALPHABOOTH_MOCK_PRINT_DELAY", "1.2")),
        dnp_queue_4x6=os.getenv("ALPHABOOTH_DNP_QUEUE_4X6", "DNP_RX1HS_4x6"),
        dnp_queue_2x6_cut=os.getenv("ALPHABOOTH_DNP_QUEUE_2X6_CUT", "DNP_RX1HS_2x6_Cut"),
        sony_crsdk_dll=os.getenv("ALPHABOOTH_SONY_CRSDK_DLL", ""),
        smtp_host=os.getenv("ALPHABOOTH_SMTP_HOST", ""),
        smtp_port=int(os.getenv("ALPHABOOTH_SMTP_PORT", "587")),
        smtp_user=os.getenv("ALPHABOOTH_SMTP_USER", ""),
        smtp_password=os.getenv("ALPHABOOTH_SMTP_PASS", ""),
        smtp_from=os.getenv("ALPHABOOTH_SMTP_FROM", ""),
        smtp_use_tls=os.getenv("ALPHABOOTH_SMTP_USE_TLS", "true").lower() in ("1", "true", "yes"),
        share_poll_interval_seconds=float(os.getenv("ALPHABOOTH_SHARE_POLL_SECONDS", "30.0")),
    )

"""Windows deployment skeleton for Sony A7M4 / A7M5 via Sony Camera Remote SDK (CrSDK)."""

from __future__ import annotations

import platform
from pathlib import Path
from typing import AsyncIterator

from app.hardware.base import CameraProvider, CameraStatus


class SonyCrSdkCameraProvider(CameraProvider):
    """Skeleton adapter for Sony CrSDK over USB-C PC Remote on Windows.

    Expected native bridge DLL (not committed to git):
      hardware/sony_crsdk/bin/alphabooth_sony_bridge.dll
    """

    def __init__(self, dll_path: str = "") -> None:
        self._dll_path = Path(dll_path) if dll_path else None
        self._is_windows = platform.system() == "Windows"
        self._dll_exists = bool(self._dll_path and self._dll_path.exists())

    def get_status(self) -> CameraStatus:
        if not self._is_windows:
            return CameraStatus(
                provider="sony_crsdk",
                connected=False,
                model="Sony A7M4 / A7M5 (CrSDK)",
                liveview_active=False,
                message="Sony CrSDK provider requires Windows host with USB-C PC Remote",
            )
        if not self._dll_exists:
            return CameraStatus(
                provider="sony_crsdk",
                connected=False,
                model="Sony A7M4 / A7M5 (CrSDK)",
                liveview_active=False,
                message="Missing CrSDK bridge DLL. See hardware/README.md for setup.",
            )
        return CameraStatus(
            provider="sony_crsdk",
            connected=False,
            model="Sony A7M4 / A7M5 (CrSDK)",
            liveview_active=False,
            message="CrSDK bridge skeleton loaded; implement ctypes bindings before live event.",
        )

    def capture_to_file(self, target_path: Path, shot_number: int = 1) -> Path:
        raise NotImplementedError(
            "SonyCrSdkCameraProvider.capture_to_file requires compiled CrSDK native bridge on Windows. "
            "See hardware/README.md for Sony CrSDK integration steps."
        )

    async def liveview_frames(self) -> AsyncIterator[bytes]:
        raise NotImplementedError(
            "SonyCrSdkCameraProvider.liveview_frames requires compiled CrSDK native bridge on Windows."
        )
        yield b""  # pragma: no cover

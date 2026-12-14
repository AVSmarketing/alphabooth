"""Abstract base classes for camera and printer hardware providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, AsyncIterator


@dataclass
class CameraStatus:
    provider: str
    connected: bool
    model: str
    liveview_active: bool
    message: str = "Ready"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PrinterStatus:
    provider: str
    connected: bool
    model: str
    state: str
    media_remaining: int | None
    supported_profiles: list[str]
    message: str = "Ready"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CameraProvider(ABC):
    """Abstract camera provider (Mock / Sony CrSDK)."""

    @abstractmethod
    def get_status(self) -> CameraStatus:
        """Return current camera connection and health status."""

    @abstractmethod
    def capture_to_file(self, target_path: Path, shot_number: int = 1) -> Path:
        """Trigger shutter and atomically write captured JPEG to target_path."""

    @abstractmethod
    async def liveview_frames(self) -> AsyncIterator[bytes]:
        """Yield JPEG frames for MJPEG liveview streaming."""


class PrinterProvider(ABC):
    """Abstract dye-sub printer provider (Mock / DNP Windows)."""

    @abstractmethod
    def get_status(self) -> PrinterStatus:
        """Return current printer status and remaining media count."""

    @abstractmethod
    def print_image(
        self,
        image_path: Path,
        printer_profile: str,
        copies: int = 1,
    ) -> None:
        """Send a 300 DPI composite image to the printer."""

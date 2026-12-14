"""Mock camera provider with live MJPEG stream and atomic JPEG sample capture."""

from __future__ import annotations

import asyncio
import io
import math
import time
from datetime import datetime
from pathlib import Path
from typing import AsyncIterator

from PIL import Image, ImageDraw

from app.hardware.base import CameraProvider, CameraStatus
from app.utils import atomic_write_bytes

_SHOT_PALETTES: list[tuple[tuple[int, int, int], tuple[int, int, int], str]] = [
    ((32, 42, 68), (212, 175, 55), "WARM STUDIO"),
    ((58, 28, 62), (244, 114, 182), "ROSE GLOW"),
    ((20, 56, 60), (45, 212, 191), "EMERALD FLASH"),
    ((64, 38, 24), (251, 191, 36), "GOLDEN HOUR"),
]


class MockCameraProvider(CameraProvider):
    """Offline-capable mock camera for development, CI, and UI demos."""

    def __init__(self, fps: int = 10) -> None:
        self._fps = max(1, min(fps, 15))
        self._shot_counter = 0

    def get_status(self) -> CameraStatus:
        return CameraStatus(
            provider="mock",
            connected=True,
            model="Mock Sony A7M4 (Simulated USB-C)",
            liveview_active=True,
            message="Mock camera ready (MJPEG 640x426 @ 10fps)",
        )

    def _render_frame_bytes(
        self,
        width: int,
        height: int,
        title: str,
        subtitle: str,
        palette_idx: int,
        phase: float,
    ) -> bytes:
        bg_color, accent_color, mood = _SHOT_PALETTES[palette_idx % len(_SHOT_PALETTES)]
        img = Image.new("RGB", (width, height), bg_color)
        draw = ImageDraw.Draw(img)

        # Soft decorative bokeh circles
        cx = int(width * (0.5 + 0.12 * math.sin(phase)))
        cy = int(height * (0.48 + 0.08 * math.cos(phase * 0.8)))
        r_outer = min(width, height) // 4
        r_inner = r_outer // 2

        draw.ellipse(
            (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
            outline=accent_color,
            width=max(3, width // 220),
        )
        draw.ellipse(
            (cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner),
            fill=(
                min(255, bg_color[0] + 24),
                min(255, bg_color[1] + 24),
                min(255, bg_color[2] + 24),
            ),
            outline=accent_color,
            width=max(2, width // 320),
        )

        # Rule-of-thirds viewfinder guides
        guide_color = (
            min(255, bg_color[0] + 45),
            min(255, bg_color[1] + 45),
            min(255, bg_color[2] + 45),
        )
        draw.line([(width // 3, 0), (width // 3, height)], fill=guide_color, width=1)
        draw.line([(2 * width // 3, 0), (2 * width // 3, height)], fill=guide_color, width=1)
        draw.line([(0, height // 3), (width, height // 3)], fill=guide_color, width=1)
        draw.line([(0, 2 * height // 3), (width, 2 * height // 3)], fill=guide_color, width=1)

        # Border frame
        pad = max(16, width // 40)
        draw.rectangle(
            (pad, pad, width - pad, height - pad),
            outline=accent_color,
            width=max(2, width // 300),
        )

        # Text labels (builtin Pillow default bitmap font - zero external font files)
        draw.text((pad + 16, pad + 14), f"ALPHABOOTH  |  {mood}", fill=accent_color)
        draw.text((pad + 16, height - pad - 44), title, fill=(245, 245, 245))
        draw.text((pad + 16, height - pad - 24), subtitle, fill=(200, 210, 225))

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=84, optimize=True)
        return buf.getvalue()

    def capture_to_file(self, target_path: Path, shot_number: int = 1) -> Path:
        self._shot_counter += 1
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        frame_bytes = self._render_frame_bytes(
            width=1800,
            height=1200,
            title=f"MOCK CAPTURE #{shot_number}  (SEQ {self._shot_counter})",
            subtitle=f"Sony A7M4 Mock  •  1800x1200  •  {timestamp}",
            palette_idx=shot_number - 1 + self._shot_counter,
            phase=float(self._shot_counter) * 0.9,
        )
        atomic_write_bytes(target_path, frame_bytes)
        return target_path

    async def liveview_frames(self) -> AsyncIterator[bytes]:
        interval = 1.0 / float(self._fps)
        frame_idx = 0
        while True:
            phase = time.monotonic() * 1.4
            now_str = datetime.now().strftime("%H:%M:%S")
            frame = self._render_frame_bytes(
                width=640,
                height=426,
                title="LIVEVIEW  •  SMILE FOR THE CAMERA",
                subtitle=f"MOCK A7M4  •  {now_str}  •  FRAME {frame_idx}",
                palette_idx=0,
                phase=phase,
            )
            frame_idx += 1
            yield frame
            await asyncio.sleep(interval)

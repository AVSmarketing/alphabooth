"""Mock DNP dye-sub printer provider for offline development and pytest."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from app.hardware.base import PrinterProvider, PrinterStatus


class MockPrinterProvider(PrinterProvider):
    """Simulated DNP DS-RX1HS printer with remaining media counter."""

    def __init__(
        self,
        print_delay_seconds: float = 1.2,
        initial_media_remaining: int = 700,
    ) -> None:
        self._delay = max(0.0, print_delay_seconds)
        self._media_remaining = initial_media_remaining
        self._state = "idle"
        self._lock = threading.Lock()
        self.fail_next_print: bool = False
        self.printed_history: list[dict[str, object]] = []

    def get_status(self) -> PrinterStatus:
        with self._lock:
            return PrinterStatus(
                provider="mock",
                connected=True,
                model="Mock DNP DS-RX1HS (Simulated Dual-Queue)",
                state=self._state,
                media_remaining=self._media_remaining,
                supported_profiles=["4x6", "2x6_cut"],
                message=f"Mock DNP ready ({self._media_remaining} sheets remaining)",
            )

    def print_image(
        self,
        image_path: Path,
        printer_profile: str,
        copies: int = 1,
    ) -> None:
        if not image_path.exists():
            raise FileNotFoundError(f"Composite image not found: {image_path}")

        with self._lock:
            if self.fail_next_print:
                self.fail_next_print = False
                raise RuntimeError("Simulated DNP paper jam / ribbon error")
            if self._media_remaining < copies:
                raise RuntimeError("Mock DNP out of media")
            self._state = "printing"

        try:
            if self._delay > 0:
                time.sleep(self._delay)
            with self._lock:
                self._media_remaining = max(0, self._media_remaining - copies)
                self.printed_history.append(
                    {
                        "image_path": str(image_path),
                        "printer_profile": printer_profile,
                        "copies": copies,
                    }
                )
        finally:
            with self._lock:
                self._state = "idle"

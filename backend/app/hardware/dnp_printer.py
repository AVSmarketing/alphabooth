"""Windows deployment skeleton for DNP DS-RX1HS dual-queue & CyStat64 telemetry."""

from __future__ import annotations

import platform
from pathlib import Path

from app.hardware.base import PrinterProvider, PrinterStatus


class DnpWindowsPrinterProvider(PrinterProvider):
    """Skeleton adapter for DNP DS-RX1HS on Windows.

    Routes 4x6 and 2x6_cut print profiles to two dedicated Windows printer queues:
      - DNP_RX1HS_4x6      (Standard 4x6" single sheet)
      - DNP_RX1HS_2x6_Cut  (4x6" with 2-inch Cut enabled in driver preferences)

    Remaining media count is queried via DNP CyStat64.dll (not committed to git).
    """

    def __init__(
        self,
        queue_4x6: str = "DNP_RX1HS_4x6",
        queue_2x6_cut: str = "DNP_RX1HS_2x6_Cut",
    ) -> None:
        self._queues = {
            "4x6": queue_4x6,
            "2x6_cut": queue_2x6_cut,
        }
        self._is_windows = platform.system() == "Windows"

    def get_status(self) -> PrinterStatus:
        if not self._is_windows:
            return PrinterStatus(
                provider="dnp_windows",
                connected=False,
                model="DNP DS-RX1HS (Windows Dual-Queue)",
                state="offline",
                media_remaining=None,
                supported_profiles=list(self._queues.keys()),
                message="DNP Windows printer provider requires Windows host + pywin32 + CyStat64.dll",
            )
        return PrinterStatus(
            provider="dnp_windows",
            connected=False,
            model="DNP DS-RX1HS (Windows Dual-Queue)",
            state="unconfigured",
            media_remaining=None,
            supported_profiles=list(self._queues.keys()),
            message=f"Configured queues: {self._queues}. See hardware/README.md to enable win32print.",
        )

    def print_image(
        self,
        image_path: Path,
        printer_profile: str,
        copies: int = 1,
    ) -> None:
        queue_name = self._queues.get(printer_profile, self._queues["4x6"])
        raise NotImplementedError(
            f"DnpWindowsPrinterProvider.print_image({queue_name}, copies={copies}) requires "
            "Windows GDI / pywin32 printing setup. See hardware/README.md."
        )

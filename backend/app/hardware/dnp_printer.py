"""Windows production adapter for DNP DS-RX1HS dual-queue printing & CyStat64 telemetry."""

from __future__ import annotations

import ctypes
import platform
from pathlib import Path
from typing import Any

from PIL import Image

from app.hardware.base import PrinterProvider, PrinterStatus

# Subset of standard DNP CyStat64 status codes (documented in DNP Status SDK)
CYSTAT_STATUS_MAP: dict[int, tuple[str, str]] = {
    0x00010000: ("idle", "DNP DS-RX1HS 就绪"),
    0x00010001: ("printing", "DNP DS-RX1HS 正在打印"),
    0x00010002: ("idle", "DNP DS-RX1HS 冷却/待机"),
    0x00020001: ("error", "DNP 缺纸 (Paper Empty)"),
    0x00020002: ("error", "DNP 缺色带 (Ribbon Empty)"),
    0x00020003: ("error", "DNP 舱门打开 (Cover Open)"),
    0x00020004: ("error", "DNP 卡纸 (Paper Jam)"),
    0x00020005: ("error", "DNP 色带异常 (Ribbon Error)"),
    0x00040000: ("offline", "DNP 打印机离线或未连接 USB"),
}


def decode_cystat_status(code: int) -> tuple[str, str]:
    """Map DNP CyStat64 integer status code to (state, human_message)."""
    if code in CYSTAT_STATUS_MAP:
        return CYSTAT_STATUS_MAP[code]
    if code == 0:
        return ("idle", "DNP DS-RX1HS 就绪")
    if (code & 0x00020000) != 0:
        return ("error", f"DNP 硬件告警 (0x{code:08X})")
    if (code & 0x00010000) != 0:
        return ("idle", f"DNP 运行正常 (0x{code:08X})")
    return ("offline", f"DNP 状态未知 (0x{code:08X})")


class DnpWindowsPrinterProvider(PrinterProvider):
    """Production Windows adapter for DNP DS-RX1HS.

    Routes 4x6 and 2x6_cut print profiles to two dedicated Windows printer queues:
      - DNP_RX1HS_4x6      (Standard 4x6" single sheet)
      - DNP_RX1HS_2x6_Cut  (4x6" with 2-inch Cut enabled in driver preferences)

    Remaining media count & hardware status are queried via DNP CyStat64.dll when present.
    """

    def __init__(
        self,
        queue_4x6: str = "DNP_RX1HS_4x6",
        queue_2x6_cut: str = "DNP_RX1HS_2x6_Cut",
        cystat_dll_path: str = "",
    ) -> None:
        self._queues: dict[str, str] = {
            "4x6": queue_4x6,
            "2x6_cut": queue_2x6_cut,
        }
        self._is_windows = platform.system() == "Windows"
        self._cystat_path = self._resolve_cystat_path(cystat_dll_path)
        self._cystat_lib: Any = None
        self._load_cystat()

    @staticmethod
    def _resolve_cystat_path(explicit_path: str) -> Path:
        if explicit_path:
            return Path(explicit_path)
        repo_root = Path(__file__).resolve().parents[3]
        return repo_root / "hardware" / "dnp_sdk" / "bin" / "CyStat64.dll"

    def _load_cystat(self) -> None:
        if not self._is_windows or not self._cystat_path.exists():
            return
        try:
            self._cystat_lib = ctypes.WinDLL(str(self._cystat_path))  # type: ignore[attr-defined]
        except OSError:
            self._cystat_lib = None

    def resolve_queue_name(self, printer_profile: str) -> str:
        """Resolve logical AlphaBooth paper profile to Windows printer queue name."""
        return self._queues.get(printer_profile, self._queues["4x6"])

    def _query_cystat_telemetry(self) -> tuple[str, int | None, str] | None:
        """Query DNP CyStat64.dll for port 0 status and remaining media sheets."""
        if self._cystat_lib is None:
            return None
        try:
            get_status_fn = getattr(self._cystat_lib, "GetStatus", None)
            get_counter_fn = getattr(self._cystat_lib, "GetMediaCounter", None)
            state = "idle"
            msg = "DNP DS-RX1HS 就绪"
            media_remaining: int | None = None

            if get_status_fn is not None:
                raw_status = int(get_status_fn(ctypes.c_long(0)))
                state, msg = decode_cystat_status(raw_status)
            if get_counter_fn is not None:
                remaining = int(get_counter_fn(ctypes.c_long(0)))
                if remaining >= 0:
                    media_remaining = remaining
            return (state, media_remaining, msg)
        except Exception as exc:
            return ("error", None, f"CyStat64 查询异常: {exc}")

    def _check_win32_queues(self) -> tuple[bool, list[str]]:
        if not self._is_windows:
            return (False, [])
        try:
            import win32print  # type: ignore[import-not-found]

            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            installed = {p[2] for p in win32print.EnumPrinters(flags)}
            missing = [q for q in self._queues.values() if q not in installed]
            return (len(missing) == 0, missing)
        except Exception:
            return (False, list(self._queues.values()))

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

        queues_ok, missing = self._check_win32_queues()
        telemetry = self._query_cystat_telemetry()

        if telemetry is not None:
            state, media_remaining, msg = telemetry
            if not queues_ok:
                msg = f"{msg}（缺少打印队列: {', '.join(missing)}）"
            return PrinterStatus(
                provider="dnp_windows",
                connected=queues_ok and state != "offline",
                model="DNP DS-RX1HS (Windows Dual-Queue)",
                state=state,
                media_remaining=media_remaining,
                supported_profiles=list(self._queues.keys()),
                message=msg,
            )

        return PrinterStatus(
            provider="dnp_windows",
            connected=queues_ok,
            model="DNP DS-RX1HS (Windows Dual-Queue)",
            state="idle" if queues_ok else "unconfigured",
            media_remaining=None,
            supported_profiles=list(self._queues.keys()),
            message=(
                "Windows 双队列已就绪（未检测到 CyStat64.dll，余纸监控未启用）"
                if queues_ok
                else f"未找到以下 Windows 打印队列: {', '.join(missing)}"
            ),
        )

    def print_image(
        self,
        image_path: Path,
        printer_profile: str,
        copies: int = 1,
    ) -> None:
        if not image_path.exists():
            raise FileNotFoundError(f"Composite image not found: {image_path}")
        if not self._is_windows:
            raise RuntimeError(
                "DnpWindowsPrinterProvider requires Windows host with pywin32 installed."
            )

        queue_name = self.resolve_queue_name(printer_profile)
        try:
            import win32print  # type: ignore[import-not-found]
            import win32ui  # type: ignore[import-not-found]
            from PIL import ImageWin
        except ImportError as exc:
            raise RuntimeError(
                "Missing pywin32 dependency on Windows host. Run: pip install pywin32"
            ) from exc

        # Physical printable area constants (Win32 GDI)
        HORZRES = 8
        VERTRES = 10

        with Image.open(image_path) as src_img:
            rgb_img = src_img.convert("RGB")
            try:
                for copy_idx in range(max(1, copies)):
                    hdc = win32ui.CreateDC()
                    hdc.CreatePrinterDC(queue_name)
                    try:
                        printable_w = hdc.GetDeviceCaps(HORZRES)
                        printable_h = hdc.GetDeviceCaps(VERTRES)

                        # Auto-rotate image if paper orientation differs from image orientation
                        img_to_print = rgb_img
                        img_is_landscape = rgb_img.width > rgb_img.height
                        paper_is_landscape = printable_w > printable_h
                        rotated: Image.Image | None = None
                        if img_is_landscape != paper_is_landscape:
                            rotated = rgb_img.rotate(90, expand=True)
                            img_to_print = rotated

                        try:
                            hdc.StartDoc(f"AlphaBooth_{image_path.stem}_{copy_idx + 1}")
                            hdc.StartPage()
                            dib = ImageWin.Dib(img_to_print)
                            dib.draw(hdc.GetHandleOutput(), (0, 0, printable_w, printable_h))
                            hdc.EndPage()
                            hdc.EndDoc()
                        finally:
                            if rotated is not None:
                                rotated.close()
                    finally:
                        hdc.DeleteDC()
            finally:
                rgb_img.close()

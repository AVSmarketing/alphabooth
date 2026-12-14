"""Unit tests for Windows DNP DS-RX1HS and Sony CrSDK hardware adapters."""

from __future__ import annotations

import asyncio
import ctypes
from pathlib import Path

from app.hardware.dnp_printer import DnpWindowsPrinterProvider, decode_cystat_status
from app.hardware.sony_camera import SonyCrSdkCameraProvider


class _FakeSonyBridge:
    """In-memory C-ABI stub simulating alphabooth_sony_bridge.dll."""

    def __init__(self) -> None:
        self.released = False

    def ab_init(self) -> int:
        return 0

    def ab_connect_usb(self) -> int:
        return 0

    def ab_get_status(self, buf: ctypes.Array[ctypes.c_char], buf_len: int) -> int:
        model = b"ILCE-7M4 (Sony A7M4)"
        ctypes.memmove(buf, model, min(len(model), buf_len - 1))
        return 1

    def ab_get_liveview_jpeg(
        self,
        buf: ctypes.Array[ctypes.c_char],
        max_len: int,
        out_written: object,
    ) -> int:
        payload = b"\xff\xd8\xff\xe0MOCK_SONY_LV_FRAME\xff\xd9"
        ctypes.memmove(buf, payload, min(len(payload), max_len))
        # ctypes.byref(c_int) exposes _obj
        out_written._obj.value = len(payload)  # type: ignore[attr-defined]
        return 0

    def ab_capture_to_file(self, utf8_path: bytes) -> int:
        Path(utf8_path.decode("utf-8")).write_bytes(b"\xff\xd8\xff\xe0SONY_CAPTURE\xff\xd9")
        return 0

    def ab_release(self) -> None:
        self.released = True


def test_dnp_cystat_status_decoding_and_queue_routing() -> None:
    assert decode_cystat_status(0x00010000)[0] == "idle"
    assert decode_cystat_status(0x00010001)[0] == "printing"
    assert decode_cystat_status(0x00020001)[0] == "error"
    assert "Paper Empty" in decode_cystat_status(0x00020001)[1]
    assert decode_cystat_status(0x00020004)[0] == "error"
    assert decode_cystat_status(0x00040000)[0] == "offline"

    dnp = DnpWindowsPrinterProvider(
        queue_4x6="RX1HS_4x6",
        queue_2x6_cut="RX1HS_2x6",
    )
    assert dnp.resolve_queue_name("4x6") == "RX1HS_4x6"
    assert dnp.resolve_queue_name("2x6_cut") == "RX1HS_2x6"
    assert dnp.resolve_queue_name("unknown") == "RX1HS_4x6"

    status = dnp.get_status()
    assert status.provider == "dnp_windows"
    assert status.supported_profiles == ["4x6", "2x6_cut"]


def test_sony_crsdk_adapter_with_fake_bridge(tmp_path: Path) -> None:
    fake = _FakeSonyBridge()
    cam = SonyCrSdkCameraProvider(bridge_lib=fake, fps=15)

    status = cam.get_status()
    assert status.connected is True
    assert status.model == "ILCE-7M4 (Sony A7M4)"
    assert status.liveview_active is True

    # Atomic capture
    out_file = tmp_path / "shot_01.jpg"
    saved = cam.capture_to_file(out_file)
    assert saved == out_file
    assert out_file.exists()
    assert out_file.read_bytes().startswith(b"\xff\xd8\xff")
    assert not out_file.with_suffix(".jpg.tmp").exists()

    # LiveView frame generator
    async def _grab_one() -> bytes:
        async for frame in cam.liveview_frames():
            return frame
        raise AssertionError("No frame received")

    frame_bytes = asyncio.run(_grab_one())
    assert frame_bytes.startswith(b"\xff\xd8\xff")
    assert b"MOCK_SONY_LV_FRAME" in frame_bytes

    cam.close()
    assert fake.released is True


def test_sony_crsdk_graceful_fallback_without_dll() -> None:
    cam = SonyCrSdkCameraProvider(dll_path="/nonexistent/alphabooth_sony_bridge.dll")
    status = cam.get_status()
    assert status.provider == "sony_crsdk"
    assert status.connected is False

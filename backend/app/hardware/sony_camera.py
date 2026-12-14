"""Windows production adapter for Sony A7M4 / A7M5 via Sony Camera Remote SDK (CrSDK)."""

from __future__ import annotations

import asyncio
import ctypes
import platform
from pathlib import Path
from typing import Any, AsyncIterator

from app.hardware.base import CameraProvider, CameraStatus

_LIVEVIEW_BUFFER_BYTES = 1024 * 1024 * 2  # 2 MB reusable buffer for MJPEG frames


class SonyCrSdkCameraProvider(CameraProvider):
    """Adapter for Sony CrSDK over USB-C PC Remote via alphabooth_sony_bridge.dll.

    C-ABI bridge source lives in:
      hardware/sony_crsdk_bridge/
    Compiled Windows DLL (not committed to git) should be placed at:
      hardware/sony_crsdk/bin/alphabooth_sony_bridge.dll
    """

    def __init__(
        self,
        dll_path: str = "",
        fps: int = 12,
        bridge_lib: Any = None,
    ) -> None:
        self._dll_path = self._resolve_dll_path(dll_path)
        self._fps = max(1, min(fps, 15))
        self._is_windows = platform.system() == "Windows"
        self._lib: Any = bridge_lib
        self._connected = False
        self._model = "Sony A7M4 / A7M5 (CrSDK)"
        self._init_error: str | None = None

        if self._lib is None:
            self._load_native_bridge()
        else:
            self._configure_signatures_and_connect()

    @staticmethod
    def _resolve_dll_path(explicit_path: str) -> Path:
        if explicit_path:
            return Path(explicit_path)
        repo_root = Path(__file__).resolve().parents[3]
        return repo_root / "hardware" / "sony_crsdk" / "bin" / "alphabooth_sony_bridge.dll"

    def _load_native_bridge(self) -> None:
        if not self._is_windows:
            self._init_error = "Sony CrSDK provider requires Windows host with USB-C PC Remote"
            return
        if not self._dll_path.exists():
            self._init_error = (
                f"Missing CrSDK bridge DLL at {self._dll_path}. See hardware/README.md."
            )
            return
        try:
            self._lib = ctypes.CDLL(str(self._dll_path))
            self._configure_signatures_and_connect()
        except OSError as exc:
            self._lib = None
            self._init_error = f"Failed to load Sony CrSDK bridge DLL: {exc}"

    def _configure_signatures_and_connect(self) -> None:
        if self._lib is None:
            return
        try:
            if hasattr(self._lib, "ab_init") and hasattr(self._lib.ab_init, "restype"):
                self._lib.ab_init.restype = ctypes.c_int
                self._lib.ab_connect_usb.restype = ctypes.c_int
                self._lib.ab_get_status.argtypes = [ctypes.c_char_p, ctypes.c_int]
                self._lib.ab_get_status.restype = ctypes.c_int
                self._lib.ab_get_liveview_jpeg.argtypes = [
                    ctypes.c_char_p,
                    ctypes.c_int,
                    ctypes.POINTER(ctypes.c_int),
                ]
                self._lib.ab_get_liveview_jpeg.restype = ctypes.c_int
                self._lib.ab_capture_to_file.argtypes = [ctypes.c_char_p]
                self._lib.ab_capture_to_file.restype = ctypes.c_int

            if int(self._lib.ab_init()) != 0:
                self._init_error = "Sony CrSDK ab_init() failed"
                return
            if int(self._lib.ab_connect_usb()) != 0:
                self._init_error = "No Sony A7M4/A7M5 camera detected over USB-C PC Remote"
                return
            self._connected = True
            self._init_error = None
            self._refresh_model_status()
        except Exception as exc:
            self._connected = False
            self._init_error = f"Sony CrSDK bridge initialization error: {exc}"

    def _refresh_model_status(self) -> None:
        if self._lib is None:
            self._connected = False
            return
        buf = ctypes.create_string_buffer(128)
        rc = int(self._lib.ab_get_status(buf, len(buf)))
        self._connected = rc == 1
        decoded = buf.value.decode("utf-8", errors="ignore").strip()
        if decoded:
            self._model = decoded

    def get_status(self) -> CameraStatus:
        if self._lib is not None:
            try:
                self._refresh_model_status()
            except Exception as exc:
                self._connected = False
                self._init_error = str(exc)

        return CameraStatus(
            provider="sony_crsdk",
            connected=self._connected,
            model=self._model,
            liveview_active=self._connected,
            message="Sony CrSDK USB-C 就绪" if self._connected else (self._init_error or "未连接相机"),
        )

    def capture_to_file(self, target_path: Path, shot_number: int = 1) -> Path:
        _ = shot_number
        if self._lib is None or not self._connected:
            raise RuntimeError(self._init_error or "Sony CrSDK camera is not connected")

        target_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
        rc = int(self._lib.ab_capture_to_file(str(tmp_path).encode("utf-8")))
        if rc != 0:
            raise RuntimeError(f"Sony CrSDK shutter capture failed (code={rc})")
        if not tmp_path.exists():
            raise FileNotFoundError(f"Sony CrSDK capture did not produce file: {tmp_path}")
        tmp_path.replace(target_path)
        return target_path

    async def liveview_frames(self) -> AsyncIterator[bytes]:
        if self._lib is None or not self._connected:
            raise RuntimeError(self._init_error or "Sony CrSDK camera is not connected")

        interval = 1.0 / float(self._fps)
        frame_buf = ctypes.create_string_buffer(_LIVEVIEW_BUFFER_BYTES)
        written = ctypes.c_int(0)

        while True:
            rc = await asyncio.to_thread(
                self._lib.ab_get_liveview_jpeg,
                frame_buf,
                _LIVEVIEW_BUFFER_BYTES,
                ctypes.byref(written),
            )
            if int(rc) == 0 and written.value > 0:
                yield frame_buf.raw[: written.value]
            await asyncio.sleep(interval)

    def close(self) -> None:
        if self._lib is not None and hasattr(self._lib, "ab_release"):
            try:
                self._lib.ab_release()
            except Exception:
                pass
        self._connected = False

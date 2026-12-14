"""FastAPI application entrypoint for AlphaBooth offline-first photobooth."""

from __future__ import annotations

import asyncio
import base64
import csv
import html
import io
import json
import os
import re
import tempfile
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from starlette.background import BackgroundTask

from app.config import Settings, load_settings
from app.database import Database
from app.hardware import (
    CameraProvider,
    DnpWindowsPrinterProvider,
    MockCameraProvider,
    MockPrinterProvider,
    PrinterProvider,
    SonyCrSdkCameraProvider,
)
from app.models import (
    EventCreateRequest,
    EventUpdateRequest,
    PathCheckRequest,
    PinVerifyRequest,
    PrintJobCreateRequest,
    SessionStartRequest,
    ShareCreateRequest,
    SignatureApplyRequest,
    TemplateCreateRequest,
)
from app.services.compositor import (
    PHOTO_FILTER_PRESETS,
    TITLE_FONT_PRESETS,
    TITLE_STYLE_PRESETS,
    apply_signature_to_composite,
    compose_boomerang_gif,
    compose_session_images,
    render_frame_preview_bytes,
)
from app.services.frame_styles import FRAME_COLLECTIONS, LUXURY_FRAME_STYLES, get_frame_style
from app.services.print_worker import PrintQueueWorker
from app.services.share_worker import EmailSenderFn, ShareQueueWorker
from app.services.ws_hub import WebSocketHub
from app.utils import atomic_write_bytes, get_disk_free_gb, get_lan_ipv4_addresses, utc_now_iso


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        slug = "event"
    return f"{slug}-{uuid.uuid4().hex[:6]}"


def _serialize_template(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["slots"] = json.loads(data.pop("slots_json"))
    data["is_builtin"] = bool(data["is_builtin"])
    return data


def _serialize_event(row: Any, default_sessions_dir: Path | None = None) -> dict[str, Any]:
    data = dict(row)
    data["is_active"] = bool(data["is_active"])
    overlay_path = data.pop("overlay_path", None)
    data["overlay_url"] = (
        f"/api/events/{data['id']}/overlay" if overlay_path and Path(str(overlay_path)).exists() else None
    )
    bgm_path = data.pop("bgm_path", None)
    if bgm_path and Path(str(bgm_path)).exists():
        data["bgm_url"] = f"/api/events/{data['id']}/bgm"
        data["bgm_filename"] = Path(str(bgm_path)).name
    else:
        data["bgm_url"] = None
        data["bgm_filename"] = None
    data["slideshow_interval_seconds"] = int(data.get("slideshow_interval_seconds") or 6)
    data["title_style"] = str(data.get("title_style") or "wedding_romantic")
    data["title_font"] = str(data.get("title_font") or "serif_luxury")
    data["title_scale"] = int(data.get("title_scale") or 115)
    if not data.get("album_dir") and default_sessions_dir is not None:
        data["effective_album_dir"] = str(default_sessions_dir)
    else:
        data["effective_album_dir"] = str(data.get("album_dir") or "")
    if "session_count" in data and data["session_count"] is not None:
        data["session_count"] = int(data["session_count"])
    return data


def _serialize_session(row: Any) -> dict[str, Any]:
    data = dict(row)
    raw_files = json.loads(data.pop("raw_files_json") or "[]")
    session_id = data["id"]
    data["raw_count"] = len(raw_files)
    data["image_url"] = f"/api/sessions/{session_id}/image" if data.get("composite_path") else None
    data["thumb_url"] = f"/api/sessions/{session_id}/thumb" if data.get("thumb_path") else None
    data["gif_url"] = f"/api/sessions/{session_id}/gif" if data.get("gif_path") else None
    data["download_url"] = f"/download/{session_id}"
    data.pop("composite_path", None)
    data.pop("thumb_path", None)
    data.pop("gif_path", None)
    return data


def _build_camera_provider(settings: Settings) -> CameraProvider:
    if settings.camera_provider == "sony_crsdk":
        return SonyCrSdkCameraProvider(dll_path=settings.sony_crsdk_dll)
    return MockCameraProvider(fps=10)


def _build_printer_provider(settings: Settings) -> PrinterProvider:
    if settings.printer_provider == "dnp_windows":
        return DnpWindowsPrinterProvider(
            queue_4x6=settings.dnp_queue_4x6,
            queue_2x6_cut=settings.dnp_queue_2x6_cut,
        )
    return MockPrinterProvider(print_delay_seconds=settings.mock_print_delay_seconds)


def create_app(
    settings: Settings | None = None,
    camera: CameraProvider | None = None,
    printer: PrinterProvider | None = None,
    email_sender: EmailSenderFn | None = None,
) -> FastAPI:
    """Create and configure a FastAPI AlphaBooth application instance."""
    cfg = settings or load_settings()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.sessions_dir.mkdir(parents=True, exist_ok=True)
    cfg.overlays_dir.mkdir(parents=True, exist_ok=True)
    cfg.bgm_dir.mkdir(parents=True, exist_ok=True)

    db = Database(cfg.db_path)
    cam = camera or _build_camera_provider(cfg)
    prt = printer or _build_printer_provider(cfg)
    ws_hub = WebSocketHub()
    print_worker = PrintQueueWorker(db=db, printer=prt, ws_hub=ws_hub)
    share_worker = ShareQueueWorker(
        db=db,
        settings=cfg,
        ws_hub=ws_hub,
        email_sender=email_sender,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await print_worker.start()
        await share_worker.start()
        try:
            yield
        finally:
            await share_worker.stop()
            await print_worker.stop()

    app = FastAPI(
        title="AlphaBooth Offline Photobooth API",
        version="0.2.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose internals on app.state for tests and diagnostics
    app.state.settings = cfg
    app.state.db = db
    app.state.camera = cam
    app.state.printer = prt
    app.state.ws_hub = ws_hub
    app.state.print_worker = print_worker
    app.state.share_worker = share_worker

    def _get_active_event_and_template() -> tuple[dict[str, Any], dict[str, Any]]:
        with db.connect() as conn:
            event_row = conn.execute(
                "SELECT * FROM events WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            if event_row is None:
                event_row = conn.execute(
                    "SELECT * FROM events ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
            if event_row is None:
                raise HTTPException(status_code=500, detail="No event configured")
            tpl_row = conn.execute(
                "SELECT * FROM templates WHERE id = ?",
                (event_row["active_template_id"],),
            ).fetchone()
            if tpl_row is None:
                raise HTTPException(status_code=500, detail="Active template not found")
            return _serialize_event(event_row, cfg.sessions_dir), _serialize_template(tpl_row)

    # ------------------------------------------------------------------
    # System health & admin PIN
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def get_health() -> dict[str, Any]:
        disk_free_gb = get_disk_free_gb(cfg.data_dir)
        low_disk_warning = disk_free_gb < cfg.disk_warning_gb
        lan_ips = get_lan_ipv4_addresses()
        lan_urls = [f"http://{ip}:{cfg.server_port}" for ip in lan_ips]
        active_event, active_template = _get_active_event_and_template()

        with db.connect() as conn:
            session_count = int(
                conn.execute("SELECT COUNT(*) FROM sessions WHERE status = 'ready'").fetchone()[0]
            )
            queued_prints = int(
                conn.execute(
                    "SELECT COUNT(*) FROM print_jobs WHERE status IN ('queued', 'printing')"
                ).fetchone()[0]
            )
            pending_shares = int(
                conn.execute(
                    "SELECT COUNT(*) FROM share_queue WHERE status = 'pending'"
                ).fetchone()[0]
            )

        return {
            "status": "warning" if low_disk_warning else "ok",
            "offline_mode": True,
            "smtp_configured": share_worker.is_email_enabled,
            "sqlite_journal_mode": db.get_journal_mode(),
            "camera": cam.get_status().to_dict(),
            "printer": prt.get_status().to_dict(),
            "disk": {
                "data_dir": str(cfg.data_dir),
                "free_gb": disk_free_gb,
                "warning_threshold_gb": cfg.disk_warning_gb,
                "low_disk_warning": low_disk_warning,
            },
            "network": {
                "lan_ips": lan_ips,
                "lan_urls": lan_urls,
                "share_urls": [f"{base}/share" for base in lan_urls],
                "booth_url": f"http://127.0.0.1:{cfg.server_port}/booth",
            },
            "stats": {
                "ready_sessions": session_count,
                "active_print_jobs": queued_prints,
                "pending_shares": pending_shares,
            },
            "active_event": active_event,
            "active_template": active_template,
        }

    @app.post("/api/admin/verify-pin")
    def verify_pin(payload: PinVerifyRequest) -> dict[str, bool]:
        return {"valid": payload.pin == cfg.admin_pin}

    @app.post("/api/system/check-path")
    def check_album_path(payload: PathCheckRequest) -> dict[str, Any]:
        raw = payload.path.strip()
        target = Path(raw).expanduser()
        exists = target.exists()

        # Walk up to nearest existing parent to check disk space and writability
        probe = target
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent

        writable = False
        free_gb = 0.0
        message = ""
        try:
            if probe.exists():
                free_gb = get_disk_free_gb(probe)
                writable = os.access(probe, os.W_OK)
                if not writable:
                    message = "目标目录无写入权限，请更换路径"
                elif free_gb < cfg.disk_warning_gb:
                    message = f"可用空间仅 {free_gb} GB（低于 {cfg.disk_warning_gb} GB 安全红线）"
                else:
                    message = (
                        f"{free_gb} GB 可用 · 目录已存在且可写"
                        if exists
                        else f"{free_gb} GB 可用 · 启动时自动创建目录"
                    )
            else:
                message = "磁盘卷或父目录不存在"
        except OSError as exc:
            message = f"无法检测路径: {exc}"

        return {
            "path": str(target),
            "exists": exists,
            "writable": writable,
            "free_gb": free_gb,
            "low_disk_warning": free_gb < cfg.disk_warning_gb,
            "message": message,
        }

    @app.post("/api/hardware/test-shot")
    async def hardware_test_shot() -> dict[str, Any]:
        test_path = cfg.data_dir / "preflight_test_shot.jpg"
        await asyncio.to_thread(cam.capture_to_file, test_path, 1)
        return {
            "ok": True,
            "image_url": f"/api/hardware/test-shot/image?t={uuid.uuid4().hex[:8]}",
            "camera": cam.get_status().to_dict(),
        }

    @app.get("/api/hardware/test-shot/image")
    def get_hardware_test_shot() -> FileResponse:
        test_path = cfg.data_dir / "preflight_test_shot.jpg"
        if not test_path.exists():
            raise HTTPException(status_code=404, detail="No test shot captured yet")
        return FileResponse(
            test_path,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/hardware/test-print")
    async def hardware_test_print() -> dict[str, Any]:
        active_event, active_tpl = _get_active_event_and_template()
        test_raw = cfg.data_dir / "preflight_test_raw.jpg"
        test_dir = cfg.data_dir / "preflight_print"
        test_dir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(cam.capture_to_file, test_raw, 1)
        comp_path, _ = await asyncio.to_thread(
            compose_session_images,
            [test_raw],
            active_tpl,
            test_dir,
            str(active_event["name"]),
            None,
            str(active_event.get("frame_style_id") or "vogue_obsidian_gold"),
            str(active_event.get("event_date") or ""),
            str(active_event.get("monogram") or "A&B"),
            str(active_event.get("photo_filter") or "natural"),
            str(active_event.get("title_style") or "wedding_romantic"),
            str(active_event.get("title_font") or "serif_luxury"),
            int(active_event.get("title_scale") or 115),
        )
        profile = str(active_tpl["paper_size"])
        await asyncio.to_thread(prt.print_image, comp_path, profile, 1)
        return {
            "ok": True,
            "printer_profile": profile,
            "printer": prt.get_status().to_dict(),
        }

    # ------------------------------------------------------------------
    # Templates, 36 Luxury Frame Styles & Events
    # ------------------------------------------------------------------
    @app.get("/api/templates")
    def list_templates() -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM templates ORDER BY is_builtin DESC, shot_count ASC, created_at DESC"
            ).fetchall()
        return [_serialize_template(r) for r in rows]

    @app.post("/api/templates")
    async def create_custom_template(payload: TemplateCreateRequest) -> dict[str, Any]:
        tpl_id = f"custom_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        slots_dicts = [s.model_dump() for s in payload.slots]
        distinct_shots = {int(s["shot_index"]) for s in slots_dicts}
        shot_count = max(1, len(distinct_shots))
        layout_type = "2x6_strip4" if payload.paper_size == "2x6_cut" else "custom"

        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO templates (
                    id, name, layout_type, paper_size, shot_count,
                    canvas_width, canvas_height, dpi, slots_json,
                    accent_color, footer_text, is_builtin, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 300, ?, ?, ?, 0, ?)
                """,
                (
                    tpl_id,
                    payload.name.strip(),
                    layout_type,
                    payload.paper_size,
                    shot_count,
                    payload.canvas_width,
                    payload.canvas_height,
                    json.dumps(slots_dicts),
                    payload.accent_color,
                    payload.footer_text.strip() or "ALPHABOOTH  •  CUSTOM",
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM templates WHERE id = ?", (tpl_id,)).fetchone()
        return _serialize_template(row)

    @app.delete("/api/templates/{template_id}")
    async def delete_custom_template(template_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Template not found")
            if int(row["is_builtin"]) == 1:
                raise HTTPException(status_code=400, detail="Built-in templates cannot be deleted")
            in_use_evt = conn.execute(
                "SELECT id FROM events WHERE active_template_id = ? LIMIT 1",
                (template_id,),
            ).fetchone()
            if in_use_evt is not None:
                raise HTTPException(
                    status_code=400,
                    detail="Template is currently assigned to an event; switch template first",
                )
            in_use_sess = conn.execute(
                "SELECT id FROM sessions WHERE template_id = ? LIMIT 1",
                (template_id,),
            ).fetchone()
            if in_use_sess is not None:
                raise HTTPException(
                    status_code=400,
                    detail="Template has existing captured sessions and cannot be deleted",
                )
            conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))
        return {"deleted": True, "id": template_id}

    @app.get("/api/frame-styles")
    def list_frame_styles() -> dict[str, Any]:
        return {
            "total": len(LUXURY_FRAME_STYLES),
            "collections": FRAME_COLLECTIONS,
            "styles": [s.to_dict() for s in LUXURY_FRAME_STYLES],
            "filters": PHOTO_FILTER_PRESETS,
            "title_styles": TITLE_STYLE_PRESETS,
            "title_fonts": TITLE_FONT_PRESETS,
        }

    @app.get("/api/frames/preview")
    async def preview_luxury_frame(
        frame_style_id: str = Query(default="vogue_obsidian_gold"),
        template_id: str = Query(default="4x6_single"),
        name: str = Query(default="Julian & Eleanor"),
        date: str = Query(default="2026-12-20"),
        monogram: str = Query(default="J&E"),
        photo_filter: str = Query(default="natural"),
        title_style: str = Query(default="wedding_romantic"),
        title_font: str = Query(default="serif_luxury"),
        title_scale: int = Query(default=115, ge=70, le=180),
        event_id: str | None = Query(default=None),
    ) -> Response:
        with db.connect() as conn:
            tpl_row = conn.execute(
                "SELECT * FROM templates WHERE id = ?", (template_id,)
            ).fetchone()
            if tpl_row is None:
                raise HTTPException(status_code=404, detail="Template not found")
            overlay_path: Path | None = None
            if event_id:
                ev_row = conn.execute(
                    "SELECT overlay_path FROM events WHERE id = ?", (event_id,)
                ).fetchone()
                if ev_row and ev_row["overlay_path"]:
                    overlay_path = Path(str(ev_row["overlay_path"]))

        jpeg_bytes = await asyncio.to_thread(
            render_frame_preview_bytes,
            dict(tpl_row),
            frame_style_id,
            name,
            date,
            monogram,
            overlay_path,
            560,
            photo_filter,
            title_style,
            title_font,
            title_scale,
        )
        return Response(
            content=jpeg_bytes,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/events")
    def list_events() -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*,
                       (SELECT COUNT(*) FROM sessions s WHERE s.event_id = e.id AND s.status = 'ready')
                       AS session_count
                FROM events e
                ORDER BY e.is_active DESC, e.created_at DESC
                """
            ).fetchall()
        return [_serialize_event(r, cfg.sessions_dir) for r in rows]

    @app.post("/api/events")
    async def create_event(payload: EventCreateRequest) -> dict[str, Any]:
        event_id = f"evt_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        event_date = payload.event_date.strip() or now[:10]
        monogram = (payload.monogram.strip() or "A&B").upper()
        album_dir_clean = payload.album_dir.strip() if payload.album_dir else None
        if album_dir_clean == "":
            album_dir_clean = None
        valid_frame_style = get_frame_style(payload.frame_style_id).id

        with db.connect() as conn:
            tpl = conn.execute(
                "SELECT id FROM templates WHERE id = ?", (payload.active_template_id,)
            ).fetchone()
            if tpl is None:
                raise HTTPException(status_code=400, detail="Unknown template_id")
            if payload.activate:
                conn.execute("UPDATE events SET is_active = 0")
            conn.execute(
                """
                INSERT INTO events (
                    id, name, slug, event_date, monogram, album_dir,
                    active_template_id, frame_style_id, title_style, title_font, title_scale,
                    ui_theme, photo_filter,
                    is_active, countdown_seconds, max_copies,
                    auto_print_copies, auto_reset_seconds, slideshow_interval_seconds, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    payload.name.strip(),
                    _slugify(payload.name),
                    event_date,
                    monogram,
                    album_dir_clean,
                    payload.active_template_id,
                    valid_frame_style,
                    payload.title_style,
                    payload.title_font,
                    payload.title_scale,
                    payload.ui_theme,
                    payload.photo_filter,
                    1 if payload.activate else 0,
                    payload.countdown_seconds,
                    payload.max_copies,
                    payload.auto_print_copies,
                    payload.auto_reset_seconds,
                    payload.slideshow_interval_seconds,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        result = _serialize_event(row, cfg.sessions_dir)
        result["session_count"] = 0
        if payload.activate:
            await ws_hub.broadcast("event_updated", result)
        return result

    @app.patch("/api/events/{event_id}")
    async def update_event(event_id: str, payload: EventUpdateRequest) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")

            new_name = payload.name.strip() if payload.name is not None else existing["name"]
            new_date = (
                payload.event_date.strip()
                if payload.event_date is not None
                else existing["event_date"]
            )
            new_monogram = (
                (payload.monogram.strip() or "A&B").upper()
                if payload.monogram is not None
                else existing["monogram"]
            )
            if payload.album_dir is not None:
                new_album_dir = payload.album_dir.strip() or None
            else:
                new_album_dir = existing["album_dir"]

            new_tpl = (
                payload.active_template_id
                if payload.active_template_id is not None
                else existing["active_template_id"]
            )
            if payload.active_template_id is not None:
                tpl = conn.execute("SELECT id FROM templates WHERE id = ?", (new_tpl,)).fetchone()
                if tpl is None:
                    raise HTTPException(status_code=400, detail="Unknown template_id")

            new_frame_style = (
                get_frame_style(payload.frame_style_id).id
                if payload.frame_style_id is not None
                else existing["frame_style_id"]
            )
            new_title_style = (
                payload.title_style
                if payload.title_style is not None
                else existing["title_style"]
            )
            new_title_font = (
                payload.title_font
                if payload.title_font is not None
                else existing["title_font"]
            )
            new_title_scale = (
                payload.title_scale
                if payload.title_scale is not None
                else existing["title_scale"]
            )
            new_ui_theme = (
                payload.ui_theme if payload.ui_theme is not None else existing["ui_theme"]
            )
            new_photo_filter = (
                payload.photo_filter
                if payload.photo_filter is not None
                else existing["photo_filter"]
            )

            new_countdown = (
                payload.countdown_seconds
                if payload.countdown_seconds is not None
                else existing["countdown_seconds"]
            )
            new_max_copies = (
                payload.max_copies if payload.max_copies is not None else existing["max_copies"]
            )
            new_auto_print = (
                payload.auto_print_copies
                if payload.auto_print_copies is not None
                else existing["auto_print_copies"]
            )
            new_auto_reset = (
                payload.auto_reset_seconds
                if payload.auto_reset_seconds is not None
                else existing["auto_reset_seconds"]
            )
            new_slideshow_interval = (
                payload.slideshow_interval_seconds
                if payload.slideshow_interval_seconds is not None
                else existing["slideshow_interval_seconds"]
            )

            conn.execute(
                """
                UPDATE events
                SET name = ?, event_date = ?, monogram = ?, album_dir = ?,
                    active_template_id = ?, frame_style_id = ?,
                    title_style = ?, title_font = ?, title_scale = ?,
                    ui_theme = ?, photo_filter = ?, countdown_seconds = ?, max_copies = ?,
                    auto_print_copies = ?, auto_reset_seconds = ?,
                    slideshow_interval_seconds = ?
                WHERE id = ?
                """,
                (
                    new_name,
                    new_date,
                    new_monogram,
                    new_album_dir,
                    new_tpl,
                    new_frame_style,
                    new_title_style,
                    new_title_font,
                    new_title_scale,
                    new_ui_theme,
                    new_photo_filter,
                    new_countdown,
                    new_max_copies,
                    new_auto_print,
                    new_auto_reset,
                    new_slideshow_interval,
                    event_id,
                ),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        result = _serialize_event(row, cfg.sessions_dir)
        if result["is_active"]:
            await ws_hub.broadcast("event_updated", result)
        return result

    @app.post("/api/events/{event_id}/activate")
    async def activate_event(event_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")
            conn.execute("UPDATE events SET is_active = 0")
            conn.execute("UPDATE events SET is_active = 1 WHERE id = ?", (event_id,))
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        result = _serialize_event(row, cfg.sessions_dir)
        await ws_hub.broadcast("event_updated", result)
        return result

    @app.post("/api/events/{event_id}/overlay")
    async def upload_event_overlay(event_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Overlay PNG exceeds 15MB limit")

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                if img.format != "PNG":
                    raise HTTPException(status_code=400, detail="Overlay must be a PNG image")
                rgba = img.convert("RGBA")
                out_buf = io.BytesIO()
                rgba.save(out_buf, format="PNG", optimize=True)
                clean_png_bytes = out_buf.getvalue()
                rgba.close()
                out_buf.close()
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid PNG image: {exc}") from exc

        target_path = cfg.overlays_dir / f"{event_id}_overlay.png"
        await asyncio.to_thread(atomic_write_bytes, target_path, clean_png_bytes)

        with db.connect() as conn:
            conn.execute(
                "UPDATE events SET overlay_path = ? WHERE id = ?",
                (str(target_path), event_id),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        result = _serialize_event(row)
        if result["is_active"]:
            await ws_hub.broadcast("event_updated", result)
        return result

    @app.get("/api/events/{event_id}/overlay")
    def get_event_overlay(event_id: str) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT overlay_path FROM events WHERE id = ?", (event_id,)
            ).fetchone()
        if row is None or not row["overlay_path"]:
            raise HTTPException(status_code=404, detail="Event overlay not configured")
        path = Path(str(row["overlay_path"]))
        if not path.exists():
            raise HTTPException(status_code=404, detail="Overlay file missing on disk")
        return FileResponse(
            path,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.delete("/api/events/{event_id}/overlay")
    async def delete_event_overlay(event_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")
            old_path = existing["overlay_path"]
            conn.execute("UPDATE events SET overlay_path = NULL WHERE id = ?", (event_id,))
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        if old_path:
            p = Path(str(old_path))
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

        result = _serialize_event(row, cfg.sessions_dir)
        if result["is_active"]:
            await ws_hub.broadcast("event_updated", result)
        return result

    _BGM_MIME_BY_EXT = {
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
    }

    @app.post("/api/events/{event_id}/bgm")
    async def upload_event_bgm(event_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")
            old_bgm = existing["bgm_path"]

        filename = (file.filename or "").strip()
        ext = Path(filename).suffix.lower()
        if ext not in _BGM_MIME_BY_EXT:
            raise HTTPException(
                status_code=400,
                detail="Unsupported audio format. Please upload .mp3, .wav, .m4a, or .ogg",
            )

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty")
        if len(raw_bytes) > 30 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="BGM audio exceeds 30MB limit")

        target_path = cfg.bgm_dir / f"{event_id}_bgm{ext}"
        await asyncio.to_thread(atomic_write_bytes, target_path, raw_bytes)

        if old_bgm and str(old_bgm) != str(target_path):
            try:
                Path(str(old_bgm)).unlink(missing_ok=True)
            except OSError:
                pass

        with db.connect() as conn:
            conn.execute(
                "UPDATE events SET bgm_path = ? WHERE id = ?",
                (str(target_path), event_id),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        result = _serialize_event(row, cfg.sessions_dir)
        if result["is_active"]:
            await ws_hub.broadcast("event_updated", result)
        return result

    @app.get("/api/events/{event_id}/bgm")
    def get_event_bgm(event_id: str) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT bgm_path FROM events WHERE id = ?", (event_id,)
            ).fetchone()
        if row is None or not row["bgm_path"]:
            raise HTTPException(status_code=404, detail="Event BGM not configured")
        path = Path(str(row["bgm_path"]))
        if not path.exists():
            raise HTTPException(status_code=404, detail="BGM file missing on disk")
        media_type = _BGM_MIME_BY_EXT.get(path.suffix.lower(), "audio/mpeg")
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Cache-Control": "no-store"},
        )

    @app.delete("/api/events/{event_id}/bgm")
    async def delete_event_bgm(event_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Event not found")
            old_path = existing["bgm_path"]
            conn.execute("UPDATE events SET bgm_path = NULL WHERE id = ?", (event_id,))
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()

        if old_path:
            p = Path(str(old_path))
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

        result = _serialize_event(row, cfg.sessions_dir)
        if result["is_active"]:
            await ws_hub.broadcast("event_updated", result)
        return result

    @app.get("/api/events/{event_id}/export.zip")
    async def export_event_archive(
        event_id: str,
        include_raw: bool = Query(default=True),
    ) -> FileResponse:
        with db.connect() as conn:
            evt = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if evt is None:
                raise HTTPException(status_code=404, detail="Event not found")
            session_rows = conn.execute(
                """
                SELECT id, raw_files_json, composite_path, gif_path, created_at
                FROM sessions
                WHERE event_id = ? AND status = 'ready'
                ORDER BY created_at ASC
                """,
                (event_id,),
            ).fetchall()
            share_rows = conn.execute(
                """
                SELECT sq.id, sq.session_id, sq.channel, sq.recipient, sq.status, sq.created_at
                FROM share_queue sq
                JOIN sessions s ON s.id = sq.session_id
                WHERE s.event_id = ?
                ORDER BY sq.created_at ASC
                """,
                (event_id,),
            ).fetchall()

        slug = str(evt["slug"])

        def _build_zip_file() -> Path:
            fd, tmp_name = tempfile.mkstemp(prefix=f"alphabooth_{slug}_", suffix=".zip")
            os.close(fd)
            tmp_path = Path(tmp_name)
            with zipfile.ZipFile(tmp_path, mode="w", compression=zipfile.ZIP_STORED) as zf:
                for idx, srow in enumerate(session_rows, start=1):
                    sid = str(srow["id"])
                    comp = srow["composite_path"]
                    if comp and Path(str(comp)).exists():
                        zf.write(str(comp), arcname=f"composites/{idx:04d}_{sid}.jpg")
                    gif_p = srow["gif_path"]
                    if gif_p and Path(str(gif_p)).exists():
                        zf.write(str(gif_p), arcname=f"gifs/{idx:04d}_{sid}.gif")
                    if include_raw:
                        raw_list = json.loads(srow["raw_files_json"] or "[]")
                        for r_idx, raw_p in enumerate(raw_list, start=1):
                            if Path(raw_p).exists():
                                zf.write(raw_p, arcname=f"raw/{sid}/raw_{r_idx:02d}.jpg")

                csv_buf = io.StringIO()
                writer = csv.writer(csv_buf)
                writer.writerow(["share_id", "session_id", "channel", "recipient", "status", "created_at"])
                for sh in share_rows:
                    writer.writerow([
                        sh["id"],
                        sh["session_id"],
                        sh["channel"],
                        sh["recipient"],
                        sh["status"],
                        sh["created_at"],
                    ])
                zf.writestr("shares.csv", csv_buf.getvalue().encode("utf-8-sig"))
            return tmp_path

        zip_path = await asyncio.to_thread(_build_zip_file)

        def _cleanup(path: Path) -> None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

        return FileResponse(
            zip_path,
            media_type="application/zip",
            filename=f"alphabooth_{slug}_archive.zip",
            background=BackgroundTask(_cleanup, zip_path),
        )

    # ------------------------------------------------------------------
    # Brand & Event Analytics Dashboard + CSV Report Export
    # ------------------------------------------------------------------
    def _compute_analytics_summary(event_id: str | None) -> dict[str, Any]:
        with db.connect() as conn:
            scope_event: dict[str, Any] | None = None
            if event_id == "all":
                target_event_id: str | None = None
            elif event_id:
                ev_row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
                if ev_row is None:
                    raise HTTPException(status_code=404, detail="Event not found")
                scope_event = _serialize_event(ev_row, cfg.sessions_dir)
                target_event_id = str(ev_row["id"])
            else:
                active_evt, _ = _get_active_event_and_template()
                scope_event = active_evt
                target_event_id = str(active_evt["id"])

            if target_event_id is not None:
                session_rows = conn.execute(
                    """
                    SELECT s.id, s.event_id, s.template_id, s.status, s.gif_path, s.created_at,
                           t.name AS template_name, t.paper_size AS paper_size
                    FROM sessions s
                    LEFT JOIN templates t ON t.id = s.template_id
                    WHERE s.event_id = ? AND s.status = 'ready'
                    ORDER BY s.created_at DESC
                    """,
                    (target_event_id,),
                ).fetchall()
                print_rows = conn.execute(
                    """
                    SELECT pj.id, pj.session_id, pj.printer_profile, pj.copies, pj.status, pj.created_at
                    FROM print_jobs pj
                    JOIN sessions s ON s.id = pj.session_id
                    WHERE s.event_id = ?
                    ORDER BY pj.created_at DESC
                    """,
                    (target_event_id,),
                ).fetchall()
                share_rows = conn.execute(
                    """
                    SELECT sq.id, sq.session_id, sq.channel, sq.recipient, sq.status, sq.created_at
                    FROM share_queue sq
                    JOIN sessions s ON s.id = sq.session_id
                    WHERE s.event_id = ?
                    ORDER BY sq.created_at DESC
                    """,
                    (target_event_id,),
                ).fetchall()
            else:
                session_rows = conn.execute(
                    """
                    SELECT s.id, s.event_id, s.template_id, s.status, s.gif_path, s.created_at,
                           t.name AS template_name, t.paper_size AS paper_size
                    FROM sessions s
                    LEFT JOIN templates t ON t.id = s.template_id
                    WHERE s.status = 'ready'
                    ORDER BY s.created_at DESC
                    """
                ).fetchall()
                print_rows = conn.execute(
                    """
                    SELECT id, session_id, printer_profile, copies, status, created_at
                    FROM print_jobs
                    ORDER BY created_at DESC
                    """
                ).fetchall()
                share_rows = conn.execute(
                    """
                    SELECT id, session_id, channel, recipient, status, created_at
                    FROM share_queue
                    ORDER BY created_at DESC
                    """
                ).fetchall()

        total_sessions = len(session_rows)
        gif_sessions = sum(1 for r in session_rows if r["gif_path"])

        total_print_jobs = len(print_rows)
        completed_jobs = [r for r in print_rows if r["status"] == "completed"]
        failed_jobs = [r for r in print_rows if r["status"] == "failed"]
        cancelled_jobs = [r for r in print_rows if r["status"] == "cancelled"]
        queued_jobs = [r for r in print_rows if r["status"] in ("queued", "printing")]
        total_printed_copies = sum(int(r["copies"]) for r in completed_jobs)
        finished_count = len(completed_jobs) + len(failed_jobs)
        print_success_rate = (
            round(len(completed_jobs) / finished_count * 100, 1) if finished_count > 0 else 100.0
        )

        share_total = len(share_rows)
        share_email_count = sum(1 for r in share_rows if r["channel"] == "email")
        share_whatsapp_count = sum(1 for r in share_rows if r["channel"] == "whatsapp")
        share_sent_count = sum(1 for r in share_rows if r["status"] == "sent")
        unique_recipients = len({str(r["recipient"]).strip().lower() for r in share_rows if r["recipient"]})

        # Template popularity breakdown
        tpl_counts: dict[str, dict[str, Any]] = {}
        for r in session_rows:
            tid = str(r["template_id"])
            if tid not in tpl_counts:
                tpl_counts[tid] = {
                    "template_id": tid,
                    "template_name": str(r["template_name"] or tid),
                    "paper_size": str(r["paper_size"] or "4x6"),
                    "count": 0,
                }
            tpl_counts[tid]["count"] += 1

        template_breakdown = sorted(
            tpl_counts.values(),
            key=lambda x: (-int(x["count"]), str(x["template_id"])),
        )
        for item in template_breakdown:
            item["share_pct"] = (
                round(int(item["count"]) / total_sessions * 100, 1) if total_sessions > 0 else 0.0
            )

        # Hourly activity buckets (HH:00)
        hourly_map: dict[str, dict[str, Any]] = {}
        for r in session_rows:
            ts = str(r["created_at"] or "")
            hour_key = f"{ts[11:13]}:00" if len(ts) >= 13 else "00:00"
            if hour_key not in hourly_map:
                hourly_map[hour_key] = {"hour": hour_key, "sessions": 0, "prints": 0}
            hourly_map[hour_key]["sessions"] += 1
        for r in completed_jobs:
            ts = str(r["created_at"] or "")
            hour_key = f"{ts[11:13]}:00" if len(ts) >= 13 else "00:00"
            if hour_key not in hourly_map:
                hourly_map[hour_key] = {"hour": hour_key, "sessions": 0, "prints": 0}
            hourly_map[hour_key]["prints"] += int(r["copies"])
        hourly_activity = sorted(hourly_map.values(), key=lambda x: str(x["hour"]))

        peak_hour = (
            max(hourly_activity, key=lambda x: int(x["sessions"]))["hour"]
            if hourly_activity
            else "--"
        )

        # Estimated guest reach (avg ~2.4 guests per group photo + digital shares)
        estimated_guests = int(round(total_sessions * 2.4))

        return {
            "scope": "all" if target_event_id is None else "event",
            "event": scope_event,
            "generated_at": utc_now_iso(),
            "kpis": {
                "total_sessions": total_sessions,
                "gif_sessions": gif_sessions,
                "gif_rate_pct": round(gif_sessions / total_sessions * 100, 1) if total_sessions else 0.0,
                "total_print_jobs": total_print_jobs,
                "total_printed_copies": total_printed_copies,
                "print_success_rate_pct": print_success_rate,
                "share_total": share_total,
                "share_email_count": share_email_count,
                "share_whatsapp_count": share_whatsapp_count,
                "share_sent_count": share_sent_count,
                "unique_recipients": unique_recipients,
                "estimated_guests": estimated_guests,
                "peak_hour": peak_hour,
            },
            "print_status": {
                "completed": len(completed_jobs),
                "failed": len(failed_jobs),
                "cancelled": len(cancelled_jobs),
                "queued": len(queued_jobs),
            },
            "template_breakdown": template_breakdown,
            "hourly_activity": hourly_activity,
        }

    @app.get("/api/analytics/summary")
    def get_analytics_summary(event_id: str | None = Query(default=None)) -> dict[str, Any]:
        return _compute_analytics_summary(event_id)

    @app.get("/api/analytics/report.csv")
    def export_analytics_csv(event_id: str | None = Query(default=None)) -> Response:
        summary = _compute_analytics_summary(event_id)
        kpis = summary["kpis"]
        evt_name = summary["event"]["name"] if summary["event"] else "All Events"
        slug = summary["event"]["slug"] if summary["event"] else "all-events"

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["AlphaBooth Commercial Event Analytics Report"])
        writer.writerow(["Event", evt_name])
        writer.writerow(["Generated At (UTC)", summary["generated_at"]])
        writer.writerow([])
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Total Photo Sessions", kpis["total_sessions"]])
        writer.writerow(["Boomerang GIF Sessions", kpis["gif_sessions"]])
        writer.writerow(["Total Printed Copies", kpis["total_printed_copies"]])
        writer.writerow(["Print Success Rate (%)", kpis["print_success_rate_pct"]])
        writer.writerow(["Total Digital Shares", kpis["share_total"]])
        writer.writerow(["Email Shares", kpis["share_email_count"]])
        writer.writerow(["WhatsApp Shares", kpis["share_whatsapp_count"]])
        writer.writerow(["Unique Recipients", kpis["unique_recipients"]])
        writer.writerow(["Estimated Guests Reached", kpis["estimated_guests"]])
        writer.writerow(["Peak Hour", kpis["peak_hour"]])
        writer.writerow([])
        writer.writerow(["Template ID", "Template Name", "Paper Size", "Sessions", "Share (%)"])
        for tpl in summary["template_breakdown"]:
            writer.writerow([
                tpl["template_id"],
                tpl["template_name"],
                tpl["paper_size"],
                tpl["count"],
                tpl["share_pct"],
            ])
        writer.writerow([])
        writer.writerow(["Hour", "Sessions", "Printed Copies"])
        for row in summary["hourly_activity"]:
            writer.writerow([row["hour"], row["sessions"], row["prints"]])

        csv_bytes = buf.getvalue().encode("utf-8-sig")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="alphabooth_{slug}_report.csv"',
                "Cache-Control": "no-store",
            },
        )

    # ------------------------------------------------------------------
    # Camera LiveView (MJPEG)
    # ------------------------------------------------------------------
    @app.get("/api/camera/liveview")
    async def camera_liveview(max_frames: int = Query(default=0, ge=0, le=500)) -> StreamingResponse:
        async def frame_generator() -> AsyncIterator[bytes]:
            sent = 0
            async for frame in cam.liveview_frames():
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                    + frame
                    + b"\r\n"
                )
                sent += 1
                if max_frames > 0 and sent >= max_frames:
                    break

        return StreamingResponse(
            frame_generator(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    # ------------------------------------------------------------------
    # Capture Sessions & 300 DPI Compositor
    # ------------------------------------------------------------------
    @app.post("/api/sessions/start")
    def start_session(payload: SessionStartRequest | None = None) -> dict[str, Any]:
        req = payload or SessionStartRequest()
        active_event, active_tpl = _get_active_event_and_template()
        event_id = req.event_id or active_event["id"]
        template_id = req.template_id or active_tpl["id"]

        with db.connect() as conn:
            evt = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if evt is None:
                raise HTTPException(status_code=404, detail="Event not found")
            tpl = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
            if tpl is None:
                raise HTTPException(status_code=404, detail="Template not found")

            session_id = f"ses_{uuid.uuid4().hex[:10]}"
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO sessions (
                    id, event_id, template_id, status, raw_files_json, created_at
                ) VALUES (?, ?, ?, 'capturing', '[]', ?)
                """,
                (session_id, event_id, template_id, now),
            )
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()

        result = _serialize_session(row)
        result["template"] = _serialize_template(tpl)
        return result

    def _session_output_dir(evt_row: Any, session_id: str) -> Path:
        if evt_row is not None and evt_row["album_dir"]:
            base = Path(str(evt_row["album_dir"])).expanduser()
            return base / session_id
        return cfg.sessions_dir / session_id

    @app.post("/api/sessions/{session_id}/capture")
    async def capture_shot(session_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Session not found")
            tpl = conn.execute(
                "SELECT * FROM templates WHERE id = ?", (row["template_id"],)
            ).fetchone()
            evt_row = conn.execute(
                "SELECT * FROM events WHERE id = ?", (row["event_id"],)
            ).fetchone()
            raw_files: list[str] = json.loads(row["raw_files_json"] or "[]")

        shot_number = len(raw_files) + 1
        session_dir = _session_output_dir(evt_row, session_id)
        session_dir.mkdir(parents=True, exist_ok=True)
        target_path = session_dir / f"raw_{shot_number:02d}.jpg"

        await asyncio.to_thread(cam.capture_to_file, target_path, shot_number)
        raw_files.append(str(target_path))

        with db.connect() as conn:
            conn.execute(
                "UPDATE sessions SET raw_files_json = ? WHERE id = ?",
                (json.dumps(raw_files), session_id),
            )

        return {
            "session_id": session_id,
            "shot_number": shot_number,
            "required_shots": int(tpl["shot_count"]) if tpl else shot_number,
            "raw_url": f"/api/sessions/{session_id}/raw/{shot_number - 1}",
        }

    @app.post("/api/sessions/{session_id}/finalize")
    async def finalize_session(session_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Session not found")
            tpl_row = conn.execute(
                "SELECT * FROM templates WHERE id = ?", (row["template_id"],)
            ).fetchone()
            evt_row = conn.execute(
                "SELECT * FROM events WHERE id = ?", (row["event_id"],)
            ).fetchone()
            raw_files = [Path(p) for p in json.loads(row["raw_files_json"] or "[]")]
            if not raw_files:
                raise HTTPException(status_code=400, detail="No captured shots in session")
            conn.execute(
                "UPDATE sessions SET status = 'compositing' WHERE id = ?", (session_id,)
            )

        session_dir = _session_output_dir(evt_row, session_id)
        overlay_path = (
            Path(str(evt_row["overlay_path"]))
            if evt_row and evt_row["overlay_path"]
            else None
        )
        frame_style = str(evt_row["frame_style_id"]) if evt_row else "vogue_obsidian_gold"
        event_name = str(evt_row["name"]) if evt_row else "ALPHABOOTH"
        event_date = str(evt_row["event_date"]) if evt_row else ""
        monogram = str(evt_row["monogram"]) if evt_row else "A&B"
        photo_filter = str(evt_row["photo_filter"]) if evt_row else "natural"
        title_style = str(evt_row["title_style"]) if evt_row else "wedding_romantic"
        title_font = str(evt_row["title_font"]) if evt_row else "serif_luxury"
        title_scale = int(evt_row["title_scale"] or 115) if evt_row else 115

        try:
            composite_path, thumb_path = await asyncio.to_thread(
                compose_session_images,
                raw_files,
                dict(tpl_row),
                session_dir,
                event_name,
                overlay_path,
                frame_style,
                event_date,
                monogram,
                photo_filter,
                title_style,
                title_font,
                title_scale,
            )
            gif_path = await asyncio.to_thread(
                compose_boomerang_gif,
                raw_files,
                session_dir,
                frame_style,
                event_name,
                event_date,
                monogram,
                photo_filter,
            )
        except Exception as exc:
            with db.connect() as conn:
                conn.execute("UPDATE sessions SET status = 'failed' WHERE id = ?", (session_id,))
            raise HTTPException(status_code=500, detail=f"Compositing failed: {exc}") from exc

        auto_print_job: dict[str, Any] | None = None
        auto_copies = int(evt_row["auto_print_copies"]) if evt_row else 0
        with db.connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = 'ready', composite_path = ?, thumb_path = ?, gif_path = ?
                WHERE id = ?
                """,
                (str(composite_path), str(thumb_path), str(gif_path), session_id),
            )
            updated_row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()

            if auto_copies > 0:
                job_id = f"prt_{uuid.uuid4().hex[:10]}"
                now = utc_now_iso()
                printer_profile = str(tpl_row["paper_size"]) if tpl_row else "4x6"
                conn.execute(
                    """
                    INSERT INTO print_jobs (
                        id, session_id, printer_profile, copies, status,
                        error_message, attempts, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'queued', NULL, 0, ?, ?)
                    """,
                    (job_id, session_id, printer_profile, auto_copies, now, now),
                )
                job_row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()
                if job_row is not None:
                    auto_print_job = dict(job_row)

        serialized = _serialize_session(updated_row)
        serialized["template_name"] = str(tpl_row["name"]) if tpl_row else ""
        serialized["paper_size"] = str(tpl_row["paper_size"]) if tpl_row else "4x6"
        serialized["auto_print_job"] = auto_print_job
        await ws_hub.broadcast("session_ready", serialized)
        if auto_print_job is not None:
            await ws_hub.broadcast("print_job_updated", auto_print_job)
            print_worker.notify()
        return serialized

    @app.get("/api/sessions")
    def list_sessions(
        limit: int = Query(default=50, ge=1, le=200),
        status: str | None = Query(default="ready"),
    ) -> list[dict[str, Any]]:
        with db.connect() as conn:
            if status:
                rows = conn.execute(
                    """
                    SELECT s.*, t.name AS template_name, t.paper_size AS paper_size
                    FROM sessions s
                    JOIN templates t ON t.id = s.template_id
                    WHERE s.status = ?
                    ORDER BY s.created_at DESC
                    LIMIT ?
                    """,
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT s.*, t.name AS template_name, t.paper_size AS paper_size
                    FROM sessions s
                    JOIN templates t ON t.id = s.template_id
                    ORDER BY s.created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [_serialize_session(r) for r in rows]

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute(
                """
                SELECT s.*, t.name AS template_name, t.paper_size AS paper_size
                FROM sessions s
                JOIN templates t ON t.id = s.template_id
                WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return _serialize_session(row)

    @app.get("/api/sessions/{session_id}/image")
    def get_session_image(
        session_id: str,
        download: bool = Query(default=False),
    ) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT composite_path FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None or not row["composite_path"]:
            raise HTTPException(status_code=404, detail="Composite image not ready")
        path = Path(str(row["composite_path"]))
        if not path.exists():
            raise HTTPException(status_code=404, detail="Composite image missing on disk")
        filename = f"alphabooth_{session_id}.jpg" if download else None
        return FileResponse(path, media_type="image/jpeg", filename=filename)

    @app.get("/api/sessions/{session_id}/thumb")
    def get_session_thumb(session_id: str) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT thumb_path FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None or not row["thumb_path"]:
            raise HTTPException(status_code=404, detail="Thumbnail not ready")
        path = Path(str(row["thumb_path"]))
        if not path.exists():
            raise HTTPException(status_code=404, detail="Thumbnail missing on disk")
        return FileResponse(
            path,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/api/sessions/{session_id}/raw/{shot_index}")
    def get_session_raw(session_id: str, shot_index: int) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT raw_files_json FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Session not found")
        raw_files = json.loads(row["raw_files_json"] or "[]")
        if shot_index < 0 or shot_index >= len(raw_files):
            raise HTTPException(status_code=404, detail="Raw shot index out of range")
        path = Path(raw_files[shot_index])
        if not path.exists():
            raise HTTPException(status_code=404, detail="Raw image missing on disk")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/sessions/{session_id}/gif")
    def get_session_gif(
        session_id: str,
        download: bool = Query(default=False),
    ) -> FileResponse:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT gif_path FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None or not row["gif_path"]:
            raise HTTPException(status_code=404, detail="Boomerang GIF not ready")
        path = Path(str(row["gif_path"]))
        if not path.exists():
            raise HTTPException(status_code=404, detail="Boomerang GIF missing on disk")
        filename = f"alphabooth_{session_id}_boomerang.gif" if download else None
        return FileResponse(
            path,
            media_type="image/gif",
            filename=filename,
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.post("/api/sessions/{session_id}/signature")
    async def apply_session_signature(
        session_id: str,
        payload: SignatureApplyRequest,
    ) -> dict[str, Any]:
        with db.connect() as conn:
            row = conn.execute(
                """
                SELECT s.*, t.name AS template_name, t.paper_size AS paper_size, t.dpi AS dpi
                FROM sessions s
                JOIN templates t ON t.id = s.template_id
                WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None or row["status"] != "ready":
            raise HTTPException(status_code=404, detail="Session not found or not ready")
        if not row["composite_path"] or not row["thumb_path"]:
            raise HTTPException(status_code=400, detail="Composite image not ready")

        data_url = payload.png_data_url.strip()
        if "," not in data_url or not data_url.startswith("data:image/png;base64,"):
            raise HTTPException(status_code=400, detail="Signature must be a PNG base64 data URL")

        try:
            sig_bytes = base64.b64decode(data_url.split(",", 1)[1], validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 PNG data: {exc}") from exc

        try:
            await asyncio.to_thread(
                apply_signature_to_composite,
                Path(str(row["composite_path"])),
                Path(str(row["thumb_path"])),
                sig_bytes,
                int(row["dpi"] or 300),
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to apply signature: {exc}") from exc

        serialized = _serialize_session(row)
        serialized["updated_at"] = utc_now_iso()
        await ws_hub.broadcast("session_updated", serialized)
        return serialized

    # ------------------------------------------------------------------
    # Offline Mobile QR Download Page (/download/{session_id})
    # ------------------------------------------------------------------
    @app.get("/download/{session_id}", response_class=HTMLResponse)
    def mobile_download_page(session_id: str) -> HTMLResponse:
        with db.connect() as conn:
            row = conn.execute(
                """
                SELECT s.id, s.status, s.gif_path, s.created_at, e.name AS event_name
                FROM sessions s
                JOIN events e ON e.id = s.event_id
                WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None or row["status"] != "ready":
            raise HTTPException(status_code=404, detail="Photo session not found or not ready")

        safe_id = html.escape(str(row["id"]))
        safe_event = html.escape(str(row["event_name"]))
        has_gif = bool(row["gif_path"] and Path(str(row["gif_path"])).exists())
        gif_section = (
            f"""
    <div class="divider"></div>
    <p class="section-label">BOOMERANG 动图</p>
    <img src="/api/sessions/{safe_id}/gif" alt="AlphaBooth Boomerang {safe_id}" />
    <a class="btn btn-outline" href="/api/sessions/{safe_id}/gif?download=1" download="alphabooth_{safe_id}_boomerang.gif">
      保存 Boomerang 动图 (GIF)
    </a>"""
            if has_gif
            else ""
        )
        page = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>{safe_event} - 照片与动图下载</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #110f0d;
      color: #f5efe6;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 24px 16px 44px;
    }}
    .card {{
      width: 100%;
      max-width: 460px;
      background: #1b1713;
      border: 1px solid rgba(214, 183, 123, 0.35);
      border-radius: 20px;
      padding: 22px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
      text-align: center;
    }}
    h1 {{ font-family: Georgia, serif; font-weight: 400; font-size: 22px; margin: 0 0 6px; color: #edd7a6; }}
    p {{ font-size: 13px; color: #a99d8b; margin: 0 0 16px; }}
    .section-label {{ font-size: 11px; letter-spacing: 0.2em; color: #d6b77b; margin: 4px 0 12px; }}
    .divider {{ height: 1px; background: rgba(214, 183, 123, 0.22); margin: 20px 0 16px; }}
    img {{
      width: 100%;
      height: auto;
      border-radius: 10px;
      border: 1px solid rgba(214, 183, 123, 0.28);
      display: block;
      margin-bottom: 16px;
    }}
    .btn {{
      display: block;
      width: 100%;
      padding: 14px 18px;
      border-radius: 12px;
      background: linear-gradient(135deg, #ebd6a7, #b9934c);
      color: #1a140b;
      font-weight: 700;
      font-size: 15px;
      text-decoration: none;
      margin-bottom: 10px;
    }}
    .btn-outline {{
      background: transparent;
      color: #edd7a6;
      border: 1px solid rgba(214, 183, 123, 0.55);
    }}
    .tip {{ font-size: 12px; color: #a99d8b; margin-top: 10px; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{safe_event}</h1>
    <p>AlphaBooth 现场局域网高清原图 &amp; Boomerang 动图</p>
    <img src="/api/sessions/{safe_id}/image" alt="AlphaBooth Photo {safe_id}" />
    <a class="btn" href="/api/sessions/{safe_id}/image?download=1" download="alphabooth_{safe_id}.jpg">
      保存高清原图 (300 DPI)
    </a>
    {gif_section}
    <div class="tip">iPhone / iPad 用户也可长按上方图片或动图选择“存储到照片”</div>
  </div>
</body>
</html>"""
        return HTMLResponse(content=page)

    # ------------------------------------------------------------------
    # Persistent Print Queue
    # ------------------------------------------------------------------
    @app.post("/api/print-jobs")
    async def create_print_job(payload: PrintJobCreateRequest) -> dict[str, Any]:
        with db.connect() as conn:
            session_row = conn.execute(
                """
                SELECT s.id, s.status, t.paper_size
                FROM sessions s
                JOIN templates t ON t.id = s.template_id
                WHERE s.id = ?
                """,
                (payload.session_id,),
            ).fetchone()
            if session_row is None:
                raise HTTPException(status_code=404, detail="Session not found")
            if session_row["status"] != "ready":
                raise HTTPException(status_code=400, detail="Session is not ready to print")

            job_id = f"prt_{uuid.uuid4().hex[:10]}"
            now = utc_now_iso()
            printer_profile = str(session_row["paper_size"])
            conn.execute(
                """
                INSERT INTO print_jobs (
                    id, session_id, printer_profile, copies, status,
                    error_message, attempts, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'queued', NULL, 0, ?, ?)
                """,
                (job_id, payload.session_id, printer_profile, payload.copies, now, now),
            )
            row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()

        job_dict = dict(row)
        await ws_hub.broadcast("print_job_updated", job_dict)
        print_worker.notify()
        return job_dict

    @app.get("/api/print-jobs")
    def list_print_jobs(limit: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM print_jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/print-jobs/{job_id}/retry")
    async def retry_print_job(job_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Print job not found")
            if row["status"] not in ("failed", "cancelled"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot retry job in status '{row['status']}'",
                )
            conn.execute(
                """
                UPDATE print_jobs
                SET status = 'queued', error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (now, job_id),
            )
            updated = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()

        job_dict = dict(updated)
        await ws_hub.broadcast("print_job_updated", job_dict)
        print_worker.notify()
        return job_dict

    @app.post("/api/print-jobs/{job_id}/cancel")
    async def cancel_print_job(job_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Print job not found")
            if row["status"] != "queued":
                raise HTTPException(
                    status_code=400,
                    detail=f"Only queued jobs can be cancelled (current: '{row['status']}')",
                )
            conn.execute(
                """
                UPDATE print_jobs
                SET status = 'cancelled', updated_at = ?
                WHERE id = ?
                """,
                (now, job_id),
            )
            updated = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()

        job_dict = dict(updated)
        await ws_hub.broadcast("print_job_updated", job_dict)
        return job_dict

    # ------------------------------------------------------------------
    # Offline Share Queue (Email / WhatsApp)
    # ------------------------------------------------------------------
    @app.post("/api/shares")
    async def enqueue_share(payload: ShareCreateRequest) -> dict[str, Any]:
        now = utc_now_iso()
        with db.connect() as conn:
            sess = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (payload.session_id,)
            ).fetchone()
            if sess is None:
                raise HTTPException(status_code=404, detail="Session not found")

            share_id = f"shr_{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO share_queue (
                    id, session_id, channel, recipient, status,
                    error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', NULL, ?, ?)
                """,
                (share_id, payload.session_id, payload.channel, payload.recipient.strip(), now, now),
            )
            row = conn.execute("SELECT * FROM share_queue WHERE id = ?", (share_id,)).fetchone()
        share_dict = dict(row)
        await ws_hub.broadcast("share_updated", share_dict)
        if share_worker.is_email_enabled and payload.channel == "email":
            share_worker.notify()
        return share_dict

    @app.get("/api/shares")
    def list_shares(limit: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM share_queue ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/shares/flush")
    async def flush_share_queue() -> dict[str, Any]:
        if not share_worker.is_email_enabled:
            return {
                "smtp_configured": False,
                "processed": 0,
                "sent": 0,
                "failed": 0,
                "message": "SMTP not configured (pure offline mode). Set ALPHABOOTH_SMTP_HOST to enable delivery.",
            }
        summary = await share_worker.flush_pending()
        return {
            "smtp_configured": True,
            **summary,
            "message": f"已处理 {summary['processed']} 条，成功 {summary['sent']} 条，失败 {summary['failed']} 条",
        }

    @app.post("/api/shares/{share_id}/retry")
    async def retry_share(share_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM share_queue WHERE id = ?", (share_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Share item not found")
            if row["status"] != "failed":
                raise HTTPException(
                    status_code=400,
                    detail=f"Only failed share items can be retried (current: '{row['status']}')",
                )
            conn.execute(
                """
                UPDATE share_queue
                SET status = 'pending', error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (now, share_id),
            )
            updated = conn.execute("SELECT * FROM share_queue WHERE id = ?", (share_id,)).fetchone()
        share_dict = dict(updated)
        await ws_hub.broadcast("share_updated", share_dict)
        if share_worker.is_email_enabled:
            share_worker.notify()
        return share_dict

    # ------------------------------------------------------------------
    # WebSocket Realtime Hub
    # ------------------------------------------------------------------
    @app.websocket("/ws/events")
    async def websocket_events(websocket: WebSocket) -> None:
        await ws_hub.connect(websocket)
        try:
            await websocket.send_json({"type": "connected", "payload": {"offline_mode": True}})
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_json({"type": "pong", "payload": {}})
        except WebSocketDisconnect:
            await ws_hub.disconnect(websocket)
        except Exception:
            await ws_hub.disconnect(websocket)

    # ------------------------------------------------------------------
    # Production SPA Static Hosting (frontend/dist)
    # ------------------------------------------------------------------
    dist_dir = cfg.frontend_dist_dir
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    @app.get("/launcher", include_in_schema=False)
    @app.get("/setup", include_in_schema=False)
    @app.get("/setup/{event_id}", include_in_schema=False)
    @app.get("/booth", include_in_schema=False)
    @app.get("/share", include_in_schema=False)
    @app.get("/slideshow", include_in_schema=False)
    @app.get("/analytics", include_in_schema=False)
    @app.get("/editor", include_in_schema=False)
    @app.get("/admin", include_in_schema=False)
    def serve_spa(event_id: str | None = None) -> Any:
        _ = event_id
        index_file = dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return HTMLResponse(
            "<h1>AlphaBooth Backend Running</h1>"
            "<p>Frontend build not found in <code>frontend/dist</code>. "
            "Run <code>npm run build</code> in <code>frontend/</code> or use Vite dev server.</p>"
        )

    return app


app = create_app()

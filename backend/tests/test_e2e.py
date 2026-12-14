"""End-to-end pytest suite for AlphaBooth backend MVP."""

from __future__ import annotations

import io
import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.hardware.mock_camera import MockCameraProvider
from app.hardware.mock_printer import MockPrinterProvider
from app.main import create_app


def _make_settings(tmp_path: Path, disk_warning_gb: float = 20.0) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dist_dir=tmp_path / "nonexistent_dist",
        admin_pin="1234",
        camera_provider="mock",
        printer_provider="mock",
        disk_warning_gb=disk_warning_gb,
        server_port=8000,
        mock_print_delay_seconds=0.05,
    )


def _wait_for_print_status(client: TestClient, job_id: str, expected: str, timeout: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        jobs = client.get("/api/print-jobs").json()
        for job in jobs:
            if job["id"] == job_id and job["status"] == expected:
                return job
        time.sleep(0.05)
    raise AssertionError(f"Print job {job_id} did not reach status '{expected}' within {timeout}s")


def test_health_presets_and_low_disk_warning(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path, disk_warning_gb=20.0))
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["offline_mode"] is True
        assert body["sqlite_journal_mode"] == "wal"
        assert body["camera"]["connected"] is True
        assert body["printer"]["connected"] is True
        assert body["printer"]["media_remaining"] == 700
        assert body["disk"]["warning_threshold_gb"] == 20.0
        assert body["active_event"]["id"] == "evt_default"
        assert body["active_template"]["id"] == "4x6_grid3"

        tpls = client.get("/api/templates").json()
        tpl_ids = {t["id"] for t in tpls}
        assert tpl_ids == {
            "4x6_single",
            "4x6_portrait",
            "4x6_portrait_dual",
            "4x6_grid3",
            "4x6_grid4",
            "2x6_strip4",
        }

        assert client.post("/api/admin/verify-pin", json={"pin": "1234"}).json() == {"valid": True}
        assert client.post("/api/admin/verify-pin", json={"pin": "9999"}).json() == {"valid": False}

    # Verify low_disk_warning trips when free_gb < threshold
    low_disk_app = create_app(settings=_make_settings(tmp_path / "low", disk_warning_gb=999_999.0))
    with TestClient(low_disk_app) as client:
        body = client.get("/api/health").json()
        assert body["status"] == "warning"
        assert body["disk"]["low_disk_warning"] is True


def test_liveview_mjpeg_stream(tmp_path: Path) -> None:
    app = create_app(
        settings=_make_settings(tmp_path),
        camera=MockCameraProvider(fps=15),
    )
    with TestClient(app) as client:
        res = client.get("/api/camera/liveview?max_frames=2")
        assert res.status_code == 200
        assert "multipart/x-mixed-replace" in res.headers["content-type"]
        assert b"--frame" in res.content
        assert b"\xff\xd8\xff" in res.content  # JPEG SOI marker


def test_full_capture_composite_thumb_download_and_ws_broadcast(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        with client.websocket_connect("/ws/events") as ws:
            welcome = ws.receive_json()
            assert welcome["type"] == "connected"

            # 1) Start session with 2x6_strip4 (4 shots, 1200x1800 @ 300 DPI)
            start_res = client.post("/api/sessions/start", json={"template_id": "2x6_strip4"})
            assert start_res.status_code == 200
            session_id = start_res.json()["id"]
            assert start_res.json()["template"]["shot_count"] == 4

            # 2) Capture 4 shots
            for idx in range(1, 5):
                cap_res = client.post(f"/api/sessions/{session_id}/capture")
                assert cap_res.status_code == 200
                assert cap_res.json()["shot_number"] == idx

            # 3) Finalize -> 300 DPI composite + 600px thumbnail + WS session_ready
            fin_res = client.post(f"/api/sessions/{session_id}/finalize")
            assert fin_res.status_code == 200
            fin_body = fin_res.json()
            assert fin_body["status"] == "ready"
            assert fin_body["raw_count"] == 4

            ws_msg = ws.receive_json()
            assert ws_msg["type"] == "session_ready"
            assert ws_msg["payload"]["id"] == session_id

        # 4) Validate 300 DPI composite dimensions and DPI metadata
        img_res = client.get(f"/api/sessions/{session_id}/image")
        assert img_res.status_code == 200
        with Image.open(io.BytesIO(img_res.content)) as comp:
            assert comp.size == (1200, 1800)
            dpi = comp.info.get("dpi")
            assert dpi is not None
            assert round(dpi[0]) == 300 and round(dpi[1]) == 300

        # 5) Validate 600px thumbnail for iPad share station
        thumb_res = client.get(f"/api/sessions/{session_id}/thumb")
        assert thumb_res.status_code == 200
        with Image.open(io.BytesIO(thumb_res.content)) as thumb:
            assert thumb.size[0] == 600
            assert thumb.size[1] == 900

        # 5b) Validate animated Boomerang GIF (ping-pong loop of 4 shots = 6 frames)
        assert fin_body["gif_url"] == f"/api/sessions/{session_id}/gif"
        gif_res = client.get(f"/api/sessions/{session_id}/gif")
        assert gif_res.status_code == 200
        assert gif_res.headers["content-type"] == "image/gif"
        with Image.open(io.BytesIO(gif_res.content)) as anim:
            assert anim.format == "GIF"
            assert getattr(anim, "is_animated", False) is True
            assert getattr(anim, "n_frames", 1) == 6

        # 6) Validate offline mobile download page (includes both 300 DPI JPEG & Boomerang GIF)
        dl_res = client.get(f"/download/{session_id}")
        assert dl_res.status_code == 200
        assert f"/api/sessions/{session_id}/image?download=1" in dl_res.text
        assert f"/api/sessions/{session_id}/gif?download=1" in dl_res.text
        assert "http://cdn" not in dl_res.text and "https://cdn" not in dl_res.text


def test_print_queue_complete_fail_retry_and_shares(tmp_path: Path) -> None:
    mock_printer = MockPrinterProvider(print_delay_seconds=0.05, initial_media_remaining=100)
    app = create_app(settings=_make_settings(tmp_path), printer=mock_printer)

    with TestClient(app) as client:
        # Prepare a ready 4x6_single session
        session_id = client.post("/api/sessions/start", json={"template_id": "4x6_single"}).json()["id"]
        client.post(f"/api/sessions/{session_id}/capture")
        fin = client.post(f"/api/sessions/{session_id}/finalize")
        assert fin.status_code == 200

        # 1) Normal print job succeeds and decrements media_remaining
        job1 = client.post("/api/print-jobs", json={"session_id": session_id, "copies": 2}).json()
        assert job1["printer_profile"] == "4x6"
        completed = _wait_for_print_status(client, job1["id"], "completed")
        assert completed["attempts"] == 1
        assert mock_printer.get_status().media_remaining == 98

        # 2) Simulated failure -> retry -> succeeds
        mock_printer.fail_next_print = True
        job2 = client.post("/api/print-jobs", json={"session_id": session_id, "copies": 1}).json()
        failed = _wait_for_print_status(client, job2["id"], "failed")
        assert "paper jam" in (failed["error_message"] or "")

        retry_res = client.post(f"/api/print-jobs/{job2['id']}/retry")
        assert retry_res.status_code == 200
        retried_done = _wait_for_print_status(client, job2["id"], "completed")
        assert retried_done["attempts"] == 2
        assert mock_printer.get_status().media_remaining == 97

        # 3) Offline share queue (email & whatsapp)
        s1 = client.post(
            "/api/shares",
            json={"session_id": session_id, "channel": "email", "recipient": "bride@example.com"},
        )
        assert s1.status_code == 200
        assert s1.json()["status"] == "pending"

        s2 = client.post(
            "/api/shares",
            json={"session_id": session_id, "channel": "whatsapp", "recipient": "+60123456789"},
        )
        assert s2.status_code == 200
        shares = client.get("/api/shares").json()
        assert len(shares) == 2


def test_event_creation_update_and_activation(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        created = client.post(
            "/api/events",
            json={
                "name": "KLCC Gala Night 2026",
                "active_template_id": "4x6_single",
                "countdown_seconds": 5,
                "max_copies": 3,
                "activate": True,
            },
        )
        assert created.status_code == 200
        event_id = created.json()["id"]

        health = client.get("/api/health").json()
        assert health["active_event"]["id"] == event_id
        assert health["active_template"]["id"] == "4x6_single"

        patched = client.patch(
            f"/api/events/{event_id}",
            json={"active_template_id": "2x6_strip4"},
        )
        assert patched.status_code == 200
        assert patched.json()["active_template_id"] == "2x6_strip4"

        reactivated = client.post("/api/events/evt_default/activate")
        assert reactivated.status_code == 200
        assert client.get("/api/health").json()["active_event"]["id"] == "evt_default"


def test_png_overlay_upload_compositing_and_zip_export(tmp_path: Path) -> None:
    import zipfile

    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        # Reject non-PNG file
        bad_res = client.post(
            "/api/events/evt_default/overlay",
            files={"file": ("bad.txt", b"not-a-png", "text/plain")},
        )
        assert bad_res.status_code == 400

        # Build a transparent 1800x1200 RGBA PNG with a solid crimson marker bar at top-left
        ov = Image.new("RGBA", (1800, 1200), (0, 0, 0, 0))
        for x in range(0, 40):
            for y in range(0, 40):
                ov.putpixel((x, y), (220, 20, 60, 255))
        ov_buf = io.BytesIO()
        ov.save(ov_buf, format="PNG")
        ov.close()

        up_res = client.post(
            "/api/events/evt_default/overlay",
            files={"file": ("wedding_frame.png", ov_buf.getvalue(), "image/png")},
        )
        assert up_res.status_code == 200
        assert up_res.json()["overlay_url"] == "/api/events/evt_default/overlay"

        get_ov = client.get("/api/events/evt_default/overlay")
        assert get_ov.status_code == 200
        assert get_ov.headers["content-type"] == "image/png"

        # Capture a 4x6_single session and verify the crimson overlay pixel is composited onto 300 DPI output
        sid = client.post("/api/sessions/start", json={"template_id": "4x6_single"}).json()["id"]
        client.post(f"/api/sessions/{sid}/capture")
        fin = client.post(f"/api/sessions/{sid}/finalize")
        assert fin.status_code == 200

        comp_bytes = client.get(f"/api/sessions/{sid}/image").content
        with Image.open(io.BytesIO(comp_bytes)) as comp:
            r, g, b = comp.getpixel((10, 10))
            assert r > 180 and g < 60 and b < 90

        # Add a guest share so shares.csv is populated
        client.post(
            "/api/shares",
            json={"session_id": sid, "channel": "email", "recipient": "vip@example.com"},
        )

        # Export event ZIP archive with raw shots
        zip_res = client.get("/api/events/evt_default/export.zip?include_raw=true")
        assert zip_res.status_code == 200
        assert zip_res.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
            names = zf.namelist()
            assert any(n.startswith("composites/") and sid in n for n in names)
            assert any(n.startswith("gifs/") and sid in n for n in names)
            assert any(n.startswith(f"raw/{sid}/raw_01.jpg") for n in names)
            assert "shares.csv" in names
            csv_text = zf.read("shares.csv").decode("utf-8-sig")
            assert "vip@example.com" in csv_text

        # Delete overlay
        del_res = client.delete("/api/events/evt_default/overlay")
        assert del_res.status_code == 200
        assert del_res.json()["overlay_url"] is None


def test_share_queue_smtp_flush_and_retry(tmp_path: Path) -> None:
    sent_records: list[tuple[str, str, str]] = []
    state = {"should_fail": True}

    def fake_email_sender(recipient: str, event_name: str, session_id: str, image_path: Path) -> None:
        assert image_path.exists()
        if state["should_fail"]:
            state["should_fail"] = False
            raise RuntimeError("Simulated temporary network outage")
        sent_records.append((recipient, event_name, session_id))

    app = create_app(
        settings=_make_settings(tmp_path),
        email_sender=fake_email_sender,
    )
    with TestClient(app) as client:
        assert client.get("/api/health").json()["smtp_configured"] is True

        sid = client.post("/api/sessions/start", json={"template_id": "4x6_single"}).json()["id"]
        client.post(f"/api/sessions/{sid}/capture")
        client.post(f"/api/sessions/{sid}/finalize")

        share = client.post(
            "/api/shares",
            json={"session_id": sid, "channel": "email", "recipient": "guest@example.com"},
        ).json()
        share_id = share["id"]

        # Wait briefly or explicitly flush; first attempt fails due to simulated outage
        client.post("/api/shares/flush")
        shares = client.get("/api/shares").json()
        target = next(s for s in shares if s["id"] == share_id)
        assert target["status"] == "failed"
        assert "outage" in (target["error_message"] or "")

        # Retry -> flush -> succeeds
        retry_res = client.post(f"/api/shares/{share_id}/retry")
        assert retry_res.status_code == 200
        flush_res = client.post("/api/shares/flush")
        assert flush_res.status_code == 200

        shares_after = client.get("/api/shares").json()
        target_after = next(s for s in shares_after if s["id"] == share_id)
        assert target_after["status"] == "sent"
        assert len(sent_records) == 1
        assert sent_records[0][0] == "guest@example.com"


def test_setup_wizard_custom_album_dir_auto_print_and_preflight(tmp_path: Path) -> None:
    custom_album = tmp_path / "Wedding_Albums" / "2026-12-20_Julian_Eleanor"
    mock_printer = MockPrinterProvider(print_delay_seconds=0.05, initial_media_remaining=500)
    app = create_app(settings=_make_settings(tmp_path), printer=mock_printer)

    with TestClient(app) as client:
        # 1) Path check endpoint
        chk = client.post("/api/system/check-path", json={"path": str(custom_album)})
        assert chk.status_code == 200
        chk_body = chk.json()
        assert chk_body["writable"] is True
        assert chk_body["free_gb"] > 0

        # 2) Create event with date, monogram, custom album_dir, auto_print_copies=1
        ev = client.post(
            "/api/events",
            json={
                "name": "Julian & Eleanor Wedding Gala",
                "event_date": "2026-12-20",
                "monogram": "J&E",
                "album_dir": str(custom_album),
                "active_template_id": "4x6_single",
                "countdown_seconds": 3,
                "max_copies": 4,
                "auto_print_copies": 1,
                "auto_reset_seconds": 15,
                "activate": True,
            },
        )
        assert ev.status_code == 200
        ev_body = ev.json()
        assert ev_body["monogram"] == "J&E"
        assert ev_body["event_date"] == "2026-12-20"
        assert ev_body["effective_album_dir"] == str(custom_album)

        # 3) Capture & finalize -> files land inside custom_album AND auto-print executes
        sid = client.post("/api/sessions/start").json()["id"]
        client.post(f"/api/sessions/{sid}/capture")
        fin = client.post(f"/api/sessions/{sid}/finalize")
        assert fin.status_code == 200
        fin_body = fin.json()
        assert fin_body["auto_print_job"] is not None
        assert (custom_album / sid / "raw_01.jpg").exists()
        assert (custom_album / sid / "composite_300dpi.jpg").exists()
        assert (custom_album / sid / "thumb_600px.jpg").exists()

        _wait_for_print_status(client, fin_body["auto_print_job"]["id"], "completed")
        assert mock_printer.get_status().media_remaining == 499

        # 4) Pre-flight hardware test-shot & test-print
        ts = client.post("/api/hardware/test-shot")
        assert ts.status_code == 200 and ts.json()["ok"] is True
        ts_img = client.get("/api/hardware/test-shot/image")
        assert ts_img.status_code == 200 and ts_img.headers["content-type"] == "image/jpeg"

        tp = client.post("/api/hardware/test-print")
        assert tp.status_code == 200 and tp.json()["ok"] is True
        assert mock_printer.get_status().media_remaining == 498


def test_36_luxury_frame_styles_and_multi_size_preview(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        catalog = client.get("/api/frame-styles").json()
        assert catalog["total"] == 36
        assert len(catalog["styles"]) == 36
        assert len(catalog["collections"]) == 6
        assert len(catalog["filters"]) == 5

        # Render live preview across multiple luxury styles, sizes & all 5 offline photo filters
        combos = [
            ("vogue_obsidian_gold", "4x6_portrait", "Julian & Eleanor", "2026-12-20", "J&E", "natural"),
            ("deco_gatsby_noir", "2x6_strip4", "Jason & Amy 婚礼晚宴", "2026-12-25", "J&A", "warm_candle"),
            ("oriental_crimson_gold", "4x6_grid4", "林先生 & 陈小姐喜宴", "2026-12-31", "L&C", "soft_bright"),
            ("botanical_olive_ivory", "4x6_single", "Chloe & Alex", "2026-12-18", "C&A", "vintage_film"),
            ("film_leica_bw", "4x6_grid3", "KLCC Gala", "2026-12-14", "KL", "vogue_bw"),
        ]
        for style_id, tpl_id, name, date_str, mono, flt in combos:
            res = client.get(
                "/api/frames/preview",
                params={
                    "frame_style_id": style_id,
                    "template_id": tpl_id,
                    "name": name,
                    "date": date_str,
                    "monogram": mono,
                    "photo_filter": flt,
                },
            )
            assert res.status_code == 200
            assert res.headers["content-type"] == "image/jpeg"
            with Image.open(io.BytesIO(res.content)) as img:
                assert img.width > 100 and img.height > 100

        # Verify ui_theme & photo_filter persistence on event
        upd = client.patch(
            "/api/events/evt_default",
            json={"ui_theme": "ivory_gold", "photo_filter": "soft_bright"},
        )
        assert upd.status_code == 200
        assert upd.json()["ui_theme"] == "ivory_gold"
        assert upd.json()["photo_filter"] == "soft_bright"


def test_guest_signature_overlay_on_300dpi_composite(tmp_path: Path) -> None:
    import base64

    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        sid = client.post("/api/sessions/start", json={"template_id": "4x6_single"}).json()["id"]
        client.post(f"/api/sessions/{sid}/capture")
        fin = client.post(f"/api/sessions/{sid}/finalize")
        assert fin.status_code == 200

        # Draw a bright gold signature stroke at pixel (200, 200) on transparent RGBA PNG
        sig = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
        for x in range(80, 140):
            for y in range(80, 140):
                sig.putpixel((x, y), (245, 210, 80, 255))
        buf = io.BytesIO()
        sig.save(buf, format="PNG")
        sig.close()
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        res = client.post(
            f"/api/sessions/{sid}/signature",
            json={"png_data_url": f"data:image/png;base64,{b64}"},
        )
        assert res.status_code == 200

        # Verify 300 DPI composite has the gold signature baked in and retains 300 DPI
        comp_bytes = client.get(f"/api/sessions/{sid}/image").content
        with Image.open(io.BytesIO(comp_bytes)) as comp:
            assert comp.size == (1800, 1200)
            dpi = comp.info.get("dpi")
            assert dpi is not None and round(dpi[0]) == 300
            r, g, b = comp.getpixel((220, 220))
            assert r > 200 and g > 170 and b < 120


def test_event_bgm_upload_stream_delete_and_slideshow_interval(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        # Reject unsupported extension
        bad = client.post(
            "/api/events/evt_default/bgm",
            files={"file": ("notes.txt", b"not audio", "text/plain")},
        )
        assert bad.status_code == 400

        # Upload a valid MP3 payload
        fake_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 64
        up = client.post(
            "/api/events/evt_default/bgm",
            files={"file": ("wedding_waltz.mp3", fake_mp3, "audio/mpeg")},
        )
        assert up.status_code == 200
        ev = up.json()
        assert ev["bgm_url"] == "/api/events/evt_default/bgm"
        assert ev["bgm_filename"] == "evt_default_bgm.mp3"

        # Stream the uploaded BGM
        stream = client.get("/api/events/evt_default/bgm")
        assert stream.status_code == 200
        assert stream.headers["content-type"].startswith("audio/")
        assert stream.content == fake_mp3

        # Update slideshow interval
        upd = client.patch(
            "/api/events/evt_default",
            json={"slideshow_interval_seconds": 10},
        )
        assert upd.status_code == 200
        assert upd.json()["slideshow_interval_seconds"] == 10

        # Delete BGM
        removed = client.delete("/api/events/evt_default/bgm")
        assert removed.status_code == 200
        assert removed.json()["bgm_url"] is None
        assert client.get("/api/events/evt_default/bgm").status_code == 404


def test_analytics_summary_and_csv_report(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        # Capture 2 sessions, print 2 copies on the first, and add 1 email share
        s1 = client.post("/api/sessions/start", json={"template_id": "4x6_single"}).json()["id"]
        client.post(f"/api/sessions/{s1}/capture")
        client.post(f"/api/sessions/{s1}/finalize")

        s2 = client.post("/api/sessions/start", json={"template_id": "4x6_grid3"}).json()["id"]
        for _ in range(3):
            client.post(f"/api/sessions/{s2}/capture")
        client.post(f"/api/sessions/{s2}/finalize")

        job = client.post("/api/print-jobs", json={"session_id": s1, "copies": 2}).json()
        # Wait briefly for mock printer to complete
        deadline = time.time() + 4.0
        while time.time() < deadline:
            jobs = client.get("/api/print-jobs").json()
            cur = next((j for j in jobs if j["id"] == job["id"]), None)
            if cur and cur["status"] == "completed":
                break
            time.sleep(0.05)

        client.post(
            "/api/shares",
            json={"session_id": s1, "channel": "email", "recipient": "vip@wedding.local"},
        )

        res = client.get("/api/analytics/summary")
        assert res.status_code == 200
        data = res.json()
        assert data["kpis"]["total_sessions"] == 2
        assert data["kpis"]["gif_sessions"] >= 1
        assert data["kpis"]["total_printed_copies"] == 2
        assert data["kpis"]["share_total"] == 1
        assert data["kpis"]["unique_recipients"] == 1
        assert len(data["template_breakdown"]) == 2
        assert len(data["hourly_activity"]) >= 1

        csv_res = client.get("/api/analytics/report.csv")
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]
        text = csv_res.content.decode("utf-8-sig")
        assert "Total Photo Sessions,2" in text
        assert "Total Printed Copies,2" in text


def test_portrait_dual_typography_and_unlimited_copies(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        # 1) Verify 4x6_portrait_dual is present in templates
        tpls = {t["id"]: t for t in client.get("/api/templates").json()}
        assert "4x6_portrait_dual" in tpls
        assert tpls["4x6_portrait_dual"]["shot_count"] == 2
        assert tpls["4x6_portrait_dual"]["canvas_width"] == 1200
        assert tpls["4x6_portrait_dual"]["canvas_height"] == 1800

        # 2) Verify /api/frame-styles exposes 6 title_styles & 5 title_fonts
        fs = client.get("/api/frame-styles").json()
        assert len(fs["title_styles"]) == 6
        assert len(fs["title_fonts"]) == 5

        # 3) Render live previews across Wedding / Event / Party styles with custom font & enlarged scale
        for ts, tf, sc in [
            ("wedding_romantic", "script_wedding", 140),
            ("event_corporate", "sans_modern", 125),
            ("party_celebration", "display_bold", 150),
            ("party_retro", "editorial_cjk", 130),
        ]:
            prev = client.get(
                "/api/frames/preview",
                params={
                    "frame_style_id": "gatsby_art_deco",
                    "template_id": "4x6_portrait_dual",
                    "name": "Alvis & Belle Gala",
                    "date": "2026-12-20",
                    "title_style": ts,
                    "title_font": tf,
                    "title_scale": sc,
                },
            )
            assert prev.status_code == 200
            assert prev.headers["content-type"] == "image/jpeg"

        # 4) Persist unlimited max_copies=0 and submit 25 copies print job
        upd = client.patch(
            "/api/events/evt_default",
            json={
                "active_template_id": "4x6_portrait_dual",
                "title_style": "party_celebration",
                "title_font": "display_bold",
                "title_scale": 145,
                "max_copies": 0,
            },
        )
        assert upd.status_code == 200
        ev = upd.json()
        assert ev["max_copies"] == 0
        assert ev["title_style"] == "party_celebration"
        assert ev["title_scale"] == 145

        sid = client.post("/api/sessions/start", json={"template_id": "4x6_portrait_dual"}).json()["id"]
        client.post(f"/api/sessions/{sid}/capture")
        client.post(f"/api/sessions/{sid}/capture")
        fin = client.post(f"/api/sessions/{sid}/finalize")
        assert fin.status_code == 200

        pj = client.post("/api/print-jobs", json={"session_id": sid, "copies": 25})
        assert pj.status_code == 200
        assert pj.json()["copies"] == 25


def test_custom_drag_template_crud_and_300dpi_render(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    with TestClient(app) as client:
        # Built-in template cannot be deleted
        del_builtin = client.delete("/api/templates/4x6_single")
        assert del_builtin.status_code == 400

        # Create a custom 2-slot asymmetric 4x6 template
        res = client.post(
            "/api/templates",
            json={
                "name": "VIP 双图自定义版",
                "paper_size": "4x6",
                "canvas_width": 1800,
                "canvas_height": 1200,
                "slots": [
                    {"x": 90, "y": 90, "w": 800, "h": 900, "shot_index": 0},
                    {"x": 920, "y": 90, "w": 790, "h": 900, "shot_index": 1},
                ],
            },
        )
        assert res.status_code == 200
        tpl = res.json()
        assert tpl["is_builtin"] is False
        assert tpl["shot_count"] == 2
        assert tpl["layout_type"] == "custom"
        custom_id = tpl["id"]

        # Preview custom template at 300 DPI pipeline
        prev = client.get(
            "/api/frames/preview",
            params={"template_id": custom_id, "frame_style_id": "vogue_obsidian_gold"},
        )
        assert prev.status_code == 200
        assert prev.headers["content-type"] == "image/jpeg"

        # Delete custom template cleanly
        deleted = client.delete(f"/api/templates/{custom_id}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True





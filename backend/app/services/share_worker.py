"""Offline-first share queue worker for automatic SMTP email delivery when online."""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

from app.config import Settings
from app.database import Database
from app.services.ws_hub import WebSocketHub
from app.utils import utc_now_iso

EmailSenderFn = Callable[[str, str, str, Path], None]


def build_smtp_email_sender(settings: Settings) -> EmailSenderFn | None:
    """Create a standard-library SMTP email sender when ALPHABOOTH_SMTP_HOST is configured."""
    if not settings.smtp_configured:
        return None

    def _send_email(recipient: str, event_name: str, session_id: str, image_path: Path) -> None:
        if not image_path.exists():
            raise FileNotFoundError(f"Composite image missing: {image_path}")

        msg = EmailMessage()
        sender_addr = settings.smtp_from or settings.smtp_user or "noreply@alphabooth.local"
        msg["From"] = sender_addr
        msg["To"] = recipient
        msg["Subject"] = f"{event_name} — Your AlphaBooth Photo"
        msg.set_content(
            f"感谢参与 {event_name}！\n\n"
            f"附件为您的 AlphaBooth 300 DPI 高清成片（场次编号：{session_id}）。\n"
        )
        msg.add_attachment(
            image_path.read_bytes(),
            maintype="image",
            subtype="jpeg",
            filename=f"alphabooth_{session_id}.jpg",
        )

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)

    return _send_email


class ShareQueueWorker:
    """Flushes pending email items in SQLite share_queue when SMTP is configured and reachable."""

    def __init__(
        self,
        db: Database,
        settings: Settings,
        ws_hub: WebSocketHub,
        email_sender: EmailSenderFn | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._ws_hub = ws_hub
        self._email_sender = (
            email_sender if email_sender is not None else build_smtp_email_sender(settings)
        )
        self._wake_event = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._flush_lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    @property
    def is_email_enabled(self) -> bool:
        return self._email_sender is not None

    def notify(self) -> None:
        self._wake_event.set()

    async def start(self) -> None:
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="alphabooth-share-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def flush_pending(self) -> dict[str, int]:
        """Attempt to send all pending email shares once. Never raises on offline/SMTP failure."""
        if self._email_sender is None:
            return {"processed": 0, "sent": 0, "failed": 0}

        async with self._flush_lock:
            return await self._flush_pending_locked()

    async def _flush_pending_locked(self) -> dict[str, int]:
        if self._email_sender is None:
            return {"processed": 0, "sent": 0, "failed": 0}

        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT sq.*, s.composite_path, e.name AS event_name
                FROM share_queue sq
                JOIN sessions s ON s.id = sq.session_id
                JOIN events e ON e.id = s.event_id
                WHERE sq.status = 'pending' AND sq.channel = 'email'
                ORDER BY sq.created_at ASC
                LIMIT 50
                """
            ).fetchall()

        processed = 0
        sent = 0
        failed = 0

        for row in rows:
            processed += 1
            share_id = str(row["id"])
            recipient = str(row["recipient"])
            session_id = str(row["session_id"])
            event_name = str(row["event_name"])
            composite_path = row["composite_path"]

            try:
                if not composite_path:
                    raise FileNotFoundError("Session composite image not found")
                await asyncio.to_thread(
                    self._email_sender,
                    recipient,
                    event_name,
                    session_id,
                    Path(str(composite_path)),
                )
                updated = self._mark_share(share_id, "sent", None)
                sent += 1
            except Exception as exc:
                updated = self._mark_share(share_id, "failed", str(exc))
                failed += 1

            if updated is not None:
                await self._ws_hub.broadcast("share_updated", updated)

        return {"processed": processed, "sent": sent, "failed": failed}

    def _mark_share(
        self,
        share_id: str,
        status: str,
        error_message: str | None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self._db.connect() as conn:
            conn.execute(
                """
                UPDATE share_queue
                SET status = ?, error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, error_message, now, share_id),
            )
            row = conn.execute("SELECT * FROM share_queue WHERE id = ?", (share_id,)).fetchone()
            return dict(row) if row else None

    async def _run_loop(self) -> None:
        poll_interval = max(1.0, self._settings.share_poll_interval_seconds)
        while not self._stop_event.is_set():
            if self._email_sender is not None:
                await self.flush_pending()
            self._wake_event.clear()
            try:
                await asyncio.wait_for(self._wake_event.wait(), timeout=poll_interval)
            except asyncio.TimeoutError:
                pass

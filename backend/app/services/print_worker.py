"""Persistent SQLite-backed print queue background worker."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from app.database import Database
from app.hardware.base import PrinterProvider
from app.services.ws_hub import WebSocketHub
from app.utils import utc_now_iso


class PrintQueueWorker:
    """Serial background consumer for SQLite print_jobs table."""

    def __init__(
        self,
        db: Database,
        printer: PrinterProvider,
        ws_hub: WebSocketHub,
        poll_interval_seconds: float = 0.4,
    ) -> None:
        self._db = db
        self._printer = printer
        self._ws_hub = ws_hub
        self._poll_interval = poll_interval_seconds
        self._wake_event = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def notify(self) -> None:
        """Wake worker immediately when a job is queued or retried."""
        self._wake_event.set()

    async def start(self) -> None:
        """Recover interrupted jobs and launch background loop."""
        self._recover_interrupted_jobs()
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="alphabooth-print-worker")

    async def stop(self) -> None:
        """Gracefully stop background loop."""
        self._stop_event.set()
        self._wake_event.set()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def _recover_interrupted_jobs(self) -> None:
        now = utc_now_iso()
        with self._db.connect() as conn:
            conn.execute(
                """
                UPDATE print_jobs
                SET status = 'queued', updated_at = ?
                WHERE status = 'printing'
                """,
                (now,),
            )

    def _claim_next_job(self) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self._db.connect() as conn:
            row = conn.execute(
                """
                SELECT pj.*, s.composite_path
                FROM print_jobs pj
                JOIN sessions s ON s.id = pj.session_id
                WHERE pj.status = 'queued'
                ORDER BY pj.created_at ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None

            job_id = str(row["id"])
            attempts = int(row["attempts"]) + 1
            conn.execute(
                """
                UPDATE print_jobs
                SET status = 'printing',
                    attempts = ?,
                    error_message = NULL,
                    updated_at = ?
                WHERE id = ?
                """,
                (attempts, now, job_id),
            )
            return {
                "id": job_id,
                "session_id": str(row["session_id"]),
                "printer_profile": str(row["printer_profile"]),
                "copies": int(row["copies"]),
                "status": "printing",
                "error_message": None,
                "attempts": attempts,
                "created_at": str(row["created_at"]),
                "updated_at": now,
                "composite_path": row["composite_path"],
            }

    def _update_job_result(
        self,
        job_id: str,
        status: str,
        error_message: str | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self._db.connect() as conn:
            conn.execute(
                """
                UPDATE print_jobs
                SET status = ?, error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, error_message, now, job_id),
            )
            row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            job = self._claim_next_job()
            if job is None:
                self._wake_event.clear()
                try:
                    await asyncio.wait_for(self._wake_event.wait(), timeout=self._poll_interval)
                except asyncio.TimeoutError:
                    pass
                continue

            public_job = {k: v for k, v in job.items() if k != "composite_path"}
            await self._ws_hub.broadcast("print_job_updated", public_job)

            composite_path = job.get("composite_path")
            try:
                if not composite_path:
                    raise FileNotFoundError("Session has no composite image ready for printing")
                await asyncio.to_thread(
                    self._printer.print_image,
                    Path(str(composite_path)),
                    str(job["printer_profile"]),
                    int(job["copies"]),
                )
                updated = self._update_job_result(str(job["id"]), "completed", None)
            except Exception as exc:
                updated = self._update_job_result(str(job["id"]), "failed", str(exc))

            if updated is not None:
                await self._ws_hub.broadcast("print_job_updated", updated)

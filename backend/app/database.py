"""SQLite (WAL mode) persistence layer and builtin seed data."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.utils import utc_now_iso

BUILTIN_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "4x6_single",
        "name": "4×6 横版单张",
        "layout_type": "4x6_single",
        "paper_size": "4x6",
        "shot_count": 1,
        "canvas_width": 1800,
        "canvas_height": 1200,
        "dpi": 300,
        "slots": [
            {"x": 90, "y": 90, "w": 1620, "h": 920, "shot_index": 0},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH  •  ATELIER",
    },
    {
        "id": "4x6_portrait",
        "name": "4×6 竖版杂志封面",
        "layout_type": "4x6_portrait",
        "paper_size": "4x6",
        "shot_count": 1,
        "canvas_width": 1200,
        "canvas_height": 1800,
        "dpi": 300,
        "slots": [
            {"x": 90, "y": 170, "w": 1020, "h": 1350, "shot_index": 0},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH  •  EDITORIAL",
    },
    {
        "id": "4x6_portrait_dual",
        "name": "4×6 竖版上下双图",
        "layout_type": "4x6_portrait_dual",
        "paper_size": "4x6",
        "shot_count": 2,
        "canvas_width": 1200,
        "canvas_height": 1800,
        "dpi": 300,
        "slots": [
            {"x": 90, "y": 90, "w": 1020, "h": 675, "shot_index": 0},
            {"x": 90, "y": 795, "w": 1020, "h": 675, "shot_index": 1},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH  •  DUO",
    },
    {
        "id": "4x6_grid3",
        "name": "4×6 时尚三宫格",
        "layout_type": "4x6_grid3",
        "paper_size": "4x6",
        "shot_count": 3,
        "canvas_width": 1800,
        "canvas_height": 1200,
        "dpi": 300,
        "slots": [
            {"x": 90, "y": 90, "w": 920, "h": 920, "shot_index": 0},
            {"x": 1040, "y": 90, "w": 670, "h": 445, "shot_index": 1},
            {"x": 1040, "y": 565, "w": 670, "h": 445, "shot_index": 2},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH  •  WEDDING",
    },
    {
        "id": "4x6_grid4",
        "name": "4×6 经典四宫格",
        "layout_type": "4x6_grid4",
        "paper_size": "4x6",
        "shot_count": 4,
        "canvas_width": 1800,
        "canvas_height": 1200,
        "dpi": 300,
        "slots": [
            {"x": 90, "y": 90, "w": 795, "h": 445, "shot_index": 0},
            {"x": 915, "y": 90, "w": 795, "h": 445, "shot_index": 1},
            {"x": 90, "y": 565, "w": 795, "h": 445, "shot_index": 2},
            {"x": 915, "y": 565, "w": 795, "h": 445, "shot_index": 3},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH  •  GALLERY",
    },
    {
        "id": "2x6_strip4",
        "name": "2×6 四连拍双联裁切",
        "layout_type": "2x6_strip4",
        "paper_size": "2x6_cut",
        "shot_count": 4,
        "canvas_width": 1200,
        "canvas_height": 1800,
        "dpi": 300,
        "slots": [
            # Left 2x6 strip (0..600)
            {"x": 52, "y": 64, "w": 496, "h": 340, "shot_index": 0},
            {"x": 52, "y": 424, "w": 496, "h": 340, "shot_index": 1},
            {"x": 52, "y": 784, "w": 496, "h": 340, "shot_index": 2},
            {"x": 52, "y": 1144, "w": 496, "h": 340, "shot_index": 3},
            # Right identical 2x6 strip (600..1200) for DNP auto 2-inch cut
            {"x": 652, "y": 64, "w": 496, "h": 340, "shot_index": 0},
            {"x": 652, "y": 424, "w": 496, "h": 340, "shot_index": 1},
            {"x": 652, "y": 784, "w": 496, "h": 340, "shot_index": 2},
            {"x": 652, "y": 1144, "w": 496, "h": 340, "shot_index": 3},
        ],
        "accent_color": "#d6b77b",
        "footer_text": "ALPHABOOTH",
    },
]


class Database:
    """Thin SQLite WAL wrapper for AlphaBooth."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS templates (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    layout_type TEXT NOT NULL,
                    paper_size TEXT NOT NULL,
                    shot_count INTEGER NOT NULL,
                    canvas_width INTEGER NOT NULL,
                    canvas_height INTEGER NOT NULL,
                    dpi INTEGER NOT NULL DEFAULT 300,
                    slots_json TEXT NOT NULL,
                    accent_color TEXT NOT NULL DEFAULT '#d4af37',
                    footer_text TEXT NOT NULL DEFAULT 'ALPHABOOTH',
                    is_builtin INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT NOT NULL UNIQUE,
                    event_date TEXT NOT NULL DEFAULT '',
                    monogram TEXT NOT NULL DEFAULT 'A&B',
                    album_dir TEXT,
                    active_template_id TEXT NOT NULL REFERENCES templates(id),
                    frame_style_id TEXT NOT NULL DEFAULT 'vogue_obsidian_gold',
                    title_style TEXT NOT NULL DEFAULT 'wedding_romantic',
                    title_font TEXT NOT NULL DEFAULT 'serif_luxury',
                    title_scale INTEGER NOT NULL DEFAULT 115,
                    ui_theme TEXT NOT NULL DEFAULT 'obsidian_gold',
                    photo_filter TEXT NOT NULL DEFAULT 'natural',
                    is_active INTEGER NOT NULL DEFAULT 0,
                    countdown_seconds INTEGER NOT NULL DEFAULT 3,
                    max_copies INTEGER NOT NULL DEFAULT 0,
                    auto_print_copies INTEGER NOT NULL DEFAULT 0,
                    auto_reset_seconds INTEGER NOT NULL DEFAULT 30,
                    slideshow_interval_seconds INTEGER NOT NULL DEFAULT 6,
                    overlay_path TEXT,
                    bgm_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL REFERENCES events(id),
                    template_id TEXT NOT NULL REFERENCES templates(id),
                    status TEXT NOT NULL,
                    raw_files_json TEXT NOT NULL DEFAULT '[]',
                    composite_path TEXT,
                    thumb_path TEXT,
                    gif_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_created_at
                    ON sessions(created_at DESC);

                CREATE TABLE IF NOT EXISTS print_jobs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    printer_profile TEXT NOT NULL,
                    copies INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_print_jobs_status_created
                    ON print_jobs(status, created_at ASC);

                CREATE TABLE IF NOT EXISTS share_queue (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    channel TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_share_queue_created
                    ON share_queue(created_at DESC);
                """
            )
            cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(events)").fetchall()
            }
            migrations = [
                ("overlay_path", "ALTER TABLE events ADD COLUMN overlay_path TEXT"),
                ("bgm_path", "ALTER TABLE events ADD COLUMN bgm_path TEXT"),
                ("event_date", "ALTER TABLE events ADD COLUMN event_date TEXT NOT NULL DEFAULT ''"),
                ("monogram", "ALTER TABLE events ADD COLUMN monogram TEXT NOT NULL DEFAULT 'A&B'"),
                ("album_dir", "ALTER TABLE events ADD COLUMN album_dir TEXT"),
                (
                    "frame_style_id",
                    "ALTER TABLE events ADD COLUMN frame_style_id TEXT NOT NULL DEFAULT 'vogue_obsidian_gold'",
                ),
                (
                    "title_style",
                    "ALTER TABLE events ADD COLUMN title_style TEXT NOT NULL DEFAULT 'wedding_romantic'",
                ),
                (
                    "title_font",
                    "ALTER TABLE events ADD COLUMN title_font TEXT NOT NULL DEFAULT 'serif_luxury'",
                ),
                (
                    "title_scale",
                    "ALTER TABLE events ADD COLUMN title_scale INTEGER NOT NULL DEFAULT 115",
                ),
                (
                    "ui_theme",
                    "ALTER TABLE events ADD COLUMN ui_theme TEXT NOT NULL DEFAULT 'obsidian_gold'",
                ),
                (
                    "photo_filter",
                    "ALTER TABLE events ADD COLUMN photo_filter TEXT NOT NULL DEFAULT 'natural'",
                ),
                (
                    "auto_print_copies",
                    "ALTER TABLE events ADD COLUMN auto_print_copies INTEGER NOT NULL DEFAULT 0",
                ),
                (
                    "auto_reset_seconds",
                    "ALTER TABLE events ADD COLUMN auto_reset_seconds INTEGER NOT NULL DEFAULT 30",
                ),
                (
                    "slideshow_interval_seconds",
                    "ALTER TABLE events ADD COLUMN slideshow_interval_seconds INTEGER NOT NULL DEFAULT 6",
                ),
            ]
            for col_name, ddl in migrations:
                if col_name not in cols:
                    conn.execute(ddl)

            sess_cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if "gif_path" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN gif_path TEXT")

    def _seed_defaults(self) -> None:
        now = utc_now_iso()
        today_str = now[:10]
        with self.connect() as conn:
            for tpl in BUILTIN_TEMPLATES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO templates (
                        id, name, layout_type, paper_size, shot_count,
                        canvas_width, canvas_height, dpi, slots_json,
                        accent_color, footer_text, is_builtin, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        tpl["id"],
                        tpl["name"],
                        tpl["layout_type"],
                        tpl["paper_size"],
                        tpl["shot_count"],
                        tpl["canvas_width"],
                        tpl["canvas_height"],
                        tpl["dpi"],
                        json.dumps(tpl["slots"]),
                        tpl["accent_color"],
                        tpl["footer_text"],
                        now,
                    ),
                )

            existing_events = conn.execute("SELECT COUNT(*) AS cnt FROM events").fetchone()
            if existing_events and existing_events["cnt"] == 0:
                conn.execute(
                    """
                    INSERT INTO events (
                        id, name, slug, event_date, monogram, album_dir,
                        active_template_id, frame_style_id, is_active, countdown_seconds,
                        max_copies, auto_print_copies, auto_reset_seconds, created_at
                    ) VALUES (?, ?, ?, ?, ?, NULL, ?, 'vogue_obsidian_gold', 1, 3, 4, 0, 30, ?)
                    """,
                    (
                        "evt_default",
                        "AlphaBooth 婚礼与活动演示",
                        "default-event",
                        today_str,
                        "A&B",
                        "4x6_grid3",
                        now,
                    ),
                )

    def get_journal_mode(self) -> str:
        with self.connect() as conn:
            row = conn.execute("PRAGMA journal_mode;").fetchone()
            return str(row[0]).lower() if row else "unknown"

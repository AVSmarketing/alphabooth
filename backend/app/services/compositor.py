"""Memory-friendly 300 DPI Pillow compositor for AlphaBooth templates."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from app.utils import atomic_write_bytes


def _hex_to_rgb(color_hex: str) -> tuple[int, int, int]:
    cleaned = color_hex.lstrip("#")
    if len(cleaned) != 6:
        return (212, 175, 55)
    try:
        return (
            int(cleaned[0:2], 16),
            int(cleaned[2:4], 16),
            int(cleaned[4:6], 16),
        )
    except ValueError:
        return (212, 175, 55)


def compose_session_images(
    raw_paths: list[Path],
    template: dict[str, Any],
    output_dir: Path,
    event_name: str = "ALPHABOOTH",
    overlay_path: Path | None = None,
) -> tuple[Path, Path]:
    """Compose 300 DPI print image and 600px lightweight iPad thumbnail atomically.

    Opens each raw image inside a context manager to keep peak RAM low on 8GB hosts.
    If overlay_path points to a valid PNG file, it is alpha-composited on top of the canvas.
    """
    if not raw_paths:
        raise ValueError("Cannot compose session without raw captured images")

    canvas_w = int(template["canvas_width"])
    canvas_h = int(template["canvas_height"])
    dpi = int(template.get("dpi", 300))
    slots = (
        json.loads(template["slots_json"])
        if isinstance(template.get("slots_json"), str)
        else template.get("slots", [])
    )
    accent_rgb = _hex_to_rgb(str(template.get("accent_color", "#d4af37")))
    footer_text = str(template.get("footer_text") or event_name).strip()
    has_overlay = bool(overlay_path and overlay_path.exists())

    canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    try:
        draw = ImageDraw.Draw(canvas)

        for slot in slots:
            shot_idx = int(slot.get("shot_index", 0))
            source_path = raw_paths[shot_idx % len(raw_paths)]
            x = int(slot["x"])
            y = int(slot["y"])
            w = int(slot["w"])
            h = int(slot["h"])

            with Image.open(source_path) as src:
                rgb_src = src.convert("RGB")
                fitted = ImageOps.fit(
                    rgb_src,
                    (w, h),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                canvas.paste(fitted, (x, y))
                fitted.close()
                rgb_src.close()

            if not has_overlay:
                # Crisp accent border around each photo slot when no custom overlay is used
                draw.rectangle((x, y, x + w, y + h), outline=accent_rgb, width=3)

        # Render default template footer branding only when no custom PNG overlay is active
        if not has_overlay:
            layout_type = str(template.get("layout_type", ""))
            if layout_type == "2x6_strip4":
                for strip_offset in (0, canvas_w // 2):
                    draw.line(
                        [
                            (strip_offset + 50, canvas_h - 240),
                            (strip_offset + (canvas_w // 2) - 50, canvas_h - 240),
                        ],
                        fill=accent_rgb,
                        width=4,
                    )
                    draw.text(
                        (strip_offset + 60, canvas_h - 200),
                        footer_text[:28],
                        fill=(30, 30, 35),
                    )
                    draw.text(
                        (strip_offset + 60, canvas_h - 150),
                        "2x6 PHOTO STRIP  •  300 DPI",
                        fill=(110, 110, 120),
                    )
            else:
                draw.line(
                    [(60, canvas_h - 120), (canvas_w - 60, canvas_h - 120)],
                    fill=accent_rgb,
                    width=4,
                )
                draw.text(
                    (60, canvas_h - 90),
                    footer_text[:64],
                    fill=(30, 30, 35),
                )
                draw.text(
                    (canvas_w - 320, canvas_h - 90),
                    "ALPHABOOTH 300 DPI",
                    fill=(120, 120, 130),
                )
        elif overlay_path is not None:
            with Image.open(overlay_path) as ov_src:
                ov_rgba = ov_src.convert("RGBA")
                if ov_rgba.size != (canvas_w, canvas_h):
                    resized_ov = ov_rgba.resize((canvas_w, canvas_h), Image.Resampling.LANCZOS)
                    ov_rgba.close()
                    ov_rgba = resized_ov
                base_rgba = canvas.convert("RGBA")
                blended = Image.alpha_composite(base_rgba, ov_rgba)
                rgb_blended = blended.convert("RGB")
                canvas.paste(rgb_blended)
                rgb_blended.close()
                blended.close()
                base_rgba.close()
                ov_rgba.close()

        # 1) Save 300 DPI composite atomically
        composite_path = output_dir / "composite_300dpi.jpg"
        comp_buf = io.BytesIO()
        canvas.save(
            comp_buf,
            format="JPEG",
            quality=95,
            dpi=(dpi, dpi),
            subsampling=0,
        )
        atomic_write_bytes(composite_path, comp_buf.getvalue())
        comp_buf.close()

        # 2) Save 600px lightweight iPad thumbnail atomically
        thumb_path = output_dir / "thumb_600px.jpg"
        thumb_w = 600
        thumb_h = max(1, int(round(canvas_h * (thumb_w / float(canvas_w)))))
        thumb_img = canvas.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        try:
            thumb_buf = io.BytesIO()
            thumb_img.save(thumb_buf, format="JPEG", quality=82, optimize=True)
            atomic_write_bytes(thumb_path, thumb_buf.getvalue())
            thumb_buf.close()
        finally:
            thumb_img.close()

        return composite_path, thumb_path
    finally:
        canvas.close()

"""Memory-friendly 300 DPI Luxury Frame & Pillow Compositor Engine.

Renders 36 parametric luxury wedding/gala frame styles across all 5 print sizes
with razor-sharp TrueType serif/CJK typography for Couple Names, Event Date,
and Monogram — 100% offline.
"""

from __future__ import annotations

import io
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from app.services.frame_styles import FrameStylePreset, get_frame_style
from app.utils import atomic_write_bytes

_SERIF_FONT_CANDIDATES = [
    # Windows
    "C:/Windows/Fonts/georgia.ttf",
    "C:/Windows/Fonts/times.ttf",
    "C:/Windows/Fonts/pala.ttf",
    # Linux
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerifBoldItalic.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
]

_CJK_FONT_CANDIDATES = [
    # Windows
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simsun.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]

_SANS_FONT_CANDIDATES = [
    # Windows
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


@lru_cache(maxsize=64)
def _load_font(size: int, style: str = "serif", needs_cjk: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[str] = []
    if needs_cjk:
        candidates.extend(_CJK_FONT_CANDIDATES)
    if style == "serif":
        candidates.extend(_SERIF_FONT_CANDIDATES)
    else:
        candidates.extend(_SANS_FONT_CANDIDATES)
    candidates.extend(_SANS_FONT_CANDIDATES)

    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _hex_to_rgb(color_hex: str) -> tuple[int, int, int]:
    cleaned = color_hex.lstrip("#")
    if len(cleaned) != 6:
        return (214, 183, 123)
    try:
        return (
            int(cleaned[0:2], 16),
            int(cleaned[2:4], 16),
            int(cleaned[4:6], 16),
        )
    except ValueError:
        return (214, 183, 123)


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    cx: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
) -> None:
    if not text:
        return
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text((cx - tw // 2, y), text, font=font, fill=fill)


def _draw_ornament_border(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    accent: tuple[int, int, int],
    ornament_style: str,
) -> None:
    """Draw procedural 300 DPI luxury ornaments for a panel region (full sheet or 2x6 strip)."""
    w = x1 - x0
    h = y1 - y0
    pad = max(16, min(w, h) // 36)

    if ornament_style == "double_hairline":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=3)
        draw.rectangle(
            (x0 + pad + 10, y0 + pad + 10, x1 - pad - 10, y1 - pad - 10),
            outline=accent,
            width=1,
        )
    elif ornament_style == "art_deco_corners":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
        c_len = max(36, min(w, h) // 12)
        step = max(10, c_len // 4)
        for sx, dx in ((x0 + pad, 1), (x1 - pad, -1)):
            for sy, dy in ((y0 + pad, 1), (y1 - pad, -1)):
                # Stepped 1920s Gatsby corner brackets
                draw.line([(sx, sy + dy * c_len), (sx + dx * step, sy + dy * c_len)], fill=accent, width=3)
                draw.line([(sx + dx * step, sy + dy * c_len), (sx + dx * step, sy + dy * step)], fill=accent, width=3)
                draw.line([(sx + dx * step, sy + dy * step), (sx + dx * c_len, sy + dy * step)], fill=accent, width=3)
                draw.line([(sx + dx * c_len, sy + dy * step), (sx + dx * c_len, sy)], fill=accent, width=3)
                # Diagonal sunburst line
                draw.line([(sx, sy), (sx + dx * (c_len // 2), sy + dy * (c_len // 2))], fill=accent, width=2)
    elif ornament_style == "oriental_corner":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=4)
        draw.rectangle(
            (x0 + pad + 12, y0 + pad + 12, x1 - pad - 12, y1 - pad - 12),
            outline=accent,
            width=2,
        )
        sq = max(22, min(w, h) // 22)
        for sx, dx in ((x0 + pad + 12, 1), (x1 - pad - 12, -1)):
            for sy, dy in ((y0 + pad + 12, 1), (y1 - pad - 12, -1)):
                draw.rectangle(
                    (
                        min(sx, sx + dx * sq),
                        min(sy, sy + dy * sq),
                        max(sx, sx + dx * sq),
                        max(sy, sy + dy * sq),
                    ),
                    outline=accent,
                    width=3,
                )
    elif ornament_style == "botanical_arch":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
        # Delicate symmetrical leaf sprigs at top center
        cx = (x0 + x1) // 2
        ty = y0 + pad + 18
        for side in (-1, 1):
            draw.line([(cx, ty), (cx + side * 68, ty)], fill=accent, width=2)
            for offset in (18, 38, 56):
                lx = cx + side * offset
                draw.ellipse((lx - 7, ty - 11, lx + 7, ty + 2), outline=accent, width=2)
    elif ornament_style == "film_sprockets":
        hole_w = 18 if w > 800 else 12
        hole_h = 26 if w > 800 else 18
        spacing = 54 if w > 800 else 42
        for y in range(y0 + 28, y1 - 28, spacing):
            draw.rounded_rectangle(
                (x0 + 10, y, x0 + 10 + hole_w, y + hole_h),
                radius=4,
                outline=accent,
                width=2,
            )
            draw.rounded_rectangle(
                (x1 - 10 - hole_w, y, x1 - 10, y + hole_h),
                radius=4,
                outline=accent,
                width=2,
            )
    elif ornament_style == "marble_gala":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
        # Subtle luxury gold diagonal vein lines in top-right and bottom-left corners
        draw.line([(x1 - 160, y0 + pad), (x1 - pad, y0 + 130)], fill=accent, width=1)
        draw.line([(x1 - 120, y0 + pad), (x1 - pad, y0 + 95)], fill=accent, width=2)
        draw.line([(x0 + pad, y1 - 130), (x0 + 160, y1 - pad)], fill=accent, width=1)
    elif ornament_style == "monogram_crest":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
    elif ornament_style == "vogue_masthead":
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=1)


def _draw_footer_typography(
    draw: ImageDraw.ImageDraw,
    cx: int,
    footer_top: int,
    footer_bottom: int,
    panel_width: int,
    style: FrameStylePreset,
    event_name: str,
    event_date: str,
    monogram: str,
) -> None:
    """Render high-DPI Names, Date, and Monogram centered in the footer region."""
    accent = _hex_to_rgb(style.accent_color)
    text_rgb = _hex_to_rgb(style.text_color)
    muted_rgb = _hex_to_rgb(style.muted_color)
    clean_name = (event_name or "AlphaBooth Wedding").strip()
    clean_date = (event_date or "").strip()
    clean_mono = (monogram or "A&B").strip().upper()
    is_narrow = panel_width < 700

    title_size = 34 if is_narrow else 52
    if len(clean_name) > 22:
        title_size = int(title_size * 0.82)
    sub_size = 20 if is_narrow else 26
    mono_size = 22 if is_narrow else 28

    title_font = _load_font(title_size, style="serif", needs_cjk=_has_cjk(clean_name))
    sub_font = _load_font(sub_size, style="sans", needs_cjk=_has_cjk(clean_date))
    mono_font = _load_font(mono_size, style="serif", needs_cjk=False)

    # Top hairline / crest divider
    line_half = int(panel_width * 0.36)
    div_y = footer_top + 14
    if style.ornament_style == "monogram_crest":
        r = 24 if is_narrow else 30
        draw.line([(cx - line_half, div_y + r), (cx - r - 14, div_y + r)], fill=accent, width=2)
        draw.line([(cx + r + 14, div_y + r), (cx + line_half, div_y + r)], fill=accent, width=2)
        draw.ellipse((cx - r, div_y, cx + r, div_y + 2 * r), outline=accent, width=3)
        _draw_centered_text(draw, cx, div_y + r - mono_size // 2 - 2, clean_mono[:4], mono_font, accent)
        name_y = div_y + 2 * r + 14
    else:
        draw.line([(cx - line_half, div_y), (cx + line_half, div_y)], fill=accent, width=2)
        # Center diamond accent
        d = 6
        draw.polygon([(cx, div_y - d), (cx + d, div_y), (cx, div_y + d), (cx - d, div_y)], fill=accent)
        name_y = div_y + (22 if is_narrow else 24)

    _draw_centered_text(draw, cx, name_y, clean_name[:38], title_font, text_rgb)

    meta_parts = [p for p in (clean_date, clean_mono if style.ornament_style != "monogram_crest" else "") if p]
    meta_line = "  •  ".join(meta_parts) if meta_parts else style.name_en.upper()
    date_y = min(footer_bottom - sub_size - 16, name_y + title_size + 14)
    _draw_centered_text(draw, cx, date_y, meta_line, sub_font, muted_rgb)


PHOTO_FILTER_PRESETS: list[dict[str, str]] = [
    {"id": "natural", "name": "经典原色", "tagline": "Sony 真实色彩还原"},
    {"id": "vogue_bw", "name": "高定黑白胶片", "tagline": "Vogue 杂志高反差黑白"},
    {"id": "warm_candle", "name": "暖调烛光婚礼", "tagline": "香槟暖调氛围肤色"},
    {"id": "soft_bright", "name": "清透日系白皙", "tagline": "柔和提亮 · 婚礼人像爆款"},
    {"id": "vintage_film", "name": "复古金标胶片", "tagline": "微褪色暗部 · 电影颗粒感"},
]


def _apply_photo_filter(img: Image.Image, photo_filter: str, force_bw: bool = False) -> Image.Image:
    """Apply lightweight, 100% offline editorial color grading to a cropped RGB photo slot."""
    active_filter = "vogue_bw" if force_bw else (photo_filter or "natural")
    if active_filter == "natural":
        return img

    if active_filter == "vogue_bw":
        bw = ImageOps.grayscale(img)
        bw = ImageEnhance.Contrast(bw).enhance(1.22)
        bw = ImageEnhance.Brightness(bw).enhance(1.03)
        res = bw.convert("RGB")
        bw.close()
        return res

    if active_filter == "warm_candle":
        r, g, b = img.split()
        r = r.point(lambda p: min(255, int(p * 1.07 + 6)))
        g = g.point(lambda p: min(255, int(p * 1.02 + 2)))
        b = b.point(lambda p: max(0, int(p * 0.92)))
        merged = Image.merge("RGB", (r, g, b))
        r.close()
        g.close()
        b.close()
        out = ImageEnhance.Contrast(merged).enhance(1.06)
        merged.close()
        return out

    if active_filter == "soft_bright":
        bright = ImageEnhance.Brightness(img).enhance(1.09)
        soft = ImageEnhance.Contrast(bright).enhance(0.95)
        bright.close()
        out = ImageEnhance.Color(soft).enhance(1.06)
        soft.close()
        return out

    if active_filter == "vintage_film":
        r, g, b = img.split()
        # Lifted blacks + warm golden highlights
        r = r.point(lambda p: min(255, int(14 + p * 0.96)))
        g = g.point(lambda p: min(255, int(12 + p * 0.93)))
        b = b.point(lambda p: min(255, int(18 + p * 0.85)))
        merged = Image.merge("RGB", (r, g, b))
        r.close()
        g.close()
        b.close()
        out = ImageEnhance.Color(merged).enhance(0.86)
        merged.close()
        return out

    return img


def _render_canvas(
    raw_images: list[Image.Image],
    template: dict[str, Any],
    frame_style_id: str | None = None,
    event_name: str = "ALPHABOOTH",
    event_date: str = "",
    monogram: str = "A&B",
    overlay_path: Path | None = None,
    photo_filter: str = "natural",
) -> Image.Image:
    """Render full 300 DPI RGB composite canvas for any of the 36 luxury frame styles & 5 sizes."""
    style = get_frame_style(frame_style_id)
    canvas_w = int(template["canvas_width"])
    canvas_h = int(template["canvas_height"])
    slots = (
        json.loads(template["slots_json"])
        if isinstance(template.get("slots_json"), str)
        else template.get("slots", [])
    )
    layout_type = str(template.get("layout_type", "4x6_single"))
    has_overlay = bool(overlay_path and overlay_path.exists())

    bg_rgb = _hex_to_rgb(style.bg_color)
    accent_rgb = _hex_to_rgb(style.accent_color)
    text_rgb = _hex_to_rgb(style.text_color)

    canvas = Image.new("RGB", (canvas_w, canvas_h), bg_rgb)
    draw = ImageDraw.Draw(canvas)

    # 1) Draw photo slots with editorial filter
    for slot in slots:
        shot_idx = int(slot.get("shot_index", 0))
        src_img = raw_images[shot_idx % len(raw_images)]
        x = int(slot["x"])
        y = int(slot["y"])
        w = int(slot["w"])
        h = int(slot["h"])

        fitted = ImageOps.fit(
            src_img,
            (w, h),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        graded = _apply_photo_filter(fitted, photo_filter=photo_filter, force_bw=style.bw_photos)
        if graded is not fitted:
            fitted.close()
            fitted = graded

        canvas.paste(fitted, (x, y))
        fitted.close()

        if not has_overlay:
            draw.rectangle((x, y, x + w, y + h), outline=accent_rgb, width=3)

    # 2) Render Luxury Frame Ornaments + Dynamic Names / Date / Monogram (unless custom PNG overlay overrides)
    if not has_overlay:
        if layout_type == "2x6_strip4":
            half_w = canvas_w // 2
            for strip_x0 in (0, half_w):
                _draw_ornament_border(
                    draw,
                    strip_x0,
                    0,
                    strip_x0 + half_w,
                    canvas_h,
                    accent_rgb,
                    style.ornament_style,
                )
                _draw_footer_typography(
                    draw,
                    cx=strip_x0 + half_w // 2,
                    footer_top=1500,
                    footer_bottom=canvas_h - 24,
                    panel_width=half_w,
                    style=style,
                    event_name=event_name,
                    event_date=event_date,
                    monogram=monogram,
                )
        else:
            _draw_ornament_border(
                draw,
                0,
                0,
                canvas_w,
                canvas_h,
                accent_rgb,
                style.ornament_style,
            )
            # Editorial Vogue Masthead header on 4x6 portrait cover
            if layout_type == "4x6_portrait":
                mast_font = _load_font(76, style="serif", needs_cjk=False)
                mast_text = (
                    "VOGUE  EDITION"
                    if style.ornament_style == "vogue_masthead"
                    else f"{(monogram or 'A&B').upper()}  •  ATELIER"
                )
                _draw_centered_text(draw, canvas_w // 2, 54, mast_text, mast_font, text_rgb)
                footer_top = 1545
            else:
                footer_top = 1025

            _draw_footer_typography(
                draw,
                cx=canvas_w // 2,
                footer_top=footer_top,
                footer_bottom=canvas_h - 24,
                panel_width=canvas_w,
                style=style,
                event_name=event_name,
                event_date=event_date,
                monogram=monogram,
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

    return canvas


def compose_session_images(
    raw_paths: list[Path],
    template: dict[str, Any],
    output_dir: Path,
    event_name: str = "ALPHABOOTH",
    overlay_path: Path | None = None,
    frame_style_id: str | None = None,
    event_date: str = "",
    monogram: str = "A&B",
    photo_filter: str = "natural",
) -> tuple[Path, Path]:
    """Compose 300 DPI print image and 600px lightweight iPad thumbnail atomically."""
    if not raw_paths:
        raise ValueError("Cannot compose session without raw captured images")

    dpi = int(template.get("dpi", 300))
    loaded_images: list[Image.Image] = []
    try:
        for p in raw_paths:
            with Image.open(p) as src:
                loaded_images.append(src.convert("RGB"))

        canvas = _render_canvas(
            raw_images=loaded_images,
            template=template,
            frame_style_id=frame_style_id,
            event_name=event_name,
            event_date=event_date,
            monogram=monogram,
            overlay_path=overlay_path,
            photo_filter=photo_filter,
        )
        try:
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
            thumb_h = max(1, int(round(canvas.height * (thumb_w / float(canvas.width)))))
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
    finally:
        for img in loaded_images:
            img.close()


def _make_editorial_sample_photo(seed: int) -> Image.Image:
    """Create a warm editorial studio gradient sample portrait for instant frame previews."""
    palettes = [
        ((46, 38, 32), (196, 159, 95)),
        ((54, 42, 46), (218, 178, 138)),
        ((34, 44, 42), (186, 162, 114)),
        ((58, 46, 36), (225, 195, 140)),
    ]
    base, glow = palettes[seed % len(palettes)]
    w, h = 600, 450
    img = Image.new("RGB", (w, h), base)
    draw = ImageDraw.Draw(img)
    # Soft studio spotlight ellipse
    for step in range(5, 0, -1):
        ratio = step / 5.0
        col = tuple(int(base[i] + (glow[i] - base[i]) * (1 - ratio) * 0.45) for i in range(3))
        rx = int(w * 0.44 * ratio)
        ry = int(h * 0.44 * ratio)
        draw.ellipse((w // 2 - rx, h // 2 - ry, w // 2 + rx, h // 2 + ry), fill=col)
    # Minimal couple silhouette rings
    cx, cy = w // 2, int(h * 0.56)
    draw.ellipse((cx - 86, cy - 115, cx - 12, cy - 41), outline=glow, width=3)
    draw.ellipse((cx + 12, cy - 105, cx + 82, cy - 35), outline=glow, width=3)
    for angle in range(0, 360, 45):
        rad = math.radians(angle)
        px = int(cx + math.cos(rad) * 180)
        py = int(cy - 60 + math.sin(rad) * 110)
        draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=glow)
    return img


def render_frame_preview_bytes(
    template: dict[str, Any],
    frame_style_id: str,
    event_name: str = "Julian & Eleanor",
    event_date: str = "2026-12-20",
    monogram: str = "J&E",
    overlay_path: Path | None = None,
    max_dim: int = 560,
    photo_filter: str = "natural",
) -> bytes:
    """Render a lightweight JPEG preview of any (frame_style, template_size, photo_filter) combination."""
    samples = [_make_editorial_sample_photo(i) for i in range(4)]
    try:
        canvas = _render_canvas(
            raw_images=samples,
            template=template,
            frame_style_id=frame_style_id,
            event_name=event_name,
            event_date=event_date,
            monogram=monogram,
            overlay_path=overlay_path,
            photo_filter=photo_filter,
        )
        try:
            scale = min(max_dim / float(canvas.width), max_dim / float(canvas.height), 1.0)
            pw = max(1, int(round(canvas.width * scale)))
            ph = max(1, int(round(canvas.height * scale)))
            resized = canvas.resize((pw, ph), Image.Resampling.LANCZOS)
            try:
                buf = io.BytesIO()
                resized.save(buf, format="JPEG", quality=86, optimize=True)
                return buf.getvalue()
            finally:
                resized.close()
        finally:
            canvas.close()
    finally:
        for s in samples:
            s.close()


def compose_boomerang_gif(
    raw_paths: list[Path],
    output_dir: Path,
    frame_style_id: str | None = None,
    event_name: str = "ALPHABOOTH",
    event_date: str = "",
    monogram: str = "A&B",
    photo_filter: str = "natural",
    frame_width: int = 720,
    frame_height: int = 540,
) -> Path:
    """Build a lightweight, 100% offline luxury Boomerang ping-pong GIF atomically.

    - Multi-shot sessions (2+ shots): ping-pong loop (0 -> 1 -> ... -> N-1 -> ... -> 1).
    - Single-shot sessions: smooth cinematic zoom-in/zoom-out motion loop.
    """
    if not raw_paths:
        raise ValueError("Cannot generate Boomerang GIF without raw captured images")

    style = get_frame_style(frame_style_id)
    bg_rgb = _hex_to_rgb(style.bg_color)
    accent_rgb = _hex_to_rgb(style.accent_color)
    text_rgb = _hex_to_rgb(style.text_color)
    muted_rgb = _hex_to_rgb(style.muted_color)

    footer_h = 68
    photo_h = frame_height - footer_h
    clean_name = (event_name or "AlphaBooth").strip()[:30]
    clean_meta = "  •  ".join([p for p in (event_date.strip(), monogram.strip().upper()) if p])

    title_font = _load_font(20, style="serif", needs_cjk=_has_cjk(clean_name))
    meta_font = _load_font(13, style="sans", needs_cjk=_has_cjk(clean_meta))

    def _decorate_frame(photo_rgb: Image.Image) -> Image.Image:
        graded = _apply_photo_filter(photo_rgb, photo_filter=photo_filter, force_bw=style.bw_photos)
        frame = Image.new("RGB", (frame_width, frame_height), bg_rgb)
        frame.paste(graded, (0, 0))
        if graded is not photo_rgb:
            graded.close()

        draw = ImageDraw.Draw(frame)
        draw.rectangle((10, 10, frame_width - 10, photo_h - 8), outline=accent_rgb, width=2)
        draw.line([(28, photo_h + 6), (frame_width - 28, photo_h + 6)], fill=accent_rgb, width=1)
        _draw_centered_text(draw, frame_width // 2, photo_h + 14, clean_name, title_font, text_rgb)
        if clean_meta:
            _draw_centered_text(draw, frame_width // 2, photo_h + 42, clean_meta, meta_font, muted_rgb)
        return frame

    base_frames: list[Image.Image] = []
    try:
        if len(raw_paths) >= 2:
            for p in raw_paths:
                with Image.open(p) as src:
                    rgb = src.convert("RGB")
                    fitted = ImageOps.fit(
                        rgb,
                        (frame_width, photo_h),
                        method=Image.Resampling.LANCZOS,
                        centering=(0.5, 0.5),
                    )
                    rgb.close()
                    base_frames.append(_decorate_frame(fitted))
                    fitted.close()

            # Ping-pong boomerang sequence: 0, 1, 2, 3, 2, 1
            sequence_indices = list(range(len(base_frames))) + list(
                range(len(base_frames) - 2, 0, -1)
            )
            duration_ms = 240
        else:
            # Single-shot smooth cinematic zoom boomerang
            with Image.open(raw_paths[0]) as src:
                rgb = src.convert("RGB")
                for zoom in (1.0, 1.035, 1.07, 1.10):
                    crop_w = int(round(rgb.width / zoom))
                    crop_h = int(round(rgb.height / zoom))
                    left = max(0, (rgb.width - crop_w) // 2)
                    top = max(0, (rgb.height - crop_h) // 2)
                    cropped = rgb.crop((left, top, left + crop_w, top + crop_h))
                    fitted = ImageOps.fit(
                        cropped,
                        (frame_width, photo_h),
                        method=Image.Resampling.LANCZOS,
                        centering=(0.5, 0.5),
                    )
                    cropped.close()
                    base_frames.append(_decorate_frame(fitted))
                    fitted.close()
                rgb.close()
            sequence_indices = [0, 1, 2, 3, 2, 1]
            duration_ms = 170

        palettized = [
            base_frames[i].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            for i in sequence_indices
        ]
        try:
            gif_path = output_dir / "boomerang.gif"
            buf = io.BytesIO()
            palettized[0].save(
                buf,
                format="GIF",
                save_all=True,
                append_images=palettized[1:],
                duration=duration_ms,
                loop=0,
                optimize=True,
            )
            atomic_write_bytes(gif_path, buf.getvalue())
            buf.close()
            return gif_path
        finally:
            for pf in palettized:
                pf.close()
    finally:
        for bf in base_frames:
            bf.close()


def apply_signature_to_composite(
    composite_path: Path,
    thumb_path: Path,
    signature_png_bytes: bytes,
    dpi: int = 300,
) -> tuple[Path, Path]:
    """Alpha-composite a guest handwritten signature PNG onto the 300 DPI print and refresh 600px thumb.

    Keeps a lossless backup of the unsigned composite so guests can re-sign cleanly without generational loss.
    """
    if not composite_path.exists():
        raise FileNotFoundError(f"Composite image missing: {composite_path}")

    backup_path = composite_path.with_name("composite_unsigned_300dpi.jpg")
    if not backup_path.exists():
        atomic_write_bytes(backup_path, composite_path.read_bytes())

    sig_path = composite_path.with_name("signature.png")
    atomic_write_bytes(sig_path, signature_png_bytes)

    with Image.open(backup_path) as base_src:
        base_rgba = base_src.convert("RGBA")
    try:
        with Image.open(io.BytesIO(signature_png_bytes)) as sig_src:
            sig_rgba = sig_src.convert("RGBA")
        try:
            if sig_rgba.size != base_rgba.size:
                resized_sig = sig_rgba.resize(base_rgba.size, Image.Resampling.LANCZOS)
                sig_rgba.close()
                sig_rgba = resized_sig

            blended = Image.alpha_composite(base_rgba, sig_rgba)
            final_rgb = blended.convert("RGB")
            blended.close()
            try:
                comp_buf = io.BytesIO()
                final_rgb.save(
                    comp_buf,
                    format="JPEG",
                    quality=95,
                    dpi=(dpi, dpi),
                    subsampling=0,
                )
                atomic_write_bytes(composite_path, comp_buf.getvalue())
                comp_buf.close()

                thumb_w = 600
                thumb_h = max(1, int(round(final_rgb.height * (thumb_w / float(final_rgb.width)))))
                thumb_img = final_rgb.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
                try:
                    thumb_buf = io.BytesIO()
                    thumb_img.save(thumb_buf, format="JPEG", quality=82, optimize=True)
                    atomic_write_bytes(thumb_path, thumb_buf.getvalue())
                    thumb_buf.close()
                finally:
                    thumb_img.close()
            finally:
                final_rgb.close()
        finally:
            sig_rgba.close()
    finally:
        base_rgba.close()

    return composite_path, thumb_path

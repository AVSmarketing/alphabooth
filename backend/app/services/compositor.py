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

TITLE_STYLE_PRESETS: list[dict[str, str]] = [
    {
        "id": "wedding_romantic",
        "name": "浪漫婚礼 · 居中花艺",
        "category": "Wedding Feel",
        "tagline": "花艺枝蔓分割线 + 优雅大字姓名 + 仪式感日期",
    },
    {
        "id": "wedding_editorial",
        "name": "高定婚礼 · 杂志封面",
        "category": "Wedding Feel",
        "tagline": "THE WEDDING OF 眉标 + 徽章 + 极细杂志横线",
    },
    {
        "id": "event_corporate",
        "name": "商务活动 · 品牌左对齐",
        "category": "Event Feel",
        "tagline": "左侧鎏金竖条 + 大号左对齐主题 + 右侧胶囊日期牌",
    },
    {
        "id": "event_gala",
        "name": "盛典晚宴 · 鎏金铭牌",
        "category": "Event Feel",
        "tagline": "双线鎏金圆角铭牌框 + 菱形星标 + 尊贵晚宴气质",
    },
    {
        "id": "party_celebration",
        "name": "派对狂欢 · 星光撞色",
        "category": "Party Feel",
        "tagline": "四角星光点缀 + 高对比反色日期胶囊 + 欢庆张力",
    },
    {
        "id": "party_retro",
        "name": "复古胶片 · 派对日期印",
        "category": "Party Feel",
        "tagline": "左对齐复古海报字 + 右下角经典胶片相机日期印章",
    },
]

TITLE_FONT_PRESETS: list[dict[str, str]] = [
    {"id": "serif_luxury", "name": "高定衬线 (Didot / Georgia)", "tagline": "奢华婚礼与杂志封面首选"},
    {"id": "script_wedding", "name": "浪漫手写 (Snell / Script)", "tagline": "流动花体 · 浓郁 Wedding Feel"},
    {"id": "sans_modern", "name": "现代无衬线 (Helvetica / Arial)", "tagline": "品牌活动 / 企业年会清晰大气"},
    {"id": "display_bold", "name": "派对海报粗体 (Futura / Impact)", "tagline": "视觉冲击强 · Party Feel 必备"},
    {"id": "editorial_cjk", "name": "东方雅韵中文 (苹方 / 宋体 / 雅黑)", "tagline": "中式婚宴与中文标题清晰锐利"},
]

_FONT_MAP: dict[str, list[str]] = {
    "serif_luxury": [
        # macOS
        "/System/Library/Fonts/Supplemental/Didot.ttc",
        "/System/Library/Fonts/Supplemental/Baskerville.ttc",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
        # Windows
        "C:/Windows/Fonts/georgiab.ttf",
        "C:/Windows/Fonts/georgia.ttf",
        "C:/Windows/Fonts/timesbd.ttf",
        "C:/Windows/Fonts/pala.ttf",
        # Linux
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    ],
    "script_wedding": [
        # macOS
        "/System/Library/Fonts/Supplemental/SnellRoundhand.ttc",
        "/System/Library/Fonts/Supplemental/Zapfino.ttf",
        "/System/Library/Fonts/Supplemental/Brush Script.ttf",
        "/System/Library/Fonts/Supplemental/Savoye LET.ttc",
        "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
        # Windows
        "C:/Windows/Fonts/SCRIPTBL.TTF",
        "C:/Windows/Fonts/VLADIMIR.TTF",
        "C:/Windows/Fonts/georgiai.ttf",
        # Linux
        "/usr/share/fonts/truetype/freefont/FreeSerifBoldItalic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
    ],
    "sans_modern": [
        # macOS
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        # Windows
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ],
    "display_bold": [
        # macOS
        "/System/Library/Fonts/Supplemental/Futura.ttc",
        "/System/Library/Fonts/Supplemental/Copperplate.ttc",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        # Windows
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/ariblk.ttf",
        "C:/Windows/Fonts/seguibl.ttf",
        # Linux
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "editorial_cjk": [
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        # Windows
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simsun.ttc",
        # Linux
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ],
}


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


@lru_cache(maxsize=128)
def _load_font(
    size: int,
    style: str = "serif_luxury",
    needs_cjk: bool = False,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_key = style
    if font_key == "serif":
        font_key = "serif_luxury"
    elif font_key == "sans":
        font_key = "sans_modern"

    candidates: list[str] = []
    if needs_cjk:
        candidates.extend(_FONT_MAP["editorial_cjk"])
    candidates.extend(_FONT_MAP.get(font_key, _FONT_MAP["serif_luxury"]))
    candidates.extend(_FONT_MAP["sans_modern"])

    safe_size = max(12, int(size))
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=safe_size)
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
) -> tuple[int, int]:
    if not text:
        return (0, 0)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw // 2, y - bbox[1]), text, font=font, fill=fill)
    return (tw, th)


def _draw_sparkle(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    fill: tuple[int, int, int],
) -> None:
    """Draw a crisp 4-point celebratory star/sparkle."""
    inner = max(2, radius // 4)
    pts = [
        (cx, cy - radius),
        (cx + inner, cy - inner),
        (cx + radius, cy),
        (cx + inner, cy + inner),
        (cx, cy + radius),
        (cx - inner, cy + inner),
        (cx - radius, cy),
        (cx - inner, cy - inner),
    ]
    draw.polygon(pts, fill=fill)


def _draw_ornament_border(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    accent: tuple[int, int, int],
    ornament_style: str,
) -> None:
    """Draw architecturally distinct 300 DPI luxury frame motifs (not just recolored rectangles)."""
    w = x1 - x0
    h = y1 - y0
    pad = max(18, min(w, h) // 34)

    if ornament_style == "double_hairline":
        # Architectural double mat with notched inner corners & side diamond pins
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=4)
        p2 = pad + 14
        draw.rectangle((x0 + p2, y0 + p2, x1 - p2, y1 - p2), outline=accent, width=2)
        notch = max(20, min(w, h) // 26)
        for sx, dx in ((x0 + p2, 1), (x1 - p2, -1)):
            for sy, dy in ((y0 + p2, 1), (y1 - p2, -1)):
                draw.line([(sx, sy + dy * notch), (sx + dx * notch, sy)], fill=accent, width=3)
        mid_y = (y0 + y1) // 2
        for mx in (x0 + pad, x1 - pad):
            draw.polygon([(mx, mid_y - 9), (mx + 9, mid_y), (mx, mid_y + 9), (mx - 9, mid_y)], fill=accent)

    elif ornament_style == "art_deco_corners":
        # Dramatic 1920s Gatsby sunburst rays + stepped geometric brackets
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=3)
        c_len = max(54, min(w, h) // 9)
        step = max(14, c_len // 4)
        for sx, dx in ((x0 + pad, 1), (x1 - pad, -1)):
            for sy, dy in ((y0 + pad, 1), (y1 - pad, -1)):
                draw.line([(sx, sy + dy * c_len), (sx + dx * step, sy + dy * c_len)], fill=accent, width=4)
                draw.line([(sx + dx * step, sy + dy * c_len), (sx + dx * step, sy + dy * step)], fill=accent, width=4)
                draw.line([(sx + dx * step, sy + dy * step), (sx + dx * c_len, sy + dy * step)], fill=accent, width=4)
                draw.line([(sx + dx * c_len, sy + dy * step), (sx + dx * c_len, sy)], fill=accent, width=4)
                # 5 Gatsby sunburst fan rays
                for angle_deg in (12, 28, 45, 62, 78):
                    rad = math.radians(angle_deg)
                    ray_len = int(c_len * (0.95 if angle_deg == 45 else 0.72))
                    ex = sx + int(dx * math.cos(rad) * ray_len)
                    ey = sy + int(dy * math.sin(rad) * ray_len)
                    draw.line([(sx, sy), (ex, ey)], fill=accent, width=2)

    elif ornament_style == "oriental_corner":
        # Traditional Chinese key-fret (回字纹) corner brackets + imperial double frame
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=5)
        p2 = pad + 14
        draw.rectangle((x0 + p2, y0 + p2, x1 - p2, y1 - p2), outline=accent, width=2)
        sq = max(36, min(w, h) // 16)
        sq2 = sq // 2
        for sx, dx in ((x0 + p2, 1), (x1 - p2, -1)):
            for sy, dy in ((y0 + p2, 1), (y1 - p2, -1)):
                # Outer fret square
                draw.rectangle(
                    (min(sx, sx + dx * sq), min(sy, sy + dy * sq), max(sx, sx + dx * sq), max(sy, sy + dy * sq)),
                    outline=accent,
                    width=3,
                )
                # Inner spiral fret square
                ix = sx + dx * (sq2 // 2)
                iy = sy + dy * (sq2 // 2)
                draw.rectangle(
                    (min(ix, ix + dx * sq2), min(iy, iy + dy * sq2), max(ix, ix + dx * sq2), max(iy, iy + dy * sq2)),
                    outline=accent,
                    width=2,
                )

    elif ornament_style == "botanical_arch":
        # Curved floral/botanical canopy arch + corner leafy vines
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
        cx = (x0 + x1) // 2
        ty = y0 + pad + 20
        # Top botanical vine with delicate paired leaves
        span = min(220, w // 3)
        for side in (-1, 1):
            draw.line([(cx, ty), (cx + side * span, ty)], fill=accent, width=2)
            for offset in range(24, span, 32):
                lx = cx + side * offset
                draw.ellipse((lx - 9, ty - 14, lx + 9, ty - 1), outline=accent, width=2)
                draw.ellipse((lx - 7, ty + 2, lx + 7, ty + 13), outline=accent, width=2)
        _draw_sparkle(draw, cx, ty, 11, accent)
        # Corner curved botanical arcs
        arc_r = max(46, min(w, h) // 13)
        draw.arc((x0 + pad - arc_r, y0 + pad - arc_r, x0 + pad + arc_r, y0 + pad + arc_r), 0, 90, fill=accent, width=3)
        draw.arc((x1 - pad - arc_r, y0 + pad - arc_r, x1 - pad + arc_r, y0 + pad + arc_r), 90, 180, fill=accent, width=3)
        draw.arc((x0 + pad - arc_r, y1 - pad - arc_r, x0 + pad + arc_r, y1 - pad + arc_r), 270, 360, fill=accent, width=3)
        draw.arc((x1 - pad - arc_r, y1 - pad - arc_r, x1 - pad + arc_r, y1 - pad + arc_r), 180, 270, fill=accent, width=3)

    elif ornament_style == "film_sprockets":
        # Authentic 35mm cinema sprocket rails on both edges + frame numbers
        rail_w = 54 if w > 800 else 32
        hole_w = 24 if w > 800 else 14
        hole_h = 34 if w > 800 else 20
        spacing = 64 if w > 800 else 44
        draw.line([(x0 + rail_w, y0), (x0 + rail_w, y1)], fill=accent, width=2)
        draw.line([(x1 - rail_w, y0), (x1 - rail_w, y1)], fill=accent, width=2)
        for y in range(y0 + 24, y1 - 24, spacing):
            draw.rounded_rectangle(
                (x0 + (rail_w - hole_w) // 2, y, x0 + (rail_w + hole_w) // 2, y + hole_h),
                radius=5,
                outline=accent,
                width=3,
            )
            draw.rounded_rectangle(
                (x1 - (rail_w + hole_w) // 2, y, x1 - (rail_w - hole_w) // 2, y + hole_h),
                radius=5,
                outline=accent,
                width=3,
            )

    elif ornament_style == "marble_gala":
        # Kintsugi golden diagonal veins + 4-point celebration sparkles
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=3)
        draw.line([(x1 - 240, y0 + pad), (x1 - pad, y0 + 190)], fill=accent, width=2)
        draw.line([(x1 - 180, y0 + pad), (x1 - pad, y0 + 135)], fill=accent, width=4)
        draw.line([(x1 - 120, y0 + pad), (x1 - pad, y0 + 85)], fill=accent, width=1)
        draw.line([(x0 + pad, y1 - 190), (x0 + 240, y1 - pad)], fill=accent, width=2)
        draw.line([(x0 + pad, y1 - 135), (x0 + 180, y1 - pad)], fill=accent, width=4)
        _draw_sparkle(draw, x1 - pad - 42, y0 + pad + 42, 16, accent)
        _draw_sparkle(draw, x0 + pad + 42, y1 - pad - 42, 16, accent)

    elif ornament_style == "monogram_crest":
        # Royal dotted/beaded pearl border + inner frame
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=3)
        dot_step = 26 if w > 800 else 20
        p_out = pad - 10
        for px in range(x0 + p_out, x1 - p_out, dot_step):
            draw.ellipse((px - 2, y0 + p_out - 2, px + 2, y0 + p_out + 2), fill=accent)
            draw.ellipse((px - 2, y1 - p_out - 2, px + 2, y1 - p_out + 2), fill=accent)
        for py in range(y0 + p_out, y1 - p_out, dot_step):
            draw.ellipse((x0 + p_out - 2, py - 2, x0 + p_out + 2, py + 2), fill=accent)
            draw.ellipse((x1 - p_out - 2, py - 2, x1 - p_out + 2, py + 2), fill=accent)

    elif ornament_style == "vogue_masthead":
        # High-fashion editorial hairline frame with corner crop marks
        draw.rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=accent, width=2)
        mark = 28 if w > 800 else 18
        for sx, dx in ((x0 + pad - 6, -1), (x1 - pad + 6, 1)):
            for sy, dy in ((y0 + pad - 6, -1), (y1 - pad + 6, 1)):
                draw.line([(sx, sy), (sx - dx * mark, sy)], fill=accent, width=3)
                draw.line([(sx, sy), (sx, sy - dy * mark)], fill=accent, width=3)


def _fit_font_size(
    draw: ImageDraw.ImageDraw,
    text: str,
    base_size: int,
    max_width: int,
    font_style: str,
    needs_cjk: bool,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, int]:
    """Auto-fit enlarged typography so long event names never clip past frame margins."""
    size = base_size
    while size > 20:
        font = _load_font(size, style=font_style, needs_cjk=needs_cjk)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font, size
        size = int(size * 0.9)
    return _load_font(20, style=font_style, needs_cjk=needs_cjk), 20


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
    title_style: str = "wedding_romantic",
    title_font: str = "serif_luxury",
    title_scale: int = 115,
) -> None:
    """Render expressive, enlarged Names & Date in 6 Wedding / Event / Party typography layouts."""
    accent = _hex_to_rgb(style.accent_color)
    text_rgb = _hex_to_rgb(style.text_color)
    muted_rgb = _hex_to_rgb(style.muted_color)
    bg_rgb = _hex_to_rgb(style.bg_color)

    clean_name = (event_name or "AlphaBooth Wedding").strip()[:42]
    clean_date = (event_date or "").strip()
    clean_mono = (monogram or "A&B").strip().upper()[:5]

    is_narrow = panel_width < 700
    footer_h = max(120, footer_bottom - footer_top)
    scale_mult = max(0.7, min(1.8, float(title_scale or 115) / 100.0))

    # Significantly enlarged base sizes for 300 DPI legibility & visual drama
    base_title = (44 if is_narrow else (84 if footer_h >= 240 else 68))
    target_title = int(base_title * scale_mult)
    # Clamp height so it stays balanced inside footer_h
    target_title = min(target_title, int(footer_h * 0.56))
    sub_size = max(18, min(int((24 if is_narrow else 34) * (0.65 + 0.35 * scale_mult)), int(footer_h * 0.24)))

    name_cjk = _has_cjk(clean_name)
    date_cjk = _has_cjk(clean_date)
    x_left = cx - panel_width // 2 + (36 if is_narrow else 90)
    x_right = cx + panel_width // 2 - (36 if is_narrow else 90)
    max_text_w = max(180, x_right - x_left)

    # ------------------------------------------------------------------
    # Style 1: WEDDING FEEL — Romantic Centered Script & Botanical Sprig
    # ------------------------------------------------------------------
    if title_style == "wedding_romantic":
        effective_font = "script_wedding" if title_font == "script_wedding" else title_font
        t_font, t_sz = _fit_font_size(draw, clean_name, target_title, max_text_w, effective_font, name_cjk)
        s_font = _load_font(sub_size, style="serif_luxury", needs_cjk=date_cjk)

        # Delicate botanical sprig divider at top
        div_y = footer_top + int(footer_h * 0.12)
        span = min(int(panel_width * 0.28), 240)
        draw.line([(cx - span, div_y), (cx - 24, div_y)], fill=accent, width=2)
        draw.line([(cx + 24, div_y), (cx + span, div_y)], fill=accent, width=2)
        _draw_sparkle(draw, cx, div_y, 9, accent)

        name_y = div_y + int(footer_h * 0.12)
        _, name_h = _draw_centered_text(draw, cx, name_y, clean_name, t_font, text_rgb)

        date_parts = [p for p in (clean_date, clean_mono) if p]
        date_text = "   ✦   ".join(date_parts) if date_parts else "FOREVER & ALWAYS"
        date_y = min(footer_bottom - sub_size - 12, name_y + name_h + 18)
        _draw_centered_text(draw, cx, date_y, date_text, s_font, muted_rgb)
        return

    # ------------------------------------------------------------------
    # Style 2: WEDDING FEEL — Editorial Magazine Cover
    # ------------------------------------------------------------------
    if title_style == "wedding_editorial":
        kicker_sz = max(14, int(sub_size * 0.72))
        k_font = _load_font(kicker_sz, style="sans_modern", needs_cjk=False)
        t_font, _ = _fit_font_size(draw, clean_name.upper(), target_title, max_text_w, title_font, name_cjk)
        s_font = _load_font(sub_size, style="serif_luxury", needs_cjk=date_cjk)

        kicker_y = footer_top + int(footer_h * 0.08)
        _draw_centered_text(draw, cx, kicker_y, f"THE CELEBRATION OF  ·  {clean_mono}", k_font, accent)

        name_y = kicker_y + kicker_sz + 14
        _, name_h = _draw_centered_text(draw, cx, name_y, clean_name.upper(), t_font, text_rgb)

        rule_y = min(footer_bottom - sub_size - 24, name_y + name_h + 16)
        draw.line([(x_left + 30, rule_y), (x_right - 30, rule_y)], fill=accent, width=2)
        if clean_date:
            _draw_centered_text(draw, cx, rule_y + 10, clean_date, s_font, muted_rgb)
        return

    # ------------------------------------------------------------------
    # Style 3: EVENT FEEL — Corporate / Brand Asymmetric Left-Aligned
    # ------------------------------------------------------------------
    if title_style == "event_corporate":
        # Left vertical gold accent bar + bold left-aligned title + right date pill
        bar_x = x_left
        bar_top = footer_top + int(footer_h * 0.16)
        bar_bot = footer_bottom - int(footer_h * 0.16)
        draw.rectangle((bar_x, bar_top, bar_x + (7 if not is_narrow else 5), bar_bot), fill=accent)

        text_x = bar_x + (26 if not is_narrow else 16)
        avail_w = int(max_text_w * (0.9 if is_narrow else 0.66))
        t_font, _ = _fit_font_size(draw, clean_name, target_title, avail_w, title_font, name_cjk)
        s_font = _load_font(sub_size, style="sans_modern", needs_cjk=date_cjk)

        t_bbox = draw.textbbox((0, 0), clean_name, font=t_font)
        th = t_bbox[3] - t_bbox[1]
        if is_narrow:
            ny = bar_top + 4
            draw.text((text_x, ny - t_bbox[1]), clean_name, font=t_font, fill=text_rgb)
            if clean_date:
                draw.text((text_x, ny + th + 14), clean_date, font=s_font, fill=accent)
        else:
            ny = (bar_top + bar_bot - th) // 2
            draw.text((text_x, ny - t_bbox[1]), clean_name, font=t_font, fill=text_rgb)
            # Right-aligned pill badge for Date & Monogram
            badge_text = clean_date or clean_mono
            b_bbox = draw.textbbox((0, 0), badge_text, font=s_font)
            bw = b_bbox[2] - b_bbox[0]
            bh = b_bbox[3] - b_bbox[1]
            pad_x, pad_y = 26, 14
            bx1 = x_right
            bx0 = bx1 - bw - pad_x * 2
            by0 = (bar_top + bar_bot - bh) // 2 - pad_y
            by1 = by0 + bh + pad_y * 2
            draw.rounded_rectangle((bx0, by0, bx1, by1), radius=12, outline=accent, width=3)
            draw.text((bx0 + pad_x, by0 + pad_y - b_bbox[1]), badge_text, font=s_font, fill=accent)
        return

    # ------------------------------------------------------------------
    # Style 4: EVENT FEEL — Red Carpet Gala Nameplate Plaque
    # ------------------------------------------------------------------
    if title_style == "event_gala":
        plaque_x0 = x_left + (6 if is_narrow else 40)
        plaque_x1 = x_right - (6 if is_narrow else 40)
        plaque_y0 = footer_top + int(footer_h * 0.10)
        plaque_y1 = footer_bottom - int(footer_h * 0.10)
        draw.rounded_rectangle((plaque_x0, plaque_y0, plaque_x1, plaque_y1), radius=16, outline=accent, width=4)
        draw.rounded_rectangle(
            (plaque_x0 + 8, plaque_y0 + 8, plaque_x1 - 8, plaque_y1 - 8),
            radius=12,
            outline=accent,
            width=1,
        )
        t_font, _ = _fit_font_size(
            draw,
            clean_name,
            int(target_title * 0.92),
            max(140, (plaque_x1 - plaque_x0) - 64),
            title_font,
            name_cjk,
        )
        s_font = _load_font(int(sub_size * 0.92), style="sans_modern", needs_cjk=date_cjk)
        ny = plaque_y0 + int((plaque_y1 - plaque_y0) * 0.18)
        _, name_h = _draw_centered_text(draw, cx, ny, clean_name, t_font, text_rgb)
        meta = "  ◆  ".join([p for p in (clean_mono, clean_date) if p]) or "GALA NIGHT"
        _draw_centered_text(draw, cx, min(plaque_y1 - sub_size - 16, ny + name_h + 14), meta, s_font, accent)
        return

    # ------------------------------------------------------------------
    # Style 5: PARTY FEEL — Celebration Sparkle & High-Contrast Pill
    # ------------------------------------------------------------------
    if title_style == "party_celebration":
        t_font, _ = _fit_font_size(
            draw,
            clean_name,
            int(target_title * 1.06),
            max(140, max_text_w - 80),
            "display_bold" if title_font == "display_bold" else title_font,
            name_cjk,
        )
        s_font = _load_font(sub_size, style="display_bold", needs_cjk=date_cjk)
        ny = footer_top + int(footer_h * 0.12)
        tw, name_h = _draw_centered_text(draw, cx, ny, clean_name, t_font, text_rgb)

        # Flanking celebratory sparkles
        sp_r = 14 if not is_narrow else 9
        _draw_sparkle(draw, cx - tw // 2 - sp_r * 2 - 6, ny + name_h // 2, sp_r, accent)
        _draw_sparkle(draw, cx + tw // 2 + sp_r * 2 + 6, ny + name_h // 2, sp_r, accent)

        # Solid high-contrast accent pill for Date
        pill_text = f"  {clean_date or 'LET’S PARTY'}  ·  {clean_mono}  "
        p_bbox = draw.textbbox((0, 0), pill_text, font=s_font)
        pw = p_bbox[2] - p_bbox[0]
        ph = p_bbox[3] - p_bbox[1]
        py0 = min(footer_bottom - ph - 22, ny + name_h + 20)
        draw.rounded_rectangle(
            (cx - pw // 2 - 18, py0 - 8, cx + pw // 2 + 18, py0 + ph + 10),
            radius=999,
            fill=accent,
        )
        draw.text((cx - pw // 2, py0 - p_bbox[1]), pill_text, font=s_font, fill=bg_rgb)
        return

    # ------------------------------------------------------------------
    # Style 6: PARTY FEEL — Retro Film Camera Date Stamp
    # ------------------------------------------------------------------
    t_font, _ = _fit_font_size(
        draw,
        clean_name,
        int(target_title * 0.98),
        int(max_text_w * (0.95 if is_narrow else 0.68)),
        title_font,
        name_cjk,
    )
    s_font = _load_font(int(sub_size * 1.05), style="display_bold", needs_cjk=date_cjk)
    retro_orange = (255, 138, 61)
    t_bbox = draw.textbbox((0, 0), clean_name, font=t_font)
    th = t_bbox[3] - t_bbox[1]
    ny = footer_top + int(footer_h * 0.22)
    draw.text((x_left, ny - t_bbox[1]), clean_name, font=t_font, fill=text_rgb)

    stamp_str = clean_date.replace("-", " ").strip() or "26 12 14"
    if len(stamp_str) >= 10 and stamp_str[:2] == "20":
        stamp_str = f"'{stamp_str[2:]}"
    s_bbox = draw.textbbox((0, 0), stamp_str, font=s_font)
    sw = s_bbox[2] - s_bbox[0]
    if is_narrow:
        draw.text((x_left, ny + th + 16), stamp_str, font=s_font, fill=retro_orange)
    else:
        draw.text((x_right - sw, ny + max(0, (th - (s_bbox[3] - s_bbox[1])) // 2)), stamp_str, font=s_font, fill=retro_orange)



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
    title_style: str = "wedding_romantic",
    title_font: str = "serif_luxury",
    title_scale: int = 115,
) -> Image.Image:
    """Render full 300 DPI RGB composite canvas for any of the 36 luxury frame styles & 6 sizes."""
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
                    title_style=title_style,
                    title_font=title_font,
                    title_scale=title_scale,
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
                mast_font = _load_font(78, style=title_font, needs_cjk=False)
                mast_text = (
                    "VOGUE  EDITION"
                    if style.ornament_style == "vogue_masthead"
                    else f"{(monogram or 'A&B').upper()}  •  ATELIER"
                )
                _draw_centered_text(draw, canvas_w // 2, 54, mast_text, mast_font, text_rgb)
                footer_top = 1538
            elif layout_type == "4x6_portrait_dual":
                footer_top = 1490
            elif layout_type == "custom":
                max_slot_bottom = max(
                    (int(s["y"]) + int(s["h"]) for s in slots),
                    default=int(canvas_h * 0.8),
                )
                footer_top = min(max_slot_bottom + 18, canvas_h - 180)
            else:
                footer_top = 1020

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
                title_style=title_style,
                title_font=title_font,
                title_scale=title_scale,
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
    title_style: str = "wedding_romantic",
    title_font: str = "serif_luxury",
    title_scale: int = 115,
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
            title_style=title_style,
            title_font=title_font,
            title_scale=title_scale,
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
    title_style: str = "wedding_romantic",
    title_font: str = "serif_luxury",
    title_scale: int = 115,
) -> bytes:
    """Render a lightweight JPEG preview of any (frame_style, template_size, typography, filter) combination."""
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
            title_style=title_style,
            title_font=title_font,
            title_scale=title_scale,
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

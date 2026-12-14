"""Pydantic request and response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PinVerifyRequest(BaseModel):
    pin: str = Field(min_length=1, max_length=16)


class PathCheckRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)


TitleStyleId = Literal[
    "wedding_romantic",
    "wedding_editorial",
    "event_corporate",
    "event_gala",
    "party_celebration",
    "party_retro",
]
TitleFontId = Literal[
    "serif_luxury",
    "script_wedding",
    "sans_modern",
    "display_bold",
    "editorial_cjk",
]


class EventCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    event_date: str = Field(default="", max_length=32)
    monogram: str = Field(default="A&B", max_length=12)
    album_dir: str | None = Field(default=None, max_length=500)
    active_template_id: str = "4x6_grid3"
    frame_style_id: str = "vogue_obsidian_gold"
    title_style: TitleStyleId = "wedding_romantic"
    title_font: TitleFontId = "serif_luxury"
    title_scale: int = Field(default=115, ge=70, le=180)
    ui_theme: Literal["obsidian_gold", "ivory_gold"] = "obsidian_gold"
    photo_filter: Literal["natural", "vogue_bw", "warm_candle", "soft_bright", "vintage_film"] = "natural"
    countdown_seconds: int = Field(default=3, ge=1, le=10)
    max_copies: int = Field(default=0, ge=0, le=999)
    auto_print_copies: int = Field(default=0, ge=0, le=20)
    auto_reset_seconds: int = Field(default=30, ge=5, le=120)
    slideshow_interval_seconds: int = Field(default=6, ge=3, le=60)
    activate: bool = True


class EventUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    event_date: str | None = Field(default=None, max_length=32)
    monogram: str | None = Field(default=None, max_length=12)
    album_dir: str | None = Field(default=None, max_length=500)
    active_template_id: str | None = None
    frame_style_id: str | None = None
    title_style: TitleStyleId | None = None
    title_font: TitleFontId | None = None
    title_scale: int | None = Field(default=None, ge=70, le=180)
    ui_theme: Literal["obsidian_gold", "ivory_gold"] | None = None
    photo_filter: Literal["natural", "vogue_bw", "warm_candle", "soft_bright", "vintage_film"] | None = None
    countdown_seconds: int | None = Field(default=None, ge=1, le=10)
    max_copies: int | None = Field(default=None, ge=0, le=999)
    auto_print_copies: int | None = Field(default=None, ge=0, le=20)
    auto_reset_seconds: int | None = Field(default=None, ge=5, le=120)
    slideshow_interval_seconds: int | None = Field(default=None, ge=3, le=60)


class SessionStartRequest(BaseModel):
    event_id: str | None = None
    template_id: str | None = None


class PrintJobCreateRequest(BaseModel):
    session_id: str
    copies: int = Field(default=1, ge=1, le=999)


class ShareCreateRequest(BaseModel):
    session_id: str
    channel: Literal["email", "whatsapp"]
    recipient: str = Field(min_length=3, max_length=200)


class SignatureApplyRequest(BaseModel):
    png_data_url: str = Field(min_length=22, max_length=12_000_000)


class TemplateSlotInput(BaseModel):
    x: int = Field(ge=0, le=3600)
    y: int = Field(ge=0, le=3600)
    w: int = Field(ge=80, le=3600)
    h: int = Field(ge=80, le=3600)
    shot_index: int = Field(default=0, ge=0, le=15)


class TemplateCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    paper_size: Literal["4x6", "2x6_cut"] = "4x6"
    canvas_width: int = Field(default=1800, ge=600, le=3600)
    canvas_height: int = Field(default=1200, ge=600, le=3600)
    slots: list[TemplateSlotInput] = Field(min_length=1, max_length=12)
    accent_color: str = Field(default="#d6b77b", max_length=16)
    footer_text: str = Field(default="ALPHABOOTH  •  CUSTOM", max_length=60)


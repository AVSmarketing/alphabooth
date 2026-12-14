"""Pydantic request and response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PinVerifyRequest(BaseModel):
    pin: str = Field(min_length=1, max_length=16)


class EventCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    active_template_id: str = "4x6_grid3"
    countdown_seconds: int = Field(default=3, ge=1, le=10)
    max_copies: int = Field(default=4, ge=1, le=10)
    activate: bool = True


class EventUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    active_template_id: str | None = None
    countdown_seconds: int | None = Field(default=None, ge=1, le=10)
    max_copies: int | None = Field(default=None, ge=1, le=10)


class SessionStartRequest(BaseModel):
    event_id: str | None = None
    template_id: str | None = None


class PrintJobCreateRequest(BaseModel):
    session_id: str
    copies: int = Field(default=1, ge=1, le=10)


class ShareCreateRequest(BaseModel):
    session_id: str
    channel: Literal["email", "whatsapp"]
    recipient: str = Field(min_length=3, max_length=200)

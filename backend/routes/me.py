"""Signed-in citizen profile and XP ledger routes."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from backend.middleware.auth import require_auth
from backend.services.leaderboard import get_user_xp_summary
from backend.services.profile import get_profile, upsert_profile

router = APIRouter(prefix="/api/me", tags=["me"])

_PHONE_RE = re.compile(r"^\+?[0-9\s-]{7,17}$")


class ProfileBody(BaseModel):
    fullName: str = Field(min_length=2, max_length=80)
    publicDisplayName: str = Field(min_length=2, max_length=40)
    phone: str | None = None
    provinceId: int = Field(gt=0)
    districtId: int = Field(gt=0)
    municipalityId: int = Field(gt=0)
    wardId: int = Field(gt=0)

    @field_validator("fullName")
    @classmethod
    def _clean_full_name(cls, v: str) -> str:
        t = v.strip()
        if len(t) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return t

    @field_validator("publicDisplayName")
    @classmethod
    def _clean_display_name(cls, v: str) -> str:
        t = v.strip()
        if len(t) < 2:
            raise ValueError("Public display name must be at least 2 characters.")
        if len(t) > 40:
            raise ValueError("Public display name is too long.")
        return t

    @field_validator("phone")
    @classmethod
    def _clean_phone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        t = v.strip()
        if t == "":
            return None
        if len(t) > 20 or not _PHONE_RE.match(t):
            raise ValueError("Enter a valid phone number (digits, spaces, + and - only).")
        return t


@router.get("/profile")
def read_profile(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    return {"profile": get_profile(user["id"])}


@router.put("/profile")
def update_profile(body: ProfileBody, user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    profile = upsert_profile(user["id"], user["email"], body.model_dump())
    return {"profile": profile}


@router.get("/xp")
def read_xp(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    return {"xp": get_user_xp_summary(user["id"])}

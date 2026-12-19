"""Community leaderboard route."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from backend.lib.validation import int_query
from backend.services.leaderboard import get_monthly_leaderboard

router = APIRouter(prefix="/api", tags=["community"])


@router.get("/leaderboard")
def leaderboard(limit: str | None = None) -> dict[str, Any]:
    return get_monthly_leaderboard(int_query(limit, 50, 1, 100))

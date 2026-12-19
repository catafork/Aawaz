"""Community leaderboard route."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from backend.lib.validation import int_query
from backend.middleware.auth import require_auth
from backend.services.leaderboard import get_monthly_leaderboard

router = APIRouter(prefix="/api", tags=["community"])


@router.get("/leaderboard")
def leaderboard(limit: str | None = None, _user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    return get_monthly_leaderboard(int_query(limit, 50, 1, 100))

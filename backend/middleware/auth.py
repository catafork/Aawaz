"""Authentication and role dependencies for FastAPI."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import Depends, Request

from backend.db.database import get_db
from backend.lib.errors import AppError, forbidden, unauthorized
from backend.services.auth import SESSION_COOKIE, get_user_by_session_token


def get_optional_user(request: Request) -> dict[str, Any] | None:
    if hasattr(request.state, "user"):
        return request.state.user
    token = request.cookies.get(SESSION_COOKIE)
    user = None
    if token:
        session = get_user_by_session_token(token)
        if session:
            user = session["user"]
            request.state.session_token_hash = session["tokenHash"]
    request.state.user = user
    return user


def require_auth(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    if not user:
        raise unauthorized()
    return user


def has_profile(user_id: int) -> bool:
    row = get_db().execute("SELECT 1 FROM citizen_profiles WHERE user_id = ?", (user_id,)).fetchone()
    return row is not None


def require_profile(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    if not has_profile(user["id"]):
        raise AppError(403, "profile_required", "Complete your citizen profile before continuing.")
    return user


def require_role(*roles: str) -> Callable[..., dict[str, Any]]:
    def _dep(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
        if user["role"] not in roles:
            raise forbidden("This area is restricted to municipal officials.")
        return user

    return _dep

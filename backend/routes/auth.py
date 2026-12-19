"""Auth routes: provider info, Google OAuth 2.0, dev login, logout, /me."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator

from backend.config import config
from backend.db.database import get_db
from backend.db.seed import DEMO_ACCOUNTS
from backend.lib.errors import AppError, bad_request, forbidden
from backend.lib.time_utils import parse_iso
from backend.middleware.auth import get_optional_user
from backend.middleware.rate_limit import auth_limiter, limit_with
from backend.services.auth import (
    OAUTH_STATE_COOKIE,
    SESSION_COOKIE,
    authenticate_password,
    build_google_authorize_url,
    create_oauth_state,
    create_session,
    delete_session_by_token,
    exchange_google_code,
    find_user_by_email,
    google_configured,
    sanitize_return_to,
    upsert_google_user,
    verify_oauth_state,
)
from backend.services.profile import get_profile

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session_cookie(res: Response, token: str, expires_at: str) -> None:
    dt = parse_iso(expires_at).astimezone(timezone.utc)
    max_age = max(0, int((dt - datetime.now(timezone.utc)).total_seconds()))
    res.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=config.is_prod,
        path="/",
        max_age=max_age,
        expires=format_datetime(dt, usegmt=True),
    )


def _clear_session_cookie(res: Response) -> None:
    res.delete_cookie(key=SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=config.is_prod)


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "username": user.get("username"),
        "role": user["role"],
        "avatarUrl": user["avatarUrl"],
        "createdAt": user["createdAt"],
    }


@router.get("/providers")
def get_providers() -> dict[str, Any]:
    dev_accounts: list[dict[str, Any]] = []
    if config.dev_auth:
        db = get_db()
        dev_accounts = [
            a for a in DEMO_ACCOUNTS
            if db.execute("SELECT 1 FROM users WHERE email = ?", (a["email"],)).fetchone()
        ]
    return {
        "google": google_configured(),
        "dev": config.dev_auth,
        "municipalPasswordLogin": True,
        "devAccounts": dev_accounts,
    }


@router.get("/google", dependencies=[Depends(limit_with(auth_limiter))])
def google_login(next: str = "/") -> RedirectResponse:
    if not google_configured():
        return RedirectResponse(f"{config.app_url}/login?error=google_not_configured", status_code=302)
    return_to = sanitize_return_to(next)
    state = create_oauth_state(return_to)
    res = RedirectResponse(build_google_authorize_url(state), status_code=302)
    res.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        httponly=True,
        samesite="lax",
        secure=config.is_prod,
        path="/api/auth",
        max_age=10 * 60,
    )
    return res


@router.get("/google/callback", dependencies=[Depends(limit_with(auth_limiter))])
async def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str | None = None,
) -> RedirectResponse:
    def login_error(err_code: str) -> RedirectResponse:
        r = RedirectResponse(f"{config.app_url}/login?error={quote(err_code, safe='')}", status_code=302)
        r.delete_cookie(key=OAUTH_STATE_COOKIE, path="/api/auth")
        return r

    state_cookie = request.cookies.get(OAUTH_STATE_COOKIE)
    if error is not None:
        return login_error("google_cancelled")
    if not code or not state or state != state_cookie:
        return login_error("oauth_state_mismatch")
    return_to = verify_oauth_state(state)
    if return_to is None:
        return login_error("oauth_state_expired")

    try:
        info = await exchange_google_code(code)
        user = upsert_google_user(info)
        session = create_session(user["id"])
    except Exception as err:
        print(f"[auth] Google callback failed: {err}")
        return login_error("google_failed")

    res = RedirectResponse(f"{config.app_url}{return_to}", status_code=302)
    res.delete_cookie(key=OAUTH_STATE_COOKIE, path="/api/auth")
    _set_session_cookie(res, session["token"], session["expiresAt"])
    return res


class DevLoginBody(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address")
        return cleaned


@router.post("/dev-login", dependencies=[Depends(limit_with(auth_limiter))])
def dev_login(body: DevLoginBody, response: Response) -> dict[str, Any]:
    if not config.dev_auth:
        raise forbidden("Development sign-in is disabled on this server.")
    allowed = any(a["email"] == body.email for a in DEMO_ACCOUNTS)
    user = find_user_by_email(body.email) if allowed else None
    if not user:
        raise AppError(
            404,
            "dev_account_not_found",
            'Demo account not found. Run "python -m backend.db.seed --demo" to create demo accounts.',
        )
    session = create_session(user["id"])
    _set_session_cookie(response, session["token"], session["expiresAt"])
    return {"user": _public_user(user), "profile": get_profile(user["id"])}


class LoginBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def _clean_identifier(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not cleaned:
            raise ValueError("Enter your username or email address.")
        return cleaned


def _municipal_credentials_valid(username: str, password: str) -> bool:
    import hmac

    expected_user = config.municipal_admin.username
    expected_pass = config.municipal_admin.password
    valid_user = hmac.compare_digest(username.strip().lower(), expected_user.strip().lower())
    valid_pass = hmac.compare_digest(password, expected_pass)
    return valid_user and valid_pass


@router.post("/login", dependencies=[Depends(limit_with(auth_limiter))])
def password_login(body: LoginBody, response: Response) -> dict[str, Any]:
    user = authenticate_password(body.email, body.password)
    if not user and _municipal_credentials_valid(body.email, body.password):
        user = _ensure_municipal_admin_user()
    if not user:
        raise AppError(401, "invalid_credentials", "Invalid username/email or password.")
    session = create_session(user["id"])
    _set_session_cookie(response, session["token"], session["expiresAt"])
    return {"user": _public_user(user), "profile": get_profile(user["id"])}


class MunicipalLoginBody(BaseModel):
    username: str
    password: str


def _ensure_municipal_admin_user() -> dict[str, Any]:
    db = get_db()
    email = "admin@aawaz.demo"
    user = find_user_by_email(email)
    if user:
        return user
    from backend.lib.time_utils import now_iso

    kathmandu = db.execute(
        """SELECT m.id FROM municipalities m JOIN districts d ON d.id = m.district_id
           WHERE d.name = 'Kathmandu' AND m.name = 'Kathmandu' LIMIT 1"""
    ).fetchone()
    mun_id = int(kathmandu["id"]) if kathmandu else None
    now = now_iso()
    cur = db.execute(
        "INSERT INTO users (email, email_verified, role, municipality_id, created_at, last_login_at) VALUES (?, 1, 'admin', ?, ?, ?)",
        (email, mun_id, now, now),
    )
    uid = int(cur.lastrowid)
    return {
        "id": uid,
        "email": email,
        "username": None,
        "role": "admin",
        "municipalityId": mun_id,
        "avatarUrl": None,
        "createdAt": now,
    }


@router.post("/municipal-login", dependencies=[Depends(limit_with(auth_limiter))])
def municipal_login(body: MunicipalLoginBody, response: Response) -> dict[str, Any]:
    if not _municipal_credentials_valid(body.username, body.password):
        raise AppError(401, "invalid_credentials", "Invalid municipal username or password.")

    user = _ensure_municipal_admin_user()
    session = create_session(user["id"])
    _set_session_cookie(response, session["token"], session["expiresAt"])
    return {"user": _public_user(user), "profile": get_profile(user["id"])}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        delete_session_by_token(token)
    _clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def get_me(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    if not user:
        return {"user": None, "profile": None}
    return {"user": _public_user(user), "profile": get_profile(user["id"])}


_ = bad_request

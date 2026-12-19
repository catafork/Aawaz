"""Session authentication and Google OAuth 2.0 flow."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from backend.config import config
from backend.db.database import get_db
from backend.lib.ids import random_token, sha256
from backend.lib.time_utils import iso_plus_days, now_iso

SESSION_COOKIE = "aawaz_session"
OAUTH_STATE_COOKIE = "aawaz_oauth_state"


def _to_auth_user(row: Any) -> dict[str, Any]:
    keys = row.keys() if hasattr(row, "keys") else ()
    return {
        "id": row["id"],
        "email": row["email"],
        "username": row["username"] if "username" in keys else None,
        "role": row["role"],
        "municipalityId": row["municipality_id"],
        "avatarUrl": row["avatar_url"],
        "createdAt": row["created_at"],
    }


def create_session(user_id: int) -> dict[str, str]:
    db = get_db()
    token = random_token(32)
    now = now_iso()
    expires_at = iso_plus_days(config.session_ttl_days)
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (sha256(token), user_id, now, expires_at),
    )
    db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, user_id))
    return {"token": token, "expiresAt": expires_at}


def get_user_by_session_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = sha256(token)
    row = get_db().execute(
        """SELECT u.id, u.google_sub, u.email, u.username, u.email_verified, u.role, u.municipality_id, u.avatar_url, u.created_at
           FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ?""",
        (token_hash, now_iso()),
    ).fetchone()
    if not row:
        return None
    return {"user": _to_auth_user(row), "tokenHash": token_hash}


def delete_session_by_token(token: str) -> None:
    if not token:
        return
    get_db().execute("DELETE FROM sessions WHERE token_hash = ?", (sha256(token),))


def google_configured() -> bool:
    return bool(config.google.client_id and config.google.client_secret)


def sanitize_return_to(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def create_oauth_state(return_to: str) -> str:
    safe_return = sanitize_return_to(return_to)
    payload_obj = {"n": random_token(16), "r": safe_return, "t": int(time.time() * 1000)}
    payload = _b64url_encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    sig = _b64url_encode(hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_oauth_state(value: str | None) -> str | None:
    if not value or "." not in value:
        return None
    parts = value.split(".", 1)
    payload, signature = parts[0], parts[1]
    if not payload or not signature:
        return None
    expected = _b64url_encode(hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        parsed = json.loads(_b64url_decode(payload).decode("utf-8"))
        t = parsed.get("t")
        if not t or int(time.time() * 1000) - int(t) > 10 * 60_000:
            return None
        return sanitize_return_to(parsed.get("r", "/"))
    except Exception:
        return None


def build_google_authorize_url(state: str) -> str:
    params = urlencode({
        "client_id": config.google.client_id,
        "redirect_uri": config.google.redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
        "access_type": "online",
    })
    return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"


async def exchange_google_code(code: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": config.google.client_id,
                "client_secret": config.google.client_secret,
                "redirect_uri": config.google.redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        token_data = token_res.json() if token_res.content else {}
        if not token_res.is_success or not token_data.get("access_token"):
            msg = token_data.get("error_description") or token_data.get("error") or f"Google token exchange failed ({token_res.status_code})"
            raise RuntimeError(msg)

        info_res = await client.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {token_data['access_token']}"},
            timeout=10.0,
        )
        if not info_res.is_success:
            raise RuntimeError(f"Google userinfo request failed ({info_res.status_code})")
        info = info_res.json()
        if not info.get("sub") or not info.get("email"):
            raise RuntimeError("Google account did not return an email address")
        return info


def upsert_google_user(info: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    now = now_iso()
    verified = 1 if info.get("email_verified") else 0
    avatar = info.get("picture")

    by_sub = db.execute("SELECT * FROM users WHERE google_sub = ?", (info["sub"],)).fetchone()
    if by_sub:
        db.execute(
            "UPDATE users SET email = ?, email_verified = ?, avatar_url = ?, last_login_at = ? WHERE id = ?",
            (info["email"], verified, avatar, now, by_sub["id"]),
        )
        user = _to_auth_user(by_sub)
        user["email"] = info["email"]
        user["avatarUrl"] = avatar
        return user

    by_email = db.execute("SELECT * FROM users WHERE email = ?", (info["email"],)).fetchone()
    if by_email:
        db.execute(
            "UPDATE users SET google_sub = ?, email_verified = ?, avatar_url = ?, last_login_at = ? WHERE id = ?",
            (info["sub"], verified, avatar, now, by_email["id"]),
        )
        user = _to_auth_user(by_email)
        user["avatarUrl"] = avatar
        return user

    cur = db.execute(
        "INSERT INTO users (google_sub, email, email_verified, role, avatar_url, created_at, last_login_at) VALUES (?, ?, ?, 'citizen', ?, ?, ?)",
        (info["sub"], info["email"], verified, avatar, now, now),
    )
    return {
        "id": int(cur.lastrowid),
        "email": info["email"],
        "username": None,
        "role": "citizen",
        "municipalityId": None,
        "avatarUrl": avatar,
        "createdAt": now,
    }


def find_user_by_email(email: str) -> dict[str, Any] | None:
    row = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return _to_auth_user(row) if row else None


_PASSWORD_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    import secrets

    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), _PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${_PASSWORD_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, iterations, salt, expected_hex = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(iterations))
        return hmac.compare_digest(digest.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def authenticate_password(identifier: str, password: str) -> dict[str, Any] | None:
    """Sign in with either an email address or a username."""
    cleaned = identifier.strip().lower()
    if not cleaned:
        return None
    row = get_db().execute(
        "SELECT * FROM users WHERE lower(email) = ? OR lower(username) = ? LIMIT 1",
        (cleaned, cleaned),
    ).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return None
    return _to_auth_user(row)

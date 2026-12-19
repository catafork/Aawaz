"""Pytest configuration with isolated temporary SQLite DB and uploads dir."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

# Configure isolated paths BEFORE importing backend.config / backend.main
_TEMP_DIR = Path(tempfile.mkdtemp(prefix="aawaz-pytest-"))
_DB_PATH = _TEMP_DIR / "test.db"
_UPLOAD_DIR = _TEMP_DIR / "uploads"

import os

os.environ["NODE_ENV"] = "test"
os.environ["DATABASE_PATH"] = str(_DB_PATH)
os.environ["UPLOAD_DIR"] = str(_UPLOAD_DIR)
os.environ["DEV_AUTH"] = "true"
os.environ.pop("AI_API_KEY", None)
os.environ.pop("DEEPGRAM_API_KEY", None)
os.environ.pop("AZURE_TRANSLATOR_KEY", None)
os.environ.pop("GOOGLE_CLIENT_ID", None)
os.environ.pop("GOOGLE_CLIENT_SECRET", None)

from backend.db.database import close_db, get_db
from backend.db.seed import seed_demo_data
from backend.main import create_app
from backend.services.auth import SESSION_COOKIE, create_session
from backend.lib.time_utils import now_iso


@pytest.fixture(scope="session", autouse=True)
def seeded_db():
    seed_demo_data()
    yield
    close_db()
    shutil.rmtree(_TEMP_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


def login_as(app, email: str) -> tuple[TestClient, int]:
    c = TestClient(app)
    res = c.post("/api/auth/dev-login", json={"email": email})
    assert res.status_code == 200, res.text
    return c, int(res.json()["user"]["id"])


def create_user_with_session(app, *, email: str, role: str = "citizen", municipality_id: int | None = None) -> tuple[TestClient, int]:
    db = get_db()
    cur = db.execute(
        "INSERT INTO users (email, email_verified, role, municipality_id, created_at) VALUES (?, 1, ?, ?, ?)",
        (email, role, municipality_id, now_iso()),
    )
    uid = int(cur.lastrowid)
    sess = create_session(uid)
    c = TestClient(app)
    c.cookies.set(SESSION_COOKIE, sess["token"])
    return c, uid


KATHMANDU = {"provinceId": 3, "districtId": 5, "municipalityId": 5, "wardId": 5016}
POKHARA = {"provinceId": 4, "districtId": 1, "municipalityId": 1, "wardId": 1001}
DEMO = {
    "citizen": "citizen@aawaz.demo",
    "sita": "sita@aawaz.demo",
    "bikash": "bikash@aawaz.demo",
    "nisha": "nisha@aawaz.demo",
    "ramesh": "ramesh@aawaz.demo",
    "puja": "puja@aawaz.demo",
    "officer": "officer@aawaz.demo",
    "admin": "admin@aawaz.demo",
}

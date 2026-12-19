"""Idempotent, daily-capped XP ledger service."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.db.database import get_db
from backend.domain.constants import XP_DAILY_CAP
from backend.lib.time_utils import now_iso, start_of_nepal_day, to_iso_z


def award_xp(user_id: int, amount: int, reason: str, ref_type: str, ref_id: str) -> dict[str, object]:
    db = get_db()
    day_start = to_iso_z(start_of_nepal_day(datetime.now(timezone.utc)))

    existing = db.execute(
        "SELECT 1 FROM xp_transactions WHERE user_id = ? AND reason = ? AND ref_type = ? AND ref_id = ?",
        (user_id, reason, ref_type, ref_id),
    ).fetchone()
    if existing:
        return {"awarded": 0, "capped": False, "duplicate": True}

    earned_row = db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM xp_transactions WHERE user_id = ? AND created_at >= ?",
        (user_id, day_start),
    ).fetchone()
    remaining = max(0, XP_DAILY_CAP - int(earned_row["total"]))
    credit = min(amount, remaining)
    if credit <= 0:
        return {"awarded": 0, "capped": True, "duplicate": False}

    cur = db.execute(
        "INSERT OR IGNORE INTO xp_transactions (user_id, amount, reason, ref_type, ref_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, credit, reason, ref_type, ref_id, now_iso()),
    )
    if cur.rowcount == 0:
        return {"awarded": 0, "capped": False, "duplicate": True}
    return {"awarded": credit, "capped": credit < amount, "duplicate": False}


def xp_earned_today(user_id: int, now: datetime | None = None) -> int:
    day_start = to_iso_z(start_of_nepal_day(now))
    row = get_db().execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM xp_transactions WHERE user_id = ? AND created_at >= ?",
        (user_id, day_start),
    ).fetchone()
    return int(row["total"])

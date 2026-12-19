"""Monthly Local Heroes leaderboard and user XP summary."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.db.database import get_db
from backend.domain.constants import XP_DAILY_CAP, XP_REASON_LABELS
from backend.lib.time_utils import (
    nepal_month_key,
    next_nepal_month_start,
    start_of_nepal_day,
    start_of_nepal_month,
    to_iso_z,
)
from .xp import xp_earned_today

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def month_label(now: datetime | None = None) -> str:
    key = nepal_month_key(now)
    y, m = (int(p) for p in key.split("-"))
    return f"{MONTH_NAMES[m - 1]} {y}"


def _monthly_totals(start_iso: str, end_exclusive_iso: str) -> list[dict[str, Any]]:
    rows = get_db().execute(
        """SELECT x.user_id AS userId, cp.public_display_name AS displayName, m.name AS municipalityName, SUM(x.amount) AS xp
           FROM xp_transactions x
           JOIN users u ON u.id = x.user_id AND u.role = 'citizen'
           JOIN citizen_profiles cp ON cp.user_id = x.user_id
           JOIN municipalities m ON m.id = cp.municipality_id
           WHERE x.created_at >= ? AND x.created_at < ?
           GROUP BY x.user_id
           HAVING SUM(x.amount) > 0
           ORDER BY xp DESC, MIN(x.created_at) ASC, x.user_id ASC""",
        (start_iso, end_exclusive_iso),
    ).fetchall()
    return [dict(r) for r in rows]


def get_monthly_leaderboard(limit: int = 50, now: datetime | None = None) -> dict[str, Any]:
    start = to_iso_z(start_of_nepal_month(now))
    end = to_iso_z(next_nepal_month_start(now))
    rows = _monthly_totals(start, end)
    entries = [
        {
            "rank": idx + 1,
            "displayName": r["displayName"],
            "municipalityName": r["municipalityName"],
            "xp": r["xp"],
        }
        for idx, r in enumerate(rows[:limit])
    ]
    return {
        "month": nepal_month_key(now),
        "monthLabel": month_label(now),
        "totalParticipants": len(rows),
        "entries": entries,
    }


def get_user_xp_summary(user_id: int, now: datetime | None = None) -> dict[str, Any]:
    db = get_db()
    start = to_iso_z(start_of_nepal_month(now))
    end = to_iso_z(next_nepal_month_start(now))

    total_row = db.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM xp_transactions WHERE user_id = ?", (user_id,)).fetchone()
    month_row = db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM xp_transactions WHERE user_id = ? AND created_at >= ? AND created_at < ?",
        (user_id, start, end),
    ).fetchone()

    monthly_rank: int | None = None
    if int(month_row["total"]) > 0:
        rows = _monthly_totals(start, end)
        for idx, r in enumerate(rows):
            if r["userId"] == user_id:
                monthly_rank = idx + 1
                break

    tx_rows = db.execute(
        "SELECT id, amount, reason, ref_type, ref_id, created_at FROM xp_transactions WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 50",
        (user_id,),
    ).fetchall()
    transactions = [
        {
            "id": r["id"],
            "amount": r["amount"],
            "reason": r["reason"],
            "reasonLabel": XP_REASON_LABELS.get(r["reason"], r["reason"]),
            "refType": r["ref_type"],
            "refId": r["ref_id"],
            "createdAt": r["created_at"],
        }
        for r in tx_rows
    ]

    return {
        "totalXp": int(total_row["total"]),
        "monthXp": int(month_row["total"]),
        "todayXp": xp_earned_today(user_id, now),
        "dailyCap": XP_DAILY_CAP,
        "monthlyRank": monthly_rank,
        "month": nepal_month_key(now),
        "monthLabel": month_label(now),
        "todayStart": to_iso_z(start_of_nepal_day(now)),
        "transactions": transactions,
    }

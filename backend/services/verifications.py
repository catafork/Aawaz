"""Community verifications with anti-abuse protections."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from backend.db.database import get_db, is_unique_violation
from backend.domain.constants import (
    OPEN_STATUSES,
    XP_RESOLUTION_CONFIRMED,
    XP_VERIFICATION_DAILY_LIMIT,
    XP_VERIFICATION_VALIDATED,
)
from backend.lib.errors import bad_request, conflict, forbidden, not_found, too_many
from backend.lib.time_utils import now_iso, start_of_nepal_day, to_iso_z
from .images import process_and_store_image, remove_stored_file
from .reports import get_report_detail, get_report_row
from .xp import award_xp

BURST_WINDOW_MINUTES = 10
BURST_THRESHOLD = 3


def _log_abuse_flag(user_id: int, kind: str, detail: str) -> None:
    get_db().execute(
        "INSERT INTO abuse_flags (user_id, kind, detail, created_at) VALUES (?, ?, ?, ?)",
        (user_id, kind, detail, now_iso()),
    )


def submit_verification(actor: dict[str, Any], report_id: str, data: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    report = get_report_row(report_id)
    if not report:
        raise not_found("Report not found.")
    if report["citizen_id"] == actor["id"]:
        raise forbidden("You cannot verify your own report.")

    action = data["action"]
    is_open = report["status"] in OPEN_STATUSES
    if action == "confirm" and not is_open:
        raise conflict("invalid_action", "This report is no longer open, so it cannot be confirmed as an existing issue.")
    if action == "resolved" and report["status"] != "resolved":
        raise conflict("invalid_action", "You can only confirm the fix once the municipality has marked this report as resolved.")
    if action == "disputed" and report["status"] not in ("resolved", "in_progress"):
        raise conflict("invalid_action", "You can only dispute a report that is in progress or marked resolved.")

    dup_target = data.get("duplicateOfReportId")
    if action == "duplicate":
        if not is_open:
            raise conflict("invalid_action", "Duplicates can only be reported for open incidents.")
        if not dup_target or dup_target == report_id:
            raise bad_request("duplicate_target_required", "Choose the existing report that this incident duplicates.")
        target = get_report_row(dup_target)
        if not target or target["municipality_id"] != report["municipality_id"] or target["status"] in ("rejected", "duplicate"):
            raise bad_request("invalid_duplicate_target", "The selected report is not a valid duplicate target in this municipality.")

    note = data["note"].strip()[:500] if isinstance(data.get("note"), str) and data["note"].strip() else None
    now = datetime.now(timezone.utc)
    now_str = to_iso_z(now)
    day_start = to_iso_z(start_of_nepal_day(now))

    if db.execute("SELECT id FROM verifications WHERE report_id = ? AND user_id = ?", (report_id, actor["id"])).fetchone():
        raise conflict("already_verified", "You have already contributed a verification for this report.")

    today_count = int(
        db.execute("SELECT COUNT(*) AS c FROM verifications WHERE user_id = ? AND created_at >= ?", (actor["id"], day_start)).fetchone()["c"]
    )
    if today_count >= XP_VERIFICATION_DAILY_LIMIT:
        _log_abuse_flag(
            actor["id"],
            "verification_daily_limit",
            f"Attempted verification #{today_count + 1} in one day (limit {XP_VERIFICATION_DAILY_LIMIT}).",
        )
        raise too_many(
            "verification_limit",
            f"You have reached the daily limit of {XP_VERIFICATION_DAILY_LIMIT} community verifications. Please come back tomorrow.",
        )

    burst_since = to_iso_z(now - timedelta(minutes=BURST_WINDOW_MINUTES))
    recent_count = int(
        db.execute("SELECT COUNT(*) AS c FROM verifications WHERE user_id = ? AND created_at >= ?", (actor["id"], burst_since)).fetchone()["c"]
    )
    if recent_count >= BURST_THRESHOLD:
        _log_abuse_flag(
            actor["id"],
            "verification_burst",
            f"{recent_count + 1} verifications within {BURST_WINDOW_MINUTES} minutes.",
        )

    evidence_filename: str | None = None
    if data.get("evidence"):
        processed = process_and_store_image(data["evidence"], f"verify-{report_id}", 0)
        evidence_filename = processed["filename"]

    try:
        cur = db.execute(
            """INSERT INTO verifications (report_id, user_id, action, note, evidence_image, duplicate_of_report_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (report_id, actor["id"], action, note, evidence_filename, dup_target if action == "duplicate" else None, now_str),
        )
        verification_id = int(cur.lastrowid)
    except Exception as err:
        if evidence_filename:
            remove_stored_file(evidence_filename)
        if is_unique_violation(err):
            raise conflict("already_verified", "You have already contributed a verification for this report.")
        raise

    xp_awarded = 0
    validated = report["status"] in ("under_review", "in_progress", "resolved")
    if action == "resolved" and report["status"] == "resolved":
        xp_awarded = int(award_xp(actor["id"], XP_RESOLUTION_CONFIRMED, "resolution_confirmed", "verification", str(verification_id))["awarded"])
    elif action == "confirm" and validated:
        xp_awarded = int(award_xp(actor["id"], XP_VERIFICATION_VALIDATED, "verification_validated", "verification", str(verification_id))["awarded"])

    return {"verificationId": verification_id, "xpAwarded": xp_awarded, "detail": get_report_detail(report_id, actor)}

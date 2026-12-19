"""Municipal dashboard overview, workflow transitions, and duplicate reviews."""

from __future__ import annotations

from typing import Any

from backend.db.database import get_db, with_transaction
from backend.domain.constants import (
    CATEGORIES,
    CATEGORY_LABELS,
    OPEN_STATUSES,
    SEVERITIES,
    STATUSES,
    STATUS_TRANSITIONS,
    XP_REPORT_VALIDATED,
    XP_VERIFICATION_VALIDATED,
)
from backend.lib.errors import bad_request, conflict, forbidden, not_found
from backend.lib.time_utils import now_iso
from .reports import get_report_detail, get_report_row
from .xp import award_xp


def _placeholders(n: int) -> str:
    return ", ".join("?" for _ in range(n))


def get_municipal_context(user: dict[str, Any]) -> dict[str, Any]:
    db = get_db()

    def to_option(mun_id: int) -> dict[str, Any] | None:
        row = db.execute(
            """SELECT m.id, m.name, m.name_ne AS nameNe, m.ward_count AS wardCount, d.name AS districtName,
                      (SELECT COUNT(*) FROM reports r WHERE r.municipality_id = m.id) AS reportCount
               FROM municipalities m JOIN districts d ON d.id = m.district_id WHERE m.id = ?""",
            (mun_id,),
        ).fetchone()
        return dict(row) if row else None

    if user["role"] == "officer":
        if not user.get("municipalityId"):
            raise forbidden("This officer account is not assigned to a municipality.")
        own = to_option(user["municipalityId"])
        if not own:
            raise forbidden("Assigned municipality could not be found.")
        return {"role": user["role"], "defaultMunicipalityId": own["id"], "municipalities": [own]}

    options = db.execute(
        """SELECT m.id, COUNT(r.id) AS reportCount FROM municipalities m JOIN reports r ON r.municipality_id = m.id
           GROUP BY m.id ORDER BY reportCount DESC, m.id ASC LIMIT 50"""
    ).fetchall()
    municipalities = [opt for o in options if (opt := to_option(o["id"])) is not None]
    default_id: int | None = municipalities[0]["id"] if municipalities else None
    if default_id is None:
        kathmandu = db.execute(
            """SELECT m.id FROM municipalities m JOIN districts d ON d.id = m.district_id
               WHERE d.name = 'Kathmandu' AND m.name = 'Kathmandu' LIMIT 1"""
        ).fetchone()
        if kathmandu:
            default_id = int(kathmandu["id"])
            fallback = to_option(default_id)
            if fallback:
                municipalities.append(fallback)
    return {"role": user["role"], "defaultMunicipalityId": default_id, "municipalities": municipalities}


def get_overview(municipality_id: int) -> dict[str, Any]:
    db = get_db()
    municipality = db.execute(
        """SELECT m.id, m.name, m.name_ne AS nameNe, m.ward_count AS wardCount, d.name AS districtName
           FROM municipalities m JOIN districts d ON d.id = m.district_id WHERE m.id = ?""",
        (municipality_id,),
    ).fetchone()
    if not municipality:
        raise not_found("Municipality not found.")

    open_sql = _placeholders(len(OPEN_STATUSES))
    totals = db.execute(
        f"""SELECT
              COUNT(*) AS total,
              COALESCE(SUM(CASE WHEN status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS pending,
              COALESCE(SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END), 0) AS resolved,
              COALESCE(SUM(CASE WHEN severity IN ('high','critical') AND status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS highPriority,
              COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
              COALESCE(SUM(CASE WHEN status = 'duplicate' THEN 1 ELSE 0 END), 0) AS duplicate,
              COALESCE(SUM(CASE WHEN ai_status IN ('pending','processing') THEN 1 ELSE 0 END), 0) AS aiPending,
              COALESCE(SUM(CASE WHEN is_demo = 1 THEN 1 ELSE 0 END), 0) AS demoCount,
              AVG(CASE WHEN status = 'resolved' AND resolved_at IS NOT NULL
                       THEN (julianday(resolved_at) - julianday(created_at)) * 24.0 END) AS avgResolutionHours
            FROM reports WHERE municipality_id = ?""",
        [*OPEN_STATUSES, *OPEN_STATUSES, municipality_id],
    ).fetchone()

    status_map = {
        r["status"]: r["count"]
        for r in db.execute("SELECT status, COUNT(*) AS count FROM reports WHERE municipality_id = ? GROUP BY status", (municipality_id,)).fetchall()
    }
    by_status = [{"status": s, "count": status_map.get(s, 0)} for s in STATUSES]

    cat_map = {
        r["category"]: (r["count"], r["open"])
        for r in db.execute(
            f"""SELECT category, COUNT(*) AS count, COALESCE(SUM(CASE WHEN status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS open
                FROM reports WHERE municipality_id = ? GROUP BY category""",
            [*OPEN_STATUSES, municipality_id],
        ).fetchall()
    }
    by_category = [
        {"category": c["key"], "label": c["label"], "count": cat_map.get(c["key"], (0, 0))[0], "open": cat_map.get(c["key"], (0, 0))[1]}
        for c in CATEGORIES
    ]

    sev_map = {
        r["severity"]: (r["count"], r["open"])
        for r in db.execute(
            f"""SELECT severity, COUNT(*) AS count, COALESCE(SUM(CASE WHEN status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS open
                FROM reports WHERE municipality_id = ? GROUP BY severity""",
            [*OPEN_STATUSES, municipality_id],
        ).fetchall()
    }
    by_severity = [{"severity": s, "count": sev_map.get(s, (0, 0))[0], "open": sev_map.get(s, (0, 0))[1]} for s in SEVERITIES]

    by_ward = [
        dict(r)
        for r in db.execute(
            f"""SELECT r.ward_id AS wardId, w.ward_number AS wardNumber, COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN r.status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS open,
                       COALESCE(SUM(CASE WHEN r.status = 'resolved' THEN 1 ELSE 0 END), 0) AS resolved
                FROM reports r JOIN wards w ON w.id = r.ward_id
                WHERE r.municipality_id = ?
                GROUP BY r.ward_id, w.ward_number ORDER BY total DESC, w.ward_number ASC""",
            [*OPEN_STATUSES, municipality_id],
        ).fetchall()
    ]

    by_department = [
        dict(r)
        for r in db.execute(
            f"""SELECT d.id AS departmentId, d.name, COUNT(r.id) AS total,
                       COALESCE(SUM(CASE WHEN r.status IN ({open_sql}) THEN 1 ELSE 0 END), 0) AS open
                FROM departments d LEFT JOIN reports r ON r.department_id = d.id
                WHERE d.municipality_id = ? GROUP BY d.id ORDER BY d.id""",
            [*OPEN_STATUSES, municipality_id],
        ).fetchall()
    ]

    recent = [
        {**dict(r), "categoryLabel": CATEGORY_LABELS.get(r["category"], r["category"])}
        for r in db.execute(
            """SELECT r.id, r.summary, r.category, r.severity, r.status, r.created_at AS createdAt, w.ward_number AS wardNumber
               FROM reports r JOIN wards w ON w.id = r.ward_id
               WHERE r.municipality_id = ? ORDER BY r.created_at DESC, r.id DESC LIMIT 6""",
            (municipality_id,),
        ).fetchall()
    ]

    decided = int(totals["resolved"]) + int(totals["rejected"]) + int(totals["duplicate"])
    avg_hours = totals["avgResolutionHours"]
    return {
        "municipality": dict(municipality),
        "stats": {
            "total": int(totals["total"]),
            "pending": int(totals["pending"]),
            "resolved": int(totals["resolved"]),
            "highPriority": int(totals["highPriority"]),
            "rejected": int(totals["rejected"]),
            "duplicate": int(totals["duplicate"]),
            "aiPending": int(totals["aiPending"]),
            "demoCount": int(totals["demoCount"]),
            "avgResolutionHours": round(float(avg_hours) * 10) / 10 if avg_hours is not None else None,
            "resolutionRate": round((int(totals["resolved"]) / decided) * 100) if decided > 0 else None,
        },
        "byStatus": by_status,
        "byCategory": by_category,
        "bySeverity": by_severity,
        "byWard": by_ward,
        "byDepartment": by_department,
        "recent": recent,
    }


def _assert_scope(actor: dict[str, Any], report: dict[str, Any]) -> None:
    if actor["role"] == "admin":
        return
    if actor["role"] != "officer" or actor.get("municipalityId") != report["municipality_id"]:
        raise forbidden("This report belongs to another municipality.")


def transition_report_status(actor: dict[str, Any], report_id: str, data: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    report = get_report_row(report_id)
    if not report:
        raise not_found("Report not found.")
    _assert_scope(actor, report)

    from_status = report["status"]
    to_status = data["status"]
    if from_status == to_status:
        raise bad_request("same_status", "The report is already in that status.")
    if to_status not in STATUS_TRANSITIONS.get(from_status, ()):
        raise conflict("invalid_transition", f'A report cannot move from "{from_status}" to "{to_status}".')

    note = data["note"].strip()[:1000] if isinstance(data.get("note"), str) and data["note"].strip() else None
    resolution_note = (
        data["resolutionNote"].strip()[:1000]
        if isinstance(data.get("resolutionNote"), str) and data["resolutionNote"].strip()
        else None
    )

    if to_status == "resolved" and (not resolution_note or len(resolution_note) < 3):
        raise bad_request("resolution_note_required", "Add a short resolution note describing what was fixed.")
    if to_status in ("rejected", "duplicate") and not note:
        raise bad_request("note_required", f"Add a note explaining why this report is being marked as {to_status}.")

    department_id = report["department_id"]
    if data.get("departmentId") is not None:
        dept = db.execute(
            "SELECT id FROM departments WHERE id = ? AND municipality_id = ?",
            (data["departmentId"], report["municipality_id"]),
        ).fetchone()
        if not dept:
            raise bad_request("invalid_department", "The selected department does not belong to this municipality.")
        department_id = data["departmentId"]

    now = now_iso()
    history_note = (
        note
        or (
            resolution_note if to_status == "resolved"
            else "Work started by the responsible department" if to_status == "in_progress"
            else "Taken under review by the municipality" if to_status == "under_review"
            else None
        )
    )

    with with_transaction() as conn:
        conn.execute(
            "UPDATE reports SET status = ?, department_id = ?, resolution_note = ?, resolved_at = ?, updated_at = ? WHERE id = ?",
            (
                to_status,
                department_id,
                resolution_note if to_status == "resolved" else None,
                now if to_status == "resolved" else None,
                now,
                report_id,
            ),
        )
        conn.execute(
            "INSERT INTO report_status_history (report_id, from_status, to_status, changed_by, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (report_id, from_status, to_status, actor["id"], history_note, now),
        )
        if to_status in ("under_review", "in_progress", "resolved"):
            award_xp(report["citizen_id"], XP_REPORT_VALIDATED, "report_validated", "report", report_id)

    if to_status == "resolved":
        confirmers = db.execute(
            "SELECT id, user_id FROM verifications WHERE report_id = ? AND action = 'confirm'",
            (report_id,),
        ).fetchall()
        for v in confirmers:
            award_xp(v["user_id"], XP_VERIFICATION_VALIDATED, "verification_validated", "verification", str(v["id"]))

    return get_report_detail(report_id, actor)


def review_duplicate(actor: dict[str, Any], report_id: str, duplicate_row_id: int, action: str) -> dict[str, Any]:
    db = get_db()
    dup = db.execute(
        """SELECT id, report_id, duplicate_of_report_id, status FROM report_duplicates
           WHERE id = ? AND (report_id = ? OR duplicate_of_report_id = ?)""",
        (duplicate_row_id, report_id, report_id),
    ).fetchone()
    if not dup:
        raise not_found("Duplicate suggestion not found.")

    newer = get_report_row(dup["report_id"])
    older = get_report_row(dup["duplicate_of_report_id"])
    if not newer or not older:
        raise not_found("Report not found.")
    _assert_scope(actor, newer)
    if dup["status"] != "suggested":
        raise conflict("already_reviewed", f"This suggestion was already {dup['status']}.")

    now = now_iso()
    if action == "dismiss":
        db.execute(
            "UPDATE report_duplicates SET status = 'dismissed', reviewed_by = ?, reviewed_at = ? WHERE id = ?",
            (actor["id"], now, dup["id"]),
        )
        return get_report_detail(report_id, actor)

    if newer["status"] not in OPEN_STATUSES:
        raise conflict("invalid_transition", f"Report {newer['id']} is already {newer['status']} and cannot be marked as a duplicate.")

    with with_transaction() as conn:
        conn.execute(
            "UPDATE report_duplicates SET status = 'confirmed', reviewed_by = ?, reviewed_at = ? WHERE id = ?",
            (actor["id"], now, dup["id"]),
        )
        conn.execute(
            "UPDATE reports SET status = 'duplicate', resolved_at = NULL, updated_at = ? WHERE id = ?",
            (now, newer["id"]),
        )
        conn.execute(
            "INSERT INTO report_status_history (report_id, from_status, to_status, changed_by, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (newer["id"], newer["status"], "duplicate", actor["id"], f"Confirmed duplicate of {older['id']}", now),
        )
        credited = conn.execute(
            "SELECT amount FROM xp_transactions WHERE user_id = ? AND reason = 'report_validated' AND ref_type = 'report' AND ref_id = ?",
            (newer["citizen_id"], newer["id"]),
        ).fetchone()
        if credited and int(credited["amount"]) > 0:
            conn.execute(
                """INSERT OR IGNORE INTO xp_transactions (user_id, amount, reason, ref_type, ref_id, created_at)
                   VALUES (?, ?, 'report_invalidated', 'report', ?, ?)""",
                (newer["citizen_id"], -int(credited["amount"]), newer["id"], now),
            )

    return get_report_detail(report_id, actor)

"""Report creation, idempotency, AI refinement DB helpers, detail, and queries."""

from __future__ import annotations

import json
from typing import Any

from backend.config import config
from backend.db.database import get_db, is_unique_violation, parse_json_column, with_transaction
from backend.domain.constants import CATEGORY_LABELS
from backend.lib.errors import AppError, bad_request, not_found
from backend.lib.ids import generate_report_id
from backend.lib.time_utils import iso_plus_days, now_iso
from .ai import llm_configured
from .duplicates import scan_for_duplicates
from .images import process_and_store_image, remove_stored_file, to_public_image_url
from .locations import is_valid_ward
from .rules import classify_with_rules
from .translation import translate_to_english


def get_report_row(report_id: str) -> dict[str, Any] | None:
    row = get_db().execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    return dict(row) if row else None


def get_department_id(municipality_id: int, key: str) -> int | None:
    row = get_db().execute(
        "SELECT id FROM departments WHERE municipality_id = ? AND key = ?",
        (municipality_id, key),
    ).fetchone()
    return int(row["id"]) if row else None


def _allocate_report_id() -> str:
    db = get_db()
    for _ in range(10):
        rid = generate_report_id()
        if not db.execute("SELECT 1 FROM reports WHERE id = ?", (rid,)).fetchone():
            return rid
    raise AppError(500, "id_generation_failed", "Could not allocate a report ID. Please try again.")


def _run_duplicate_scan_safe(report_id: str) -> None:
    try:
        scan_for_duplicates(report_id)
    except Exception as err:
        print(f"[duplicates] scan failed for {report_id}: {err}")


async def create_report(actor: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    existing = db.execute(
        "SELECT report_id FROM sync_records WHERE user_id = ? AND client_report_id = ?",
        (actor["id"], data["clientReportId"]),
    ).fetchone()
    if existing:
        return {"reportId": existing["report_id"], "created": False, "detail": get_report_detail(existing["report_id"], actor)}

    place = db.execute(
        """SELECT m.id AS municipalityId, m.name AS municipalityName, d.name AS districtName, w.ward_number AS wardNumber
           FROM municipalities m
           JOIN districts d ON d.id = m.district_id
           JOIN wards w ON w.municipality_id = m.id
           WHERE m.id = ? AND w.id = ?""",
        (data["municipalityId"], data["wardId"]),
    ).fetchone()
    if not place or not is_valid_ward(data["municipalityId"], data["wardId"]):
        raise bad_request("invalid_location", "The selected ward does not belong to the selected municipality.")

    translated_description: str | None = None
    translation_status = "not_needed"
    if data["language"] == "ne":
        translation = await translate_to_english(data["description"])
        translation_status = translation["status"]
        translated_description = translation["translatedText"]

    report_id = _allocate_report_id()
    stored_images: list[dict[str, Any]] = []
    try:
        for idx, img_bytes in enumerate(data.get("images") or []):
            processed = process_and_store_image(img_bytes, report_id, idx)
            stored_images.append(processed)

        baseline = classify_with_rules(
            description=data["description"],
            language=data["language"],
            translated_description=translated_description,
            category_hint=data.get("categoryHint"),
            ward_number=int(place["wardNumber"]),
            municipality_name=place["municipalityName"],
            image_count=len(stored_images),
        )
        department_id = get_department_id(int(place["municipalityId"]), baseline["departmentKey"])
        now = now_iso()
        ai_status = "pending" if llm_configured() else "completed"
        loc_source = (data.get("locationSource") or "manual") if (data.get("lat") is not None and data.get("lng") is not None) else None

        created = True
        with with_transaction() as conn:
            conn.execute(
                """INSERT INTO reports (id, citizen_id, description, language, translated_description, translation_status, summary,
                     category, severity, priority_score, status, department_id, municipality_id, ward_id, lat, lng, location_source,
                     location_accuracy_m, location_label, ai_status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    report_id, actor["id"], data["description"], data["language"], translated_description,
                    translation_status, baseline["summary"], baseline["category"], baseline["severity"],
                    baseline["priorityScore"], department_id, place["municipalityId"], data["wardId"],
                    data.get("lat"), data.get("lng"), loc_source, data.get("locationAccuracyM"),
                    data.get("locationLabel"), ai_status, now, now,
                ),
            )
            conn.execute(
                """INSERT INTO ai_analyses (report_id, engine, model, category, severity, priority_score, summary, department_key, entities, image_findings, reasoning, created_at)
                   VALUES (?, 'rules', NULL, ?, ?, ?, ?, ?, ?, '[]', ?, ?)""",
                (
                    report_id, baseline["category"], baseline["severity"], baseline["priorityScore"],
                    baseline["summary"], baseline["departmentKey"], json.dumps(baseline["entities"]),
                    baseline["reasoning"], now,
                ),
            )
            for idx, img in enumerate(stored_images):
                conn.execute(
                    "INSERT INTO report_images (report_id, filename, width, height, phash, sort_order) VALUES (?, ?, ?, ?, ?, ?)",
                    (report_id, img["filename"], img["width"], img["height"], img["phash"], idx),
                )
            conn.execute(
                "INSERT INTO report_status_history (report_id, from_status, to_status, changed_by, note, created_at) VALUES (?, NULL, ?, ?, ?, ?)",
                (report_id, "submitted", actor["id"], "Report submitted by citizen", now),
            )
            try:
                conn.execute(
                    "INSERT INTO sync_records (user_id, client_report_id, report_id, received_at) VALUES (?, ?, ?, ?)",
                    (actor["id"], data["clientReportId"], report_id, now),
                )
            except Exception as err:
                if is_unique_violation(err):
                    created = False
                else:
                    raise

        if not created:
            for img in stored_images:
                remove_stored_file(img["filename"])
            winner = db.execute(
                "SELECT report_id FROM sync_records WHERE user_id = ? AND client_report_id = ?",
                (actor["id"], data["clientReportId"]),
            ).fetchone()
            return {"reportId": winner["report_id"], "created": False, "detail": get_report_detail(winner["report_id"], actor)}

        _run_duplicate_scan_safe(report_id)
        return {"reportId": report_id, "created": True, "detail": get_report_detail(report_id, actor)}
    except Exception:
        for img in stored_images:
            if (config.upload_dir / img["filename"]).exists():
                if not db.execute("SELECT 1 FROM report_images WHERE filename = ?", (img["filename"],)).fetchone():
                    remove_stored_file(img["filename"])
        raise


def claim_for_refinement(report_id: str) -> bool:
    cur = get_db().execute(
        "UPDATE reports SET ai_status = 'processing', updated_at = ? WHERE id = ? AND ai_status = 'pending'",
        (now_iso(), report_id),
    )
    return cur.rowcount == 1


def get_refinement_input(report_id: str) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute(
        """SELECT r.*, w.ward_number AS ward_number, m.name AS municipality_name, d.name AS district_name
           FROM reports r
           JOIN wards w ON w.id = r.ward_id
           JOIN municipalities m ON m.id = r.municipality_id
           JOIN districts d ON d.id = m.district_id
           WHERE r.id = ?""",
        (report_id,),
    ).fetchone()
    if not row:
        return None
    baseline_row = db.execute("SELECT * FROM ai_analyses WHERE report_id = ?", (report_id,)).fetchone()
    if not baseline_row:
        return None

    image_rows = db.execute("SELECT filename FROM report_images WHERE report_id = ? ORDER BY sort_order, id", (report_id,)).fetchall()
    images: list[bytes] = []
    for img in image_rows:
        try:
            images.append((config.upload_dir / img["filename"]).read_bytes())
        except OSError:
            pass

    baseline = {
        "engine": baseline_row["engine"],
        "model": None,
        "category": baseline_row["category"],
        "severity": baseline_row["severity"],
        "priorityScore": baseline_row["priority_score"],
        "summary": baseline_row["summary"],
        "departmentKey": baseline_row["department_key"] or "general",
        "entities": parse_json_column(baseline_row["entities"], {"hazards": [], "urgencySignals": [], "language": row["language"]}),
        "imageFindings": parse_json_column(baseline_row["image_findings"], []),
        "reasoning": baseline_row["reasoning"] or "",
    }
    return {
        "description": row["description"],
        "language": row["language"],
        "translatedDescription": row["translated_description"],
        "categoryHint": None,
        "baseline": baseline,
        "wardNumber": row["ward_number"],
        "municipalityName": row["municipality_name"],
        "districtName": row["district_name"],
        "images": images,
    }


def mark_ai_failed(report_id: str) -> None:
    get_db().execute(
        "UPDATE reports SET ai_status = 'failed', updated_at = ? WHERE id = ? AND ai_status = 'processing'",
        (now_iso(), report_id),
    )


def apply_llm_analysis(report_id: str, output: dict[str, Any]) -> None:
    report = get_report_row(report_id)
    if not report:
        return
    department_id = get_department_id(int(report["municipality_id"]), output["departmentKey"])
    now = now_iso()
    with with_transaction() as conn:
        conn.execute(
            """UPDATE reports SET category = ?, severity = ?, priority_score = ?, summary = ?, department_id = COALESCE(?, department_id),
                 ai_status = 'completed', updated_at = ? WHERE id = ? AND ai_status = 'processing'""",
            (output["category"], output["severity"], output["priorityScore"], output["summary"], department_id, now, report_id),
        )
        conn.execute(
            """INSERT INTO ai_analyses (report_id, engine, model, category, severity, priority_score, summary, department_key, entities, image_findings, reasoning, created_at)
               VALUES (?, 'llm', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(report_id) DO UPDATE SET
                 engine = excluded.engine, model = excluded.model, category = excluded.category, severity = excluded.severity,
                 priority_score = excluded.priority_score, summary = excluded.summary, department_key = excluded.department_key,
                 entities = excluded.entities, image_findings = excluded.image_findings, reasoning = excluded.reasoning,
                 created_at = excluded.created_at""",
            (
                report_id, output["model"], output["category"], output["severity"], output["priorityScore"],
                output["summary"], output["departmentKey"], json.dumps(output["entities"]),
                json.dumps(output["imageFindings"]), output["reasoning"], now,
            ),
        )
    _run_duplicate_scan_safe(report_id)


def can_moderate_report(user: dict[str, Any] | None, report: dict[str, Any]) -> bool:
    if not user:
        return False
    if user["role"] == "admin":
        return True
    return user["role"] == "officer" and user.get("municipalityId") == report["municipality_id"]


def get_report_detail(report_id: str, viewer: dict[str, Any] | None) -> dict[str, Any]:
    db = get_db()
    base = db.execute(
        """SELECT r.*, w.ward_number AS ward_number, m.name AS municipality_name, d.name AS district_name, p.name AS province_name,
                  cp.public_display_name AS citizen_display_name,
                  dep.id AS dep_id, dep.key AS dep_key, dep.name AS dep_name
           FROM reports r
           JOIN wards w ON w.id = r.ward_id
           JOIN municipalities m ON m.id = r.municipality_id
           JOIN districts d ON d.id = m.district_id
           JOIN provinces p ON p.id = m.province_id
           LEFT JOIN citizen_profiles cp ON cp.user_id = r.citizen_id
           LEFT JOIN departments dep ON dep.id = r.department_id
           WHERE r.id = ?""",
        (report_id,),
    ).fetchone()
    if not base:
        raise not_found("Report not found.")

    images = [
        {"url": to_public_image_url(img["filename"]), "width": img["width"], "height": img["height"]}
        for img in db.execute(
            "SELECT filename, width, height FROM report_images WHERE report_id = ? ORDER BY sort_order, id",
            (report_id,),
        ).fetchall()
    ]

    ai_row = db.execute("SELECT * FROM ai_analyses WHERE report_id = ?", (report_id,)).fetchone()

    dup_rows = db.execute(
        """SELECT d.id, d.report_id, d.duplicate_of_report_id, d.score, d.reasons, d.status, d.created_at,
                  o.summary AS other_summary, o.status AS other_status, o.created_at AS other_created_at
           FROM report_duplicates d
           JOIN reports o ON o.id = CASE WHEN d.report_id = ? THEN d.duplicate_of_report_id ELSE d.report_id END
           WHERE d.report_id = ? OR d.duplicate_of_report_id = ?
           ORDER BY d.score DESC, d.id DESC""",
        (report_id, report_id, report_id),
    ).fetchall()

    verification_rows = db.execute(
        """SELECT v.id, v.action, v.note, v.evidence_image, v.duplicate_of_report_id, v.created_at, v.user_id,
                  cp.public_display_name AS display_name
           FROM verifications v LEFT JOIN citizen_profiles cp ON cp.user_id = v.user_id
           WHERE v.report_id = ? ORDER BY v.created_at DESC, v.id DESC LIMIT 60""",
        (report_id,),
    ).fetchall()

    counts = {"confirm": 0, "resolved": 0, "disputed": 0, "duplicate": 0}
    for v in verification_rows:
        counts[v["action"]] += 1

    history_rows = db.execute(
        """SELECT h.id, h.from_status, h.to_status, h.note, h.created_at, u.role AS actor_role, cp.public_display_name AS actor_name
           FROM report_status_history h
           LEFT JOIN users u ON u.id = h.changed_by
           LEFT JOIN citizen_profiles cp ON cp.user_id = h.changed_by
           WHERE h.report_id = ? ORDER BY h.created_at ASC, h.id ASC""",
        (report_id,),
    ).fetchall()

    history = []
    for h in history_rows:
        role = h["actor_role"]
        actor_label = (
            "Municipal officer" if role == "officer"
            else "Platform admin" if role == "admin"
            else (h["actor_name"] or "Citizen") if role == "citizen"
            else "Aawaz"
        )
        history.append({
            "id": h["id"],
            "fromStatus": h["from_status"],
            "toStatus": h["to_status"],
            "note": h["note"],
            "actor": actor_label,
            "createdAt": h["created_at"],
        })

    my_action = None
    if viewer:
        for v in verification_rows:
            if v["user_id"] == viewer["id"]:
                my_action = v["action"]
                break

    base_dict = dict(base)
    return {
        "id": base["id"],
        "description": base["description"],
        "language": base["language"],
        "translatedDescription": base["translated_description"],
        "translationStatus": base["translation_status"],
        "summary": base["summary"],
        "category": base["category"],
        "categoryLabel": CATEGORY_LABELS.get(base["category"], base["category"]),
        "severity": base["severity"],
        "priorityScore": base["priority_score"],
        "status": base["status"],
        "createdAt": base["created_at"],
        "updatedAt": base["updated_at"],
        "resolvedAt": base["resolved_at"],
        "resolutionNote": base["resolution_note"],
        "isDemo": base["is_demo"] == 1,
        "location": {
            "lat": base["lat"],
            "lng": base["lng"],
            "source": base["location_source"],
            "accuracyM": base["location_accuracy_m"],
            "label": base["location_label"],
            "municipalityId": base["municipality_id"],
            "municipalityName": base["municipality_name"],
            "districtName": base["district_name"],
            "provinceName": base["province_name"],
            "wardId": base["ward_id"],
            "wardNumber": base["ward_number"],
        },
        "citizen": {"displayName": base["citizen_display_name"]},
        "images": images,
        "department": (
            {"id": base["dep_id"], "key": base["dep_key"], "name": base["dep_name"]}
            if base["dep_id"] is not None and base["dep_key"] and base["dep_name"]
            else None
        ),
        "ai": {
            "status": base["ai_status"],
            "engine": ai_row["engine"] if ai_row else None,
            "model": ai_row["model"] if ai_row else None,
            "suggestedDepartmentKey": ai_row["department_key"] if ai_row else None,
            "reasoning": ai_row["reasoning"] if ai_row else None,
            "entities": parse_json_column(ai_row["entities"], {}) if ai_row else {},
            "imageFindings": parse_json_column(ai_row["image_findings"], []) if ai_row else [],
            "analyzedAt": ai_row["created_at"] if ai_row else None,
        },
        "duplicates": [
            {
                "id": d["id"],
                "reportId": d["duplicate_of_report_id"] if d["report_id"] == report_id else d["report_id"],
                "score": d["score"],
                "reasons": parse_json_column(d["reasons"], []),
                "status": d["status"],
                "summary": d["other_summary"],
                "reportStatus": d["other_status"],
                "createdAt": d["other_created_at"],
            }
            for d in dup_rows
        ],
        "verifications": {
            "counts": counts,
            "total": len(verification_rows),
            "myAction": my_action,
            "items": [
                {
                    "id": v["id"],
                    "displayName": v["display_name"],
                    "action": v["action"],
                    "note": v["note"],
                    "evidenceImageUrl": to_public_image_url(v["evidence_image"]) if v["evidence_image"] else None,
                    "duplicateOfReportId": v["duplicate_of_report_id"],
                    "createdAt": v["created_at"],
                }
                for v in verification_rows
            ],
        },
        "history": history,
        "isOwner": bool(viewer and viewer["id"] == base["citizen_id"]),
        "canModerate": can_moderate_report(viewer, base_dict),
    }


LIST_SELECT = """
  SELECT r.id, r.summary, r.description, r.category, r.severity, r.priority_score AS priority_score, r.status,
         r.language, r.created_at, r.updated_at, r.resolved_at, r.lat, r.lng, r.ai_status, r.is_demo,
         r.municipality_id, r.ward_id, m.name AS municipality_name, d.name AS district_name, w.ward_number AS ward_number,
         cp.public_display_name AS citizen_display_name, dep.name AS department_name,
         (SELECT COUNT(*) FROM report_images i WHERE i.report_id = r.id) AS image_count,
         (SELECT filename FROM report_images i WHERE i.report_id = r.id ORDER BY i.sort_order, i.id LIMIT 1) AS first_image,
         (SELECT COUNT(*) FROM verifications v WHERE v.report_id = r.id) AS verification_count
  FROM reports r
  JOIN municipalities m ON m.id = r.municipality_id
  JOIN districts d ON d.id = m.district_id
  JOIN wards w ON w.id = r.ward_id
  LEFT JOIN citizen_profiles cp ON cp.user_id = r.citizen_id
  LEFT JOIN departments dep ON dep.id = r.department_id
"""


def _map_list_row(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "summary": row["summary"],
        "description": row["description"],
        "category": row["category"],
        "categoryLabel": CATEGORY_LABELS.get(row["category"], row["category"]),
        "severity": row["severity"],
        "priorityScore": row["priority_score"],
        "status": row["status"],
        "language": row["language"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "resolvedAt": row["resolved_at"],
        "lat": row["lat"],
        "lng": row["lng"],
        "aiStatus": row["ai_status"],
        "isDemo": row["is_demo"] == 1,
        "municipalityId": row["municipality_id"],
        "municipalityName": row["municipality_name"],
        "districtName": row["district_name"],
        "wardNumber": row["ward_number"],
        "wardId": row["ward_id"],
        "citizenDisplayName": row["citizen_display_name"],
        "departmentName": row["department_name"],
        "imageCount": row["image_count"],
        "imageUrl": to_public_image_url(row["first_image"]) if row["first_image"] else None,
        "verificationCount": row["verification_count"],
    }


def _escape_like(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_my_reports(user_id: int) -> list[dict[str, Any]]:
    rows = get_db().execute(
        f"{LIST_SELECT} WHERE r.citizen_id = ? ORDER BY r.created_at DESC, r.id DESC LIMIT 200",
        (user_id,),
    ).fetchall()
    return [_map_list_row(r) for r in rows]


def list_explore_reports(
    *,
    municipality_id: int | None,
    category: str | None,
    status: str,
    q: str | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    where = ["r.status NOT IN ('rejected', 'duplicate')"]
    params: list[Any] = []
    if municipality_id is not None:
        where.append("r.municipality_id = ?")
        params.append(municipality_id)
    if category:
        where.append("r.category = ?")
        params.append(category)
    if status == "open":
        where.append("r.status IN ('submitted','under_review','in_progress')")
    elif status == "resolved":
        where.append("r.status = 'resolved'")
    if q:
        where.append(
            r"(r.summary LIKE ? ESCAPE '\' OR r.description LIKE ? ESCAPE '\' OR r.translated_description LIKE ? ESCAPE '\' OR r.id LIKE ? ESCAPE '\')"
        )
        like = _escape_like(q)
        params.extend([like, like, like, like])

    where_sql = "WHERE " + " AND ".join(where)
    db = get_db()
    total = int(db.execute(f"SELECT COUNT(*) AS c FROM reports r {where_sql}", params).fetchone()["c"])
    rows = db.execute(
        f"{LIST_SELECT} {where_sql} ORDER BY r.created_at DESC, r.id DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return {"items": [_map_list_row(r) for r in rows], "total": total}


def list_municipal_reports(
    *,
    municipality_id: int | None,
    status: str | None,
    category: str | None,
    severity: str | None,
    ward_id: int | None,
    department_id: int | None,
    q: str | None,
    sort: str,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    where = ["1 = 1"]
    params: list[Any] = []
    if municipality_id is not None:
        where.append("r.municipality_id = ?")
        params.append(municipality_id)
    if status == "open":
        where.append("r.status IN ('submitted','under_review','in_progress')")
    elif status and status != "all":
        where.append("r.status = ?")
        params.append(status)
    if category:
        where.append("r.category = ?")
        params.append(category)
    if severity:
        where.append("r.severity = ?")
        params.append(severity)
    if ward_id is not None:
        where.append("r.ward_id = ?")
        params.append(ward_id)
    if department_id is not None:
        where.append("r.department_id = ?")
        params.append(department_id)
    if q:
        where.append(
            r"(r.summary LIKE ? ESCAPE '\' OR r.description LIKE ? ESCAPE '\' OR r.translated_description LIKE ? ESCAPE '\' OR r.id LIKE ? ESCAPE '\')"
        )
        like = _escape_like(q)
        params.extend([like, like, like, like])

    where_sql = "WHERE " + " AND ".join(where)
    if sort == "priority":
        order_sql = "ORDER BY CASE WHEN r.status IN ('resolved','rejected','duplicate') THEN 1 ELSE 0 END, r.priority_score DESC, r.created_at DESC"
    elif sort == "oldest":
        order_sql = "ORDER BY r.created_at ASC, r.id ASC"
    else:
        order_sql = "ORDER BY r.created_at DESC, r.id DESC"

    db = get_db()
    total = int(db.execute(f"SELECT COUNT(*) AS c FROM reports r {where_sql}", params).fetchone()["c"])
    rows = db.execute(
        f"{LIST_SELECT} {where_sql} {order_sql} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return {"items": [_map_list_row(r) for r in rows], "total": total}


def count_recent_reports_by_citizen(user_id: int, since_iso: str) -> int:
    row = get_db().execute(
        "SELECT COUNT(*) AS c FROM reports WHERE citizen_id = ? AND created_at >= ?",
        (user_id, since_iso),
    ).fetchone()
    return int(row["c"])


def report_window_start(days: int) -> str:
    return iso_plus_days(-days)

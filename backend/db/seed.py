"""Idempotent base administrative seeding and optional demo dataset."""

from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from backend.config import config
from backend.domain.constants import (
    DEPARTMENTS,
    XP_REPORT_VALIDATED,
    XP_RESOLUTION_CONFIRMED,
    XP_VERIFICATION_VALIDATED,
)
from backend.lib.ids import generate_report_id
from backend.lib.time_utils import now_iso, to_iso_z
from backend.services.auth import hash_password
from backend.services.rules import classify_with_rules
from .database import close_db, get_db, with_transaction

DEMO_PASSWORD = "aawaz123"

_admin_data_cache: dict[str, Any] | None = None


def load_admin_data() -> dict[str, Any]:
    global _admin_data_cache
    if _admin_data_cache is None:
        file_path = config.data_dir / "nepal-admin.json"
        _admin_data_cache = json.loads(file_path.read_text(encoding="utf-8"))
    return _admin_data_cache


def ward_id_for(municipality_id: int, ward_number: int) -> int:
    return municipality_id * 1000 + ward_number


def ensure_base_data() -> dict[str, bool]:
    """Seed the administrative hierarchy and simulated departments. Idempotent."""
    db = get_db()
    existing = db.execute("SELECT COUNT(*) AS c FROM provinces").fetchone()["c"]
    if existing > 0:
        return {"seeded": False}

    data = load_admin_data()
    with with_transaction() as conn:
        conn.executemany(
            "INSERT INTO provinces (id, name, name_ne) VALUES (?, ?, ?)",
            [(p["id"], p["name"], p["nameNe"]) for p in data["provinces"]],
        )
        conn.executemany(
            "INSERT INTO districts (id, province_id, name, name_ne) VALUES (?, ?, ?, ?)",
            [(d["id"], d["provinceId"], d["name"], d["nameNe"]) for d in data["districts"]],
        )
        mun_rows = []
        ward_rows = []
        dept_rows = []
        for m in data["municipalities"]:
            mun_rows.append(
                (m["id"], m["districtId"], m["provinceId"], m["name"], m["nameNe"], m["type"], m["wardCount"], m["lat"], m["lng"])
            )
            for w in range(1, m["wardCount"] + 1):
                ward_rows.append((ward_id_for(m["id"], w), m["id"], w))
            for dep in DEPARTMENTS:
                dept_rows.append((m["id"], dep["key"], dep["name"], dep["nameNe"]))

        conn.executemany(
            "INSERT INTO municipalities (id, district_id, province_id, name, name_ne, type, ward_count, lat, lng) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            mun_rows,
        )
        conn.executemany("INSERT INTO wards (id, municipality_id, ward_number) VALUES (?, ?, ?)", ward_rows)
        conn.executemany("INSERT INTO departments (municipality_id, key, name, name_ne) VALUES (?, ?, ?, ?)", dept_rows)

    return {"seeded": True}


DEMO_USERS = [
    {"key": "admin", "email": "admin@aawaz.demo", "role": "admin", "fullName": "Platform Administrator", "publicName": "Platform Admin", "wardNumber": 1},
    {"key": "officer", "email": "officer@aawaz.demo", "role": "officer", "fullName": "Kabita Adhikari", "publicName": "Ward Officer", "wardNumber": 1},
    {"key": "aarav", "email": "citizen@aawaz.demo", "role": "citizen", "fullName": "Aarav Shrestha", "publicName": "Aarav S.", "wardNumber": 16},
    {"key": "sita", "email": "sita@aawaz.demo", "role": "citizen", "fullName": "Sita Gurung", "publicName": "Sita G.", "wardNumber": 10},
    {"key": "bikash", "email": "bikash@aawaz.demo", "role": "citizen", "fullName": "Bikash Tamang", "publicName": "Bikash T.", "wardNumber": 32},
    {"key": "nisha", "email": "nisha@aawaz.demo", "role": "citizen", "fullName": "Nisha Maharjan", "publicName": "Nisha M.", "wardNumber": 16},
    {"key": "ramesh", "email": "ramesh@aawaz.demo", "role": "citizen", "fullName": "Ramesh Thapa", "publicName": "Ramesh T.", "wardNumber": 14},
    {"key": "puja", "email": "puja@aawaz.demo", "role": "citizen", "fullName": "Puja Rai", "publicName": "Puja R.", "wardNumber": 7},
]

DEMO_ACCOUNTS = [
    {
        "email": u["email"],
        "name": u["fullName"],
        "publicName": u["publicName"],
        "role": u["role"],
        "label": "Citizen" if u["role"] == "citizen" else ("Municipal officer (Kathmandu)" if u["role"] == "officer" else "Platform admin"),
    }
    for u in DEMO_USERS
]

DEMO_REPORTS = [
    {
        "reporter": "sita",
        "description": "Deep pothole near Koteshwor chowk on the main road. It fills with muddy water at night and two-wheelers swerve dangerously to avoid it. School children cross here every morning.",
        "hint": "road_damage",
        "wardNumber": 32,
        "lat": 27.6786,
        "lng": 85.3497,
        "locationLabel": "Koteshwor Chowk, main road",
        "hoursAgo": 52,
        "status": "in_progress",
        "verifications": [
            {"user": "bikash", "action": "confirm", "hoursAgo": 44, "note": "Passed by this morning, the pothole is still there and even wider."},
            {"user": "aarav", "action": "confirm", "hoursAgo": 30},
        ],
    },
    {
        "reporter": "bikash",
        "description": "Garbage has not been collected for more than a week near the Baneshwor vegetable market. Bags are piling up on the footpath and stray dogs are scattering it across the street.",
        "hint": "waste",
        "wardNumber": 10,
        "lat": 27.689,
        "lng": 85.337,
        "locationLabel": "Baneshwor vegetable market",
        "hoursAgo": 20,
        "status": "under_review",
        "verifications": [
            {"user": "nisha", "action": "confirm", "hoursAgo": 14, "note": "Same here, the smell is terrible in the evening."},
            {"user": "puja", "action": "confirm", "hoursAgo": 9},
        ],
    },
    {
        "reporter": "ramesh",
        "description": "The drain along the road in Kalanki is completely blocked with silt and plastic. Even a short rain floods the pedestrian path up to knee level.",
        "hint": "drainage",
        "wardNumber": 14,
        "lat": 27.6939,
        "lng": 85.2813,
        "locationLabel": "Kalanki, near the bus park",
        "hoursAgo": 76,
        "status": "in_progress",
        "verifications": [{"user": "sita", "action": "confirm", "hoursAgo": 60}],
    },
    {
        "reporter": "puja",
        "description": "The street light pole near Chabahil campus gate has been dark for two weeks. The whole lane is pitch dark at night and it feels unsafe for women walking home.",
        "hint": "street_lighting",
        "wardNumber": 7,
        "lat": 27.7172,
        "lng": 85.345,
        "locationLabel": "Chabahil, campus gate lane",
        "hoursAgo": 130,
        "status": "resolved",
        "resolutionNote": "Lamp and fuse replaced by the ward electrician on the evening of the inspection. Light tested working.",
        "verifications": [
            {"user": "aarav", "action": "confirm", "hoursAgo": 120},
            {"user": "nisha", "action": "confirm", "hoursAgo": 100},
            {"user": "aarav", "action": "resolved", "hoursAgo": 22, "note": "Walked past last night, the light is on now."},
        ],
    },
    {
        "reporter": "aarav",
        "description": "A large sinkhole has opened beside the road at the Balkhu bridge approach. The edge is crumbling and motorcycles are falling off. It is an accident risk at night.",
        "hint": "road_safety",
        "wardNumber": 13,
        "lat": 27.6833,
        "lng": 85.298,
        "locationLabel": "Balkhu bridge approach",
        "hoursAgo": 6,
        "status": "submitted",
        "verifications": [],
    },
    {
        "reporter": "nisha",
        "description": "The public toilet at Ratna Park is locked and the drinking water tap is broken. Families visiting the park have no place to use or wash.",
        "hint": "public_infrastructure",
        "wardNumber": 20,
        "lat": 27.7065,
        "lng": 85.315,
        "locationLabel": "Ratna Park",
        "hoursAgo": 2,
        "status": "submitted",
        "verifications": [],
    },
]


def ensure_demo_passwords() -> int:
    """Backfill passwords for seeded demo accounts that predate email/password login."""
    db = get_db()
    updated = 0
    for u in DEMO_USERS:
        cur = db.execute(
            "UPDATE users SET password_hash = ? WHERE email = ? AND password_hash IS NULL",
            (hash_password(DEMO_PASSWORD), u["email"]),
        )
        updated += cur.rowcount
    return updated


def _hours_ago_iso(hours: float) -> str:
    return to_iso_z(datetime.now(timezone.utc) - timedelta(hours=hours))


def _find_kathmandu_municipality_id() -> int:
    row = get_db().execute(
        """SELECT m.id AS id FROM municipalities m JOIN districts d ON d.id = m.district_id
           WHERE d.name = 'Kathmandu' AND m.name = 'Kathmandu' LIMIT 1"""
    ).fetchone()
    if not row:
        raise RuntimeError("Kathmandu Metropolitan City not found in administrative dataset")
    return int(row["id"])


def seed_demo_data() -> dict[str, Any]:
    """Seed demo accounts and reports for showcasing the product. Idempotent."""
    ensure_base_data()
    db = get_db()
    existing = db.execute("SELECT COUNT(*) AS c FROM reports WHERE is_demo = 1").fetchone()["c"]
    if existing > 0:
        return {"seeded": False, "users": 0, "reports": 0}

    municipality_id = _find_kathmandu_municipality_id()
    now = now_iso()
    user_ids: dict[str, int] = {}

    with with_transaction() as conn:
        for u in DEMO_USERS:
            found = conn.execute("SELECT id FROM users WHERE email = ?", (u["email"],)).fetchone()
            if found:
                user_ids[u["key"]] = int(found["id"])
                continue
            cur = conn.execute(
                "INSERT INTO users (email, email_verified, password_hash, role, municipality_id, created_at, last_login_at) VALUES (?, 1, ?, ?, ?, ?, ?)",
                (u["email"], hash_password(DEMO_PASSWORD), u["role"], None if u["role"] == "citizen" else municipality_id, now, now),
            )
            uid = int(cur.lastrowid)
            user_ids[u["key"]] = uid
            conn.execute(
                """INSERT INTO citizen_profiles (user_id, full_name, public_display_name, phone, province_id, district_id, municipality_id, ward_id, created_at, updated_at)
                   SELECT ?, ?, ?, NULL, m.province_id, m.district_id, m.id, ?, ?, ? FROM municipalities m WHERE m.id = ?""",
                (uid, u["fullName"], u["publicName"], ward_id_for(municipality_id, u["wardNumber"]), now, now, municipality_id),
            )

        municipality = conn.execute("SELECT name FROM municipalities WHERE id = ?", (municipality_id,)).fetchone()
        dept_rows = conn.execute("SELECT id, key FROM departments WHERE municipality_id = ?", (municipality_id,)).fetchall()
        dept_by_key = {d["key"]: int(d["id"]) for d in dept_rows}

        for r in DEMO_REPORTS:
            reporter_id = user_ids[r["reporter"]]
            analysis = classify_with_rules(
                description=r["description"],
                language="en",
                category_hint=r["hint"],
                ward_number=r["wardNumber"],
                municipality_name=municipality["name"],
                image_count=0,
            )
            created_at = _hours_ago_iso(r["hoursAgo"])
            updated_at = _hours_ago_iso(max(r["hoursAgo"] - 30, 0.5))
            resolved_at = updated_at if r["status"] == "resolved" else None

            report_id = generate_report_id()
            for _ in range(5):
                if not conn.execute("SELECT 1 FROM reports WHERE id = ?", (report_id,)).fetchone():
                    break
                report_id = generate_report_id()

            conn.execute(
                """INSERT INTO reports (id, citizen_id, description, language, translated_description, translation_status, summary,
                     category, severity, priority_score, status, department_id, municipality_id, ward_id, lat, lng, location_source,
                     location_label, ai_status, is_demo, resolution_note, resolved_at, created_at, updated_at)
                   VALUES (?, ?, ?, 'en', NULL, 'not_needed', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'gps', ?, 'completed', 1, ?, ?, ?, ?)""",
                (
                    report_id, reporter_id, r["description"], analysis["summary"], analysis["category"],
                    analysis["severity"], analysis["priorityScore"], r["status"],
                    dept_by_key.get(analysis["departmentKey"]), municipality_id,
                    ward_id_for(municipality_id, r["wardNumber"]), r["lat"], r["lng"],
                    r["locationLabel"], r.get("resolutionNote"), resolved_at, created_at, updated_at,
                ),
            )
            conn.execute(
                """INSERT INTO ai_analyses (report_id, engine, model, category, severity, priority_score, summary, department_key, entities, image_findings, reasoning, created_at)
                   VALUES (?, 'rules', NULL, ?, ?, ?, ?, ?, ?, '[]', ?, ?)""",
                (
                    report_id, analysis["category"], analysis["severity"], analysis["priorityScore"],
                    analysis["summary"], analysis["departmentKey"], json.dumps(analysis["entities"]),
                    analysis["reasoning"], created_at,
                ),
            )
            conn.execute(
                "INSERT INTO report_status_history (report_id, from_status, to_status, changed_by, note, created_at) VALUES (?, NULL, ?, ?, ?, ?)",
                (report_id, "submitted", reporter_id, "Report submitted", created_at),
            )

            timeline: list[dict[str, str]] = []
            if r["status"] in ("under_review", "in_progress", "resolved"):
                timeline.append({"from": "submitted", "to": "under_review", "note": "Validated by municipal officer (demo)", "at": _hours_ago_iso(r["hoursAgo"] * 0.75)})
            if r["status"] in ("in_progress", "resolved"):
                timeline.append({"from": "under_review", "to": "in_progress", "note": "Forwarded to the responsible department (demo)", "at": _hours_ago_iso(r["hoursAgo"] * 0.55)})
            if r["status"] == "resolved":
                timeline.append({"from": "in_progress", "to": "resolved", "note": r.get("resolutionNote") or "Resolved", "at": updated_at})

            for t in timeline:
                conn.execute(
                    "INSERT INTO report_status_history (report_id, from_status, to_status, changed_by, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (report_id, t["from"], t["to"], user_ids["officer"], t["note"], t["at"]),
                )

            if timeline:
                conn.execute(
                    "INSERT OR IGNORE INTO xp_transactions (user_id, amount, reason, ref_type, ref_id, created_at) VALUES (?, ?, 'report_validated', 'report', ?, ?)",
                    (reporter_id, XP_REPORT_VALIDATED, report_id, timeline[0]["at"]),
                )

            for v in r["verifications"]:
                verifier_id = user_ids[v["user"]]
                at = _hours_ago_iso(v["hoursAgo"])
                cur = conn.execute(
                    "INSERT OR IGNORE INTO verifications (report_id, user_id, action, note, evidence_image, duplicate_of_report_id, created_at) VALUES (?, ?, ?, ?, NULL, NULL, ?)",
                    (report_id, verifier_id, v["action"], v.get("note"), at),
                )
                vid = int(cur.lastrowid)
                if timeline and v["action"] == "confirm":
                    conn.execute(
                        "INSERT OR IGNORE INTO xp_transactions (user_id, amount, reason, ref_type, ref_id, created_at) VALUES (?, ?, 'verification_validated', 'verification', ?, ?)",
                        (verifier_id, XP_VERIFICATION_VALIDATED, str(vid), at),
                    )
                if v["action"] == "resolved" and r["status"] == "resolved":
                    conn.execute(
                        "INSERT OR IGNORE INTO xp_transactions (user_id, amount, reason, ref_type, ref_id, created_at) VALUES (?, ?, 'resolution_confirmed', 'verification', ?, ?)",
                        (verifier_id, XP_RESOLUTION_CONFIRMED, str(vid), at),
                    )

    return {"seeded": True, "users": len(DEMO_USERS), "reports": len(DEMO_REPORTS)}


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--reset" in args:
        close_db()
        target = config.database_path
        if target != ":memory:":
            for suffix in ("", "-wal", "-shm"):
                p = Path(f"{target}{suffix}")
                if p.exists():
                    p.unlink()
        if config.upload_dir.exists():
            shutil.rmtree(config.upload_dir, ignore_errors=True)
        print(f"Reset database at {target} and cleared uploads.")

    base = ensure_base_data()
    demo = seed_demo_data() if "--demo" in args else None
    db = get_db()
    counts = {
        tbl: db.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()["c"]
        for tbl in ("provinces", "districts", "municipalities", "wards", "departments", "users", "reports")
    }
    print(json.dumps({
        "database": config.database_path,
        "baseDataSeededNow": base["seeded"],
        "demoDataSeededNow": demo["seeded"] if demo else False,
        "counts": counts,
    }, indent=2))
    close_db()

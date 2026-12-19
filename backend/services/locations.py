"""Nepal administrative locations and OCHA polygon boundary resolver."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.config import config
from backend.db.database import get_db
from backend.db.seed import load_admin_data, ward_id_for
from backend.lib.geo import point_in_ring

_geo_cache: list[dict[str, Any]] | None = None


def _load_geo() -> list[dict[str, Any]]:
    global _geo_cache
    if _geo_cache is None:
        raw = json.loads((config.data_dir / "nepal-geo.json").read_text(encoding="utf-8"))
        _geo_cache = raw["municipalities"]
    return _geo_cache


def list_provinces() -> list[dict[str, Any]]:
    rows = get_db().execute("SELECT id, name, name_ne AS nameNe FROM provinces ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def list_districts(province_id: int) -> list[dict[str, Any]]:
    rows = get_db().execute(
        "SELECT id, province_id AS provinceId, name, name_ne AS nameNe FROM districts WHERE province_id = ? ORDER BY name",
        (province_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_all_districts() -> list[dict[str, Any]]:
    rows = get_db().execute(
        "SELECT id, province_id AS provinceId, name, name_ne AS nameNe FROM districts ORDER BY name"
    ).fetchall()
    return [dict(r) for r in rows]


def list_all_municipalities() -> list[dict[str, Any]]:
    rows = get_db().execute(
        """SELECT id, district_id AS districtId, province_id AS provinceId, name, name_ne AS nameNe, type, ward_count AS wardCount, lat, lng
           FROM municipalities ORDER BY name"""
    ).fetchall()
    return [dict(r) for r in rows]


def list_municipalities(district_id: int) -> list[dict[str, Any]]:
    rows = get_db().execute(
        """SELECT id, district_id AS districtId, province_id AS provinceId, name, name_ne AS nameNe, type, ward_count AS wardCount, lat, lng
           FROM municipalities WHERE district_id = ? ORDER BY name""",
        (district_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_municipality(municipality_id: int) -> dict[str, Any] | None:
    row = get_db().execute(
        """SELECT id, district_id AS districtId, province_id AS provinceId, name, name_ne AS nameNe, type, ward_count AS wardCount, lat, lng
           FROM municipalities WHERE id = ?""",
        (municipality_id,),
    ).fetchone()
    return dict(row) if row else None


def get_wards_for_municipality(municipality_id: int) -> list[dict[str, Any]]:
    m = get_municipality(municipality_id)
    ward_count = int(m["wardCount"]) if m else 0
    return [{"id": ward_id_for(municipality_id, i + 1), "municipalityId": municipality_id, "wardNumber": i + 1} for i in range(ward_count)]


def is_valid_ward(municipality_id: int, ward_id: int) -> bool:
    row = get_db().execute("SELECT 1 FROM wards WHERE id = ? AND municipality_id = ?", (ward_id, municipality_id)).fetchone()
    return row is not None


def search_municipalities(query: str, limit: int = 20) -> list[dict[str, Any]]:
    cleaned = re.sub(r"[%_]", "", query.strip())
    q = f"%{cleaned}%"
    prefix = f"{query.strip()}%"
    rows = get_db().execute(
        """SELECT m.id, m.name, m.name_ne AS nameNe, m.type, m.ward_count AS wardCount, m.lat, m.lng,
                  d.id AS districtId, d.name AS districtName, p.id AS provinceId, p.name AS provinceName
           FROM municipalities m
           JOIN districts d ON d.id = m.district_id
           JOIN provinces p ON p.id = m.province_id
           WHERE m.name LIKE ? COLLATE NOCASE OR m.name_ne LIKE ?
           ORDER BY CASE WHEN m.name LIKE ? COLLATE NOCASE THEN 0 ELSE 1 END, m.name
           LIMIT ?""",
        (q, q, prefix, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def get_location_bundle() -> dict[str, Any]:
    data = load_admin_data()
    return {
        "provinces": data["provinces"],
        "districts": data["districts"],
        "municipalities": [
            {
                "id": m["id"],
                "districtId": m["districtId"],
                "provinceId": m["provinceId"],
                "name": m["name"],
                "nameNe": m["nameNe"],
                "type": m["type"],
                "wardCount": m["wardCount"],
                "lat": m["lat"],
                "lng": m["lng"],
            }
            for m in data["municipalities"]
        ],
        "source": data["source"],
    }


def resolve_location(lat: float, lng: float) -> dict[str, Any] | None:
    db = get_db()
    for entry in _load_geo():
        min_x, min_y, max_x, max_y = entry["bbox"]
        if lng < min_x or lng > max_x or lat < min_y or lat > max_y:
            continue
        if not any(point_in_ring(lng, lat, ring) for ring in entry["polys"]):
            continue
        row = db.execute(
            """SELECT m.id, m.district_id AS districtId, m.province_id AS provinceId, m.name, m.name_ne AS nameNe, m.type,
                      m.ward_count AS wardCount, m.lat, m.lng,
                      d.name AS districtName, d.name_ne AS districtNameNe,
                      p.name AS provinceName, p.name_ne AS provinceNameNe
               FROM municipalities m
               JOIN districts d ON d.id = m.district_id
               JOIN provinces p ON p.id = m.province_id
               WHERE m.id = ?""",
            (entry["id"],),
        ).fetchone()
        if not row:
            continue
        return {
            "municipality": {
                "id": row["id"],
                "districtId": row["districtId"],
                "provinceId": row["provinceId"],
                "name": row["name"],
                "nameNe": row["nameNe"],
                "type": row["type"],
                "wardCount": row["wardCount"],
                "lat": row["lat"],
                "lng": row["lng"],
            },
            "district": {"id": row["districtId"], "name": row["districtName"], "nameNe": row["districtNameNe"]},
            "province": {"id": row["provinceId"], "name": row["provinceName"], "nameNe": row["provinceNameNe"]},
            "match": "polygon",
        }
    return None

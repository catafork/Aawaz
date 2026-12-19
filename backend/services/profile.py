"""Citizen profile management and display-name privacy validation."""

from __future__ import annotations

import re
from typing import Any

from backend.db.database import get_db
from backend.lib.errors import bad_request
from backend.lib.time_utils import now_iso

PROFILE_SELECT = """
  SELECT cp.full_name AS fullName, cp.public_display_name AS publicDisplayName, cp.phone,
         cp.province_id AS provinceId, cp.district_id AS districtId, cp.municipality_id AS municipalityId, cp.ward_id AS wardId,
         p.name AS provinceName, d.name AS districtName, m.name AS municipalityName, w.ward_number AS wardNumber,
         cp.created_at AS createdAt, cp.updated_at AS updatedAt
  FROM citizen_profiles cp
  JOIN provinces p ON p.id = cp.province_id
  JOIN districts d ON d.id = cp.district_id
  JOIN municipalities m ON m.id = cp.municipality_id
  JOIN wards w ON w.id = cp.ward_id
  WHERE cp.user_id = ?
"""


def get_profile(user_id: int) -> dict[str, Any] | None:
    row = get_db().execute(PROFILE_SELECT, (user_id,)).fetchone()
    return dict(row) if row else None


def validate_public_display_name(name: str, email: str) -> None:
    if "@" in name:
        raise bad_request("invalid_display_name", "Public display name cannot contain an email address.")
    if re.search(r"\d{7,}", re.sub(r"[\s-]", "", name)):
        raise bad_request("invalid_display_name", "Public display name cannot contain a phone number.")
    if name.strip().lower() == email.strip().lower():
        raise bad_request("invalid_display_name", "Public display name cannot be your email address.")


def upsert_profile(user_id: int, email: str, data: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    validate_public_display_name(data["publicDisplayName"], email)

    place = db.execute(
        """SELECT d.province_id AS districtProvince, m.district_id AS municipalityDistrict, m.province_id AS municipalityProvince,
                  w.municipality_id AS wardMunicipality
           FROM districts d
           JOIN municipalities m ON m.id = ?
           JOIN wards w ON w.id = ?
           WHERE d.id = ?""",
        (data["municipalityId"], data["wardId"], data["districtId"]),
    ).fetchone()
    if not place:
        raise bad_request("invalid_location", "Please choose a valid province, district, municipality and ward.")
    if (
        place["districtProvince"] != data["provinceId"]
        or place["municipalityDistrict"] != data["districtId"]
        or place["municipalityProvince"] != data["provinceId"]
        or place["wardMunicipality"] != data["municipalityId"]
    ):
        raise bad_request("invalid_location", "The selected province, district, municipality and ward do not match.")

    now = now_iso()
    phone = data["phone"].strip() if isinstance(data.get("phone"), str) and data["phone"].strip() else None
    db.execute(
        """INSERT INTO citizen_profiles (user_id, full_name, public_display_name, phone, province_id, district_id, municipality_id, ward_id, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
             full_name = excluded.full_name, public_display_name = excluded.public_display_name, phone = excluded.phone,
             province_id = excluded.province_id, district_id = excluded.district_id, municipality_id = excluded.municipality_id,
             ward_id = excluded.ward_id, updated_at = excluded.updated_at""",
        (
            user_id,
            data["fullName"].strip(),
            data["publicDisplayName"].strip(),
            phone,
            data["provinceId"],
            data["districtId"],
            data["municipalityId"],
            data["wardId"],
            now,
            now,
        ),
    )
    return get_profile(user_id)  # type: ignore[return-value]

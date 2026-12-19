"""Nepal administrative location hierarchy & GPS polygon resolver routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response

from backend.lib.errors import bad_request, not_found
from backend.lib.geo import is_within_nepal_bounds
from backend.lib.validation import int_param
from backend.services.locations import (
    get_location_bundle,
    get_municipality,
    get_wards_for_municipality,
    list_all_districts,
    list_all_municipalities,
    list_districts,
    list_municipalities,
    list_provinces,
    resolve_location,
    search_municipalities,
)

router = APIRouter(prefix="/api/locations", tags=["locations"])


@router.get("/provinces")
def provinces() -> dict[str, Any]:
    return {"provinces": list_provinces()}


@router.get("/districts")
def districts(provinceId: str | None = None) -> dict[str, Any]:
    if provinceId is not None:
        return {"districts": list_districts(int_param(provinceId, "provinceId"))}
    return {"districts": list_all_districts()}


@router.get("/municipalities")
def municipalities(districtId: str | None = None) -> dict[str, Any]:
    if districtId is not None:
        return {"municipalities": list_municipalities(int_param(districtId, "districtId"))}
    return {"municipalities": list_all_municipalities()}


@router.get("/municipalities/{mun_id}/wards")
def municipality_wards(mun_id: str) -> dict[str, Any]:
    mid = int_param(mun_id, "municipality id")
    if not get_municipality(mid):
        raise not_found("Municipality not found.")
    return {"wards": get_wards_for_municipality(mid)}


@router.get("/search")
def search(q: str = "") -> dict[str, Any]:
    cleaned = q.strip()
    if len(cleaned) < 2:
        return {"results": []}
    return {"results": search_municipalities(cleaned[:60], 20)}


@router.get("/resolve")
def resolve(lat: str = "", lng: str = "") -> dict[str, Any]:
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        raise bad_request("invalid_coordinates", "Provide valid lat and lng query parameters.")
    if abs(lat_f) > 90 or abs(lng_f) > 180:
        raise bad_request("invalid_coordinates", "Provide valid lat and lng query parameters.")
    if not is_within_nepal_bounds(lat_f, lng_f):
        return {"match": None, "reason": "outside_nepal"}
    resolved = resolve_location(lat_f, lng_f)
    if not resolved:
        return {"match": None, "reason": "no_boundary_match"}
    return {**resolved, "match": "polygon"}


@router.get("/bundle")
def bundle(response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=86400"
    return get_location_bundle()

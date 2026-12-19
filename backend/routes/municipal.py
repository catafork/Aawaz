"""Municipal administration routes (officer/admin only)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.domain.constants import SEVERITIES, STATUSES, is_category_key
from backend.lib.errors import bad_request, forbidden, not_found
from backend.lib.validation import int_param, int_query, optional_int
from backend.middleware.auth import require_role
from backend.services.municipal import (
    get_municipal_context,
    get_overview,
    review_duplicate,
    transition_report_status,
)
from backend.services.reports import get_report_detail, get_report_row, list_municipal_reports

router = APIRouter(prefix="/api/municipal", tags=["municipal"])
_require_official = require_role("officer", "admin")


def _resolve_scope(user: dict[str, Any], municipality_id_param: str | None) -> int:
    if user["role"] == "officer":
        if not user.get("municipalityId"):
            raise forbidden("This officer account is not assigned to a municipality.")
        return int(user["municipalityId"])
    if municipality_id_param is None or municipality_id_param == "":
        raise bad_request("municipality_required", "Administrators must select a municipality.")
    return int_param(municipality_id_param, "municipalityId")


@router.get("/context")
def municipal_context(user: dict[str, Any] = Depends(_require_official)) -> dict[str, Any]:
    return get_municipal_context(user)


@router.get("/overview")
def municipal_overview(
    municipalityId: str | None = None,
    user: dict[str, Any] = Depends(_require_official),
) -> dict[str, Any]:
    return get_overview(_resolve_scope(user, municipalityId))


@router.get("/reports")
def municipal_reports(
    municipalityId: str | None = None,
    status: str = "all",
    category: str | None = None,
    severity: str | None = None,
    wardId: str | None = None,
    departmentId: str | None = None,
    q: str | None = None,
    sort: str = "newest",
    limit: str | None = None,
    offset: str | None = None,
    user: dict[str, Any] = Depends(_require_official),
) -> dict[str, Any]:
    mun_id = _resolve_scope(user, municipalityId)
    raw_status = status if status else "all"
    if raw_status not in ("all", "open") and raw_status not in STATUSES:
        raise bad_request("invalid_status", "Unknown status filter.")

    cat: str | None = None
    if category and category != "all":
        if not is_category_key(category):
            raise bad_request("invalid_category", "Unknown category filter.")
        cat = category

    sev: str | None = None
    if severity and severity != "all":
        if severity not in SEVERITIES:
            raise bad_request("invalid_severity", "Unknown severity filter.")
        sev = severity

    if sort not in ("newest", "priority", "oldest"):
        raise bad_request("invalid_sort", "Sort must be newest, priority or oldest.")

    result = list_municipal_reports(
        municipality_id=mun_id,
        status=raw_status,
        category=cat,
        severity=sev,
        ward_id=optional_int(wardId, "wardId"),
        department_id=optional_int(departmentId, "departmentId"),
        q=q.strip()[:100] if (q and q.strip()) else None,
        sort=sort,
        limit=int_query(limit, 25, 1, 100),
        offset=int_query(offset, 0, 0, 100000),
    )
    return {**result, "municipalityId": mun_id}


@router.get("/reports/{report_id}")
def municipal_report_detail(report_id: str, user: dict[str, Any] = Depends(_require_official)) -> dict[str, Any]:
    row = get_report_row(report_id)
    if not row:
        raise not_found("Report not found.")
    if user["role"] == "officer" and user.get("municipalityId") != row["municipality_id"]:
        raise forbidden("This report belongs to another municipality.")
    return {"report": get_report_detail(row["id"], user)}


class TransitionBody(BaseModel):
    status: Literal["submitted", "under_review", "in_progress", "resolved", "rejected", "duplicate"]
    note: str | None = Field(default=None, max_length=1000)
    departmentId: int | None = Field(default=None, gt=0)
    resolutionNote: str | None = Field(default=None, max_length=1000)


@router.patch("/reports/{report_id}")
def patch_report(
    report_id: str,
    body: TransitionBody,
    user: dict[str, Any] = Depends(_require_official),
) -> dict[str, Any]:
    report = transition_report_status(user, report_id, body.model_dump())
    return {"report": report}


class DuplicateReviewBody(BaseModel):
    action: Literal["confirm", "dismiss"]


@router.patch("/reports/{report_id}/duplicates/{dup_id}")
def patch_duplicate(
    report_id: str,
    dup_id: str,
    body: DuplicateReviewBody,
    user: dict[str, Any] = Depends(_require_official),
) -> dict[str, Any]:
    report = review_duplicate(user, report_id, int_param(dup_id, "duplicate id"), body.action)
    return {"report": report}

"""Citizen report submission, listing, exploration, detail, and verification."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, ValidationError, field_validator
from starlette.datastructures import UploadFile

from backend.config import config
from backend.domain.constants import CATEGORY_KEYS, VERIFICATION_ACTIONS, is_category_key
from backend.lib.errors import AppError, bad_request, forbidden, not_found, too_many
from backend.lib.validation import empty_to_none, int_param, int_query
from backend.middleware.auth import get_optional_user, require_auth, require_profile
from backend.middleware.rate_limit import limit_with, report_create_limiter, verification_limiter
from backend.services.pipeline import trigger_refinement
from backend.services.profile import get_profile
from backend.services.reports import (
    count_recent_reports_by_citizen,
    create_report,
    get_report_detail,
    get_report_row,
    list_explore_reports,
    list_my_reports,
    report_window_start,
)
from backend.services.verifications import submit_verification

router = APIRouter(prefix="/api/reports", tags=["reports"])

DAILY_REPORT_SOFT_CAP = 15
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


class CreateReportBody(BaseModel):
    clientReportId: str
    description: str = Field(min_length=10, max_length=2000)
    language: Literal["en", "ne"]
    category: str | None = None
    municipalityId: int = Field(gt=0)
    wardId: int = Field(gt=0)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    locationSource: Literal["gps", "map", "manual"] | None = None
    locationAccuracyM: float | None = Field(default=None, ge=0, le=200000)
    locationLabel: str | None = Field(default=None, max_length=200)

    @field_validator("clientReportId")
    @classmethod
    def _check_uuid(cls, v: str) -> str:
        try:
            uuid.UUID(str(v))
        except ValueError:
            raise ValueError("clientReportId must be a valid UUID.")
        return str(v)

    @field_validator("description")
    @classmethod
    def _clean_desc(cls, v: str) -> str:
        t = v.strip()
        if len(t) < 10:
            raise ValueError("Please describe the issue in at least 10 characters.")
        if len(t) > 2000:
            raise ValueError("Description must be 2000 characters or fewer.")
        return t

    @field_validator("category")
    @classmethod
    def _check_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in CATEGORY_KEYS:
            raise ValueError("Invalid category.")
        return v

    @field_validator("locationLabel")
    @classmethod
    def _clean_label(cls, v: str | None) -> str | None:
        if v is None:
            return None
        t = v.strip()
        return t if t else None


def _raise_pydantic_400(err: ValidationError) -> None:
    issues = [{"path": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in err.errors()]
    first = issues[0] if issues else None
    msg = (f"{first['path']}: {first['message']}" if first["path"] else first["message"]) if first else "Invalid request."
    raise AppError(400, "validation_error", msg, issues)


async def _read_upload_bytes(upload: UploadFile, max_bytes: int) -> bytes:
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise AppError(413, "file_too_large", "An uploaded file is too large.")
    return data


@router.post("", dependencies=[Depends(limit_with(report_create_limiter))])
async def create_report_route(
    request: Request,
    response: Response,
    actor: dict[str, Any] = Depends(require_profile),
) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    raw_fields: dict[str, Any] = {}
    images_bytes: list[bytes] = []

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        for k, v in form.multi_items():
            if isinstance(v, UploadFile):
                if k != "images":
                    raise bad_request("too_many_files", "Unexpected upload field.")
                if (v.content_type or "").lower() not in ALLOWED_IMAGE_TYPES:
                    raise AppError(400, "unsupported_image", "Images must be JPEG, PNG or WebP.")
                if len(images_bytes) >= config.uploads.max_images_per_report:
                    raise bad_request("too_many_files", "Too many files were uploaded.")
                images_bytes.append(await _read_upload_bytes(v, config.uploads.max_image_bytes))
            else:
                raw_fields[k] = empty_to_none(v)
    else:
        raw_fields = {k: empty_to_none(v) for k, v in (await request.json()).items()}

    try:
        body = CreateReportBody.model_validate(raw_fields)
    except ValidationError as err:
        _raise_pydantic_400(err)

    if (body.lat is None) != (body.lng is None):
        raise bad_request("invalid_coordinates", "Provide both latitude and longitude, or neither.")

    recent = count_recent_reports_by_citizen(actor["id"], report_window_start(1))
    if recent >= DAILY_REPORT_SOFT_CAP:
        raise too_many("report_limit", "You have submitted many reports in the last 24 hours. Please try again tomorrow.")

    result = await create_report(
        actor,
        {
            "clientReportId": body.clientReportId,
            "description": body.description,
            "language": body.language,
            "categoryHint": body.category,
            "municipalityId": body.municipalityId,
            "wardId": body.wardId,
            "lat": body.lat,
            "lng": body.lng,
            "locationSource": body.locationSource or ("manual" if body.lat is not None else None),
            "locationAccuracyM": body.locationAccuracyM,
            "locationLabel": body.locationLabel,
            "images": images_bytes,
        },
    )

    if result["created"]:
        trigger_refinement(result["reportId"])
    response.status_code = 201 if result["created"] else 200
    return {"report": result["detail"], "created": result["created"]}


@router.get("/mine")
def my_reports(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    return {"items": list_my_reports(user["id"])}


@router.get("/explore")
def explore_reports(
    municipalityId: str | None = None,
    category: str | None = None,
    status: str = "all",
    q: str | None = None,
    limit: str | None = None,
    offset: str | None = None,
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    if municipalityId == "all":
        mun_id: int | None = None
    elif municipalityId is not None and municipalityId != "":
        mun_id = int_param(municipalityId, "municipalityId")
    else:
        prof = get_profile(user["id"]) if user else None
        mun_id = prof["municipalityId"] if prof else None

    cat: str | None = None
    if category and category != "all":
        if not is_category_key(category):
            raise bad_request("invalid_category", "Unknown category filter.")
        cat = category

    if status not in ("open", "resolved", "all"):
        raise bad_request("invalid_status", "Status must be open, resolved or all.")

    cleaned_q = q.strip()[:100] if (q and q.strip()) else None
    lim = int_query(limit, 20, 1, 50)
    off = int_query(offset, 0, 0, 100000)

    result = list_explore_reports(
        municipality_id=mun_id,
        category=cat,
        status=status,
        q=cleaned_q,
        limit=lim,
        offset=off,
    )
    return {**result, "limit": lim, "offset": off, "municipalityId": mun_id}


@router.get("/{report_id}")
def report_detail(report_id: str, user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    row = get_report_row(report_id)
    if not row:
        raise not_found("Report not found.")
    if user and user["role"] == "officer" and user.get("municipalityId") != row["municipality_id"]:
        raise forbidden("This report belongs to another municipality.")
    return {"report": get_report_detail(row["id"], user)}


class VerifyBody(BaseModel):
    action: str
    note: str | None = Field(default=None, max_length=500)
    duplicateOfReportId: str | None = Field(default=None, max_length=24)

    @field_validator("action")
    @classmethod
    def _check_action(cls, v: str) -> str:
        if v not in VERIFICATION_ACTIONS:
            raise ValueError("Invalid verification action.")
        return v


@router.post("/{report_id}/verify", status_code=201, dependencies=[Depends(limit_with(verification_limiter))])
async def verify_report(
    report_id: str,
    request: Request,
    actor: dict[str, Any] = Depends(require_profile),
) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    raw_fields: dict[str, Any] = {}
    evidence_bytes: bytes | None = None

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        for k, v in form.multi_items():
            if isinstance(v, UploadFile):
                if k != "evidence":
                    raise bad_request("too_many_files", "Unexpected upload field.")
                if (v.content_type or "").lower() not in ALLOWED_IMAGE_TYPES:
                    raise AppError(400, "unsupported_image", "Images must be JPEG, PNG or WebP.")
                if evidence_bytes is not None:
                    raise bad_request("too_many_files", "Too many files were uploaded.")
                evidence_bytes = await _read_upload_bytes(v, config.uploads.max_image_bytes)
            else:
                raw_fields[k] = empty_to_none(v)
    else:
        raw_fields = {k: empty_to_none(v) for k, v in (await request.json()).items()}

    try:
        body = VerifyBody.model_validate(raw_fields)
    except ValidationError as err:
        _raise_pydantic_400(err)

    result = submit_verification(
        actor,
        report_id,
        {
            "action": body.action,
            "note": body.note,
            "duplicateOfReportId": body.duplicateOfReportId,
            "evidence": evidence_bytes,
        },
    )
    return {"report": result["detail"], "xpAwarded": result["xpAwarded"]}

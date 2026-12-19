"""Unit tests for rule classifier, duplicate scoring, image dHash, Nepal time, and geo helpers."""

from __future__ import annotations

import io
from datetime import datetime, timezone

from PIL import Image

from backend.lib.geo import haversine_meters, point_in_ring
from backend.lib.time_utils import (
    nepal_month_key,
    next_nepal_month_start,
    parse_iso,
    start_of_nepal_day,
    start_of_nepal_month,
    to_iso_z,
)
from backend.services.duplicates import score_candidate
from backend.services.images import compute_dhash, hamming_distance
from backend.services.rules import classify_with_rules


def _make_solid_png(color=(128, 128, 128), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_rule_classifier_pothole_and_urgency():
    out = classify_with_rules(
        description="Deep pothole on the main road near the school. A motorcyclist was injured in an accident yesterday.",
        language="en",
        category_hint=None,
        ward_number=16,
        municipality_name="Kathmandu",
        image_count=2,
    )
    assert out["category"] == "road_damage"
    assert out["departmentKey"] == "roads"
    assert out["severity"] in ("high", "critical")
    assert out["priorityScore"] >= 62
    assert "Road Damage & Potholes" in out["summary"]
    assert "Ward 16, Kathmandu" in out["summary"]
    assert out["engine"] == "rules"


def test_rule_classifier_nepali_without_translation():
    out = classify_with_rules(
        description="बानेश्वर बजार नजिक फोहोर एक हप्तादेखि उठेको छैन। ढल पनि बन्द छ।",
        language="ne",
        translated_description=None,
        category_hint=None,
        ward_number=10,
        municipality_name="Kathmandu",
    )
    assert out["category"] == "waste"
    assert "translation is pending" in out["summary"].lower()
    assert out["entities"]["language"] == "ne"


def test_rule_classifier_respects_hint_unless_keywords_disagree():
    hinted = classify_with_rules(
        description="There is a problem near my house that needs attention soon.",
        language="en",
        category_hint="water_supply",
        ward_number=3,
        municipality_name="Pokhara",
    )
    assert hinted["category"] == "water_supply"

    overridden = classify_with_rules(
        description="Garbage is dumped everywhere. Waste is piling up. The dump yard smells and garbage trucks never come.",
        language="en",
        category_hint="road_damage",
        ward_number=3,
        municipality_name="Pokhara",
    )
    assert overridden["category"] == "waste"


def test_rule_classifier_road_safety_min_high():
    out = classify_with_rules(
        description="There is no speed breaker near the zebra crossing and vehicles drive fast.",
        language="en",
        category_hint="road_safety",
        ward_number=5,
        municipality_name="Lalitpur",
    )
    assert out["category"] == "road_safety"
    assert out["severity"] in ("high", "critical")


def test_duplicate_scoring_suggests_same_category_close_and_similar():
    base_ts = parse_iso("2026-12-10T08:00:00Z").timestamp() * 1000.0
    res = score_candidate(
        {"id": "AW-NEW111", "text": "Deep pothole on the main road near the school gate, bikes are skidding", "category": "road_damage", "lat": 27.72, "lng": 85.33, "createdAt": base_ts, "phashes": []},
        {"id": "AW-OLD111", "text": "Large pothole on main road by school gate, motorcycles skid there", "category": "road_damage", "lat": 27.7202, "lng": 85.3301, "createdAt": base_ts - 5 * 3600_000, "phashes": []},
    )
    assert res is not None
    assert res["duplicateOfReportId"] == "AW-OLD111"
    assert res["reportId"] == "AW-NEW111"
    assert res["score"] >= 0.5
    assert any("Same category" in r for r in res["reasons"])


def test_duplicate_scoring_ignores_different_category_nearby():
    base_ts = parse_iso("2026-12-10T08:00:00Z").timestamp() * 1000.0
    res = score_candidate(
        {"id": "AW-NEW222", "text": "Street light near the ward office gate is broken and the lane is dark", "category": "street_lighting", "lat": 27.72, "lng": 85.33, "createdAt": base_ts, "phashes": []},
        {"id": "AW-OLD222", "text": "Garbage bin beside the ward office gate has been overflowing for five days", "category": "waste", "lat": 27.72, "lng": 85.33, "createdAt": base_ts, "phashes": []},
    )
    assert res is None


def test_duplicate_scoring_rejects_far_reports():
    base_ts = parse_iso("2026-12-10T08:00:00Z").timestamp() * 1000.0
    res = score_candidate(
        {"id": "AW-NEW333", "text": "Garbage has not been collected for a week near the market", "category": "waste", "lat": 27.72, "lng": 85.33, "createdAt": base_ts, "phashes": []},
        {"id": "AW-OLD333", "text": "Garbage has not been collected for a week near the market", "category": "waste", "lat": 27.73, "lng": 85.33, "createdAt": base_ts - 3600_000, "phashes": []},
    )
    assert res is None


def test_duplicate_scoring_uses_photo_hashes():
    base_ts = parse_iso("2026-12-10T08:00:00Z").timestamp() * 1000.0
    solid = _make_solid_png()
    h = compute_dhash(solid)
    assert len(h) == 16
    assert compute_dhash(solid) == h
    assert hamming_distance(h, h) == 0
    assert hamming_distance("0000000000000000", "ffffffffffffffff") == 64

    res = score_candidate(
        {"id": "AW-NEW555", "text": "Pothole on the road", "category": "road_damage", "lat": 27.72, "lng": 85.33, "createdAt": base_ts, "phashes": [h]},
        {"id": "AW-OLD555", "text": "Pothole on the road", "category": "road_damage", "lat": 27.7201, "lng": 85.3301, "createdAt": base_ts - 3600_000, "phashes": [h]},
    )
    assert res is not None
    assert "Supporting photos match closely" in res["reasons"]


def test_nepal_time_boundaries():
    dt1 = datetime(2026, 12, 19, 18, 0, 0, tzinfo=timezone.utc)
    assert to_iso_z(start_of_nepal_day(dt1)) == "2026-12-18T18:15:00.000Z"
    dt2 = datetime(2026, 12, 19, 18, 30, 0, tzinfo=timezone.utc)
    assert to_iso_z(start_of_nepal_day(dt2)) == "2026-12-19T18:15:00.000Z"

    dt3 = datetime(2026, 12, 31, 18, 20, 0, tzinfo=timezone.utc)
    assert nepal_month_key(dt3) == "2027-01"
    assert to_iso_z(start_of_nepal_month(dt3)) == "2026-12-31T18:15:00.000Z"
    assert to_iso_z(next_nepal_month_start(dt3)) == "2027-01-31T18:15:00.000Z"


def test_geo_helpers():
    d = haversine_meters(27.7172, 85.324, 27.7172, 85.325)
    assert 90 < d < 110
    ring = [[85.3, 27.7], [85.32, 27.7], [85.32, 27.72], [85.3, 27.72], [85.3, 27.7]]
    assert point_in_ring(85.31, 27.71, ring) is True
    assert point_in_ring(85.4, 27.71, ring) is False

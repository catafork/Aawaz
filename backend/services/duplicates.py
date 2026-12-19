"""Explainable duplicate / related-incident detection."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import timedelta
from typing import Any

from backend.db.database import get_db
from backend.domain.constants import CATEGORY_LABELS
from backend.lib.geo import haversine_meters
from backend.lib.time_utils import now_iso, parse_iso, to_iso_z
from .images import hamming_distance

WINDOW_DAYS = 14
MAX_DISTANCE_M = 300
SUGGEST_THRESHOLD = 0.5

STOPWORDS = {
    "the", "and", "for", "are", "but", "not", "you", "all", "any", "can", "had", "her", "was", "one", "our", "out",
    "has", "have", "been", "this", "that", "with", "from", "they", "there", "here", "very", "near",
    "is", "in", "on", "at", "of", "to", "a", "an", "it", "its", "by", "as", "be", "or", "we", "he", "she", "his",
    "them", "their", "would", "could", "should", "about", "into", "over", "after", "before", "again",
    "छ", "छन्", "मा", "को", "का", "की", "र", "यो", "त्यो", "हो", "छैन", "गरेको", "भएको", "लागि", "पनि",
}

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def _normalize_text(text: str) -> str:
    norm = unicodedata.normalize("NFKC", text.lower())
    norm = _PUNCT_RE.sub(" ", norm).replace("_", " ")
    return re.sub(r"\s+", " ", norm).strip()


def _tokens(text: str) -> set[str]:
    return {w for w in _normalize_text(text).split(" ") if len(w) >= 2 and w not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def _trigram_counts(text: str) -> dict[str, int]:
    padded = f" {_normalize_text(text)} "
    counts: dict[str, int] = {}
    for i in range(max(0, len(padded) - 2)):
        g = padded[i : i + 3]
        counts[g] = counts.get(g, 0) + 1
    return counts


def _trigram_cosine(a: str, b: str) -> float:
    ca = _trigram_counts(a)
    cb = _trigram_counts(b)
    if not ca or not cb:
        return 0.0
    dot = sum(va * cb[g] for g, va in ca.items() if g in cb)
    na = sum(va * va for va in ca.values())
    nb = sum(vb * vb for vb in cb.values())
    if na == 0 or nb == 0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def _text_similarity(a: str, b: str) -> float:
    token_sim = _jaccard(_tokens(a), _tokens(b))
    tri_sim = _trigram_cosine(a, b)
    return max(0.0, min(1.0, 0.55 * token_sim + 0.45 * tri_sim))


def score_candidate(focal: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any] | None:
    if focal["id"] == cand["id"]:
        return None
    same_category = focal["category"] == cand["category"]
    sim = _text_similarity(focal["text"], cand["text"])

    distance_m: float | None = None
    if focal.get("lat") is not None and focal.get("lng") is not None and cand.get("lat") is not None and cand.get("lng") is not None:
        distance_m = haversine_meters(focal["lat"], focal["lng"], cand["lat"], cand["lng"])
        if distance_m > MAX_DISTANCE_M:
            return None

    if not same_category and sim < 0.68:
        return None
    if same_category and distance_m is None and sim < 0.7:
        return None

    focal_phashes: list[str] = focal.get("phashes") or []
    cand_phashes: list[str] = cand.get("phashes") or []
    photo_match = bool(
        focal_phashes
        and cand_phashes
        and any(hamming_distance(a, b) <= 12 for a in focal_phashes for b in cand_phashes)
    )
    if sim < 0.2 and not photo_match:
        return None

    hours_apart = abs(focal["createdAt"] - cand["createdAt"]) / 3_600_000.0
    recency = 1.0 if hours_apart <= 48 else max(0.3, 1.0 - ((hours_apart - 48) / ((WINDOW_DAYS * 24) - 48)) * 0.7)

    image_sim: float | None = None
    if focal_phashes and cand_phashes:
        min_dist = min(hamming_distance(a, b) for a in focal_phashes for b in cand_phashes)
        image_sim = 1.0 if min_dist <= 8 else (0.65 if min_dist <= 16 else (0.3 if min_dist <= 22 else 0.0))

    parts = [
        (0.35, sim),
        (0.2, 1.0 if same_category else 0.0),
        (0.1, recency),
    ]
    if distance_m is not None:
        distance_score = 1.0 if distance_m <= 75 else max(0.0, 1.0 - (distance_m - 75) / (MAX_DISTANCE_M - 75))
        parts.append((0.25, distance_score))
    if image_sim is not None:
        parts.append((0.1, image_sim))

    total_weight = sum(w for w, _ in parts)
    score = sum(w * v for w, v in parts) / total_weight

    reasons: list[str] = []
    if same_category:
        reasons.append(f"Same category: {CATEGORY_LABELS.get(cand['category'], cand['category'])}")
    if sim >= 0.3:
        reasons.append(f"Description similarity {round(sim * 100)}%")
    if distance_m is not None:
        reasons.append("Same location (under 10 m apart)" if distance_m < 10 else f"{round(distance_m)} m apart")
    if hours_apart < 1:
        reasons.append("Reported within the same hour")
    elif hours_apart < 48:
        reasons.append(f"Reported {round(hours_apart)} hours apart")
    else:
        reasons.append(f"Reported {round(hours_apart / 24)} days apart")
    if image_sim is not None and image_sim >= 0.3:
        reasons.append("Supporting photos match closely" if image_sim >= 1.0 else "Supporting photos look similar")

    passes_category_rule = same_category and (distance_m is not None or sim >= 0.7)
    passes_text_rule = sim >= 0.72 and (distance_m is None or distance_m <= MAX_DISTANCE_M)
    if not (passes_category_rule or passes_text_rule) or score < SUGGEST_THRESHOLD:
        return None

    focal_is_newer = focal["createdAt"] >= cand["createdAt"]
    return {
        "reportId": focal["id"] if focal_is_newer else cand["id"],
        "duplicateOfReportId": cand["id"] if focal_is_newer else focal["id"],
        "score": round(score * 100) / 100.0,
        "reasons": reasons,
    }


def _full_text(description: str, translated: str | None) -> str:
    return f"{description} {translated}" if translated else description


def scan_for_duplicates(report_id: str) -> list[dict[str, Any]]:
    db = get_db()
    focal_row = db.execute(
        """SELECT r.id, r.description, r.translated_description, r.category, r.lat, r.lng, r.created_at, r.municipality_id,
                  (SELECT GROUP_CONCAT(phash, ',') FROM report_images i WHERE i.report_id = r.id AND i.phash IS NOT NULL) AS phashes
           FROM reports r WHERE r.id = ?""",
        (report_id,),
    ).fetchone()
    if not focal_row:
        return []

    created_dt = parse_iso(focal_row["created_at"])
    window_start = to_iso_z(created_dt - timedelta(days=WINDOW_DAYS))
    window_end = to_iso_z(created_dt + timedelta(days=WINDOW_DAYS))

    candidates = db.execute(
        """SELECT r.id, r.description, r.translated_description, r.category, r.lat, r.lng, r.created_at,
                  (SELECT GROUP_CONCAT(phash, ',') FROM report_images i WHERE i.report_id = r.id AND i.phash IS NOT NULL) AS phashes
           FROM reports r
           WHERE r.municipality_id = ? AND r.id != ? AND r.status NOT IN ('rejected', 'duplicate')
             AND r.created_at >= ? AND r.created_at <= ?""",
        (focal_row["municipality_id"], report_id, window_start, window_end),
    ).fetchall()

    focal = {
        "id": focal_row["id"],
        "text": _full_text(focal_row["description"], focal_row["translated_description"]),
        "category": focal_row["category"],
        "lat": focal_row["lat"],
        "lng": focal_row["lng"],
        "createdAt": created_dt.timestamp() * 1000.0,
        "phashes": [p for p in (focal_row["phashes"] or "").split(",") if p],
    }

    found: list[dict[str, Any]] = []
    for c in candidates:
        res = score_candidate(
            focal,
            {
                "id": c["id"],
                "text": _full_text(c["description"], c["translated_description"]),
                "category": c["category"],
                "lat": c["lat"],
                "lng": c["lng"],
                "createdAt": parse_iso(c["created_at"]).timestamp() * 1000.0,
                "phashes": [p for p in (c["phashes"] or "").split(",") if p],
            },
        )
        if res:
            found.append(res)

    found.sort(key=lambda x: x["score"], reverse=True)
    top = found[:5]

    now = now_iso()
    for dup in top:
        db.execute(
            """INSERT OR IGNORE INTO report_duplicates (report_id, duplicate_of_report_id, score, reasons, status, created_at)
               VALUES (?, ?, ?, ?, 'suggested', ?)""",
            (dup["reportId"], dup["duplicateOfReportId"], dup["score"], json.dumps(dup["reasons"]), now),
        )
    return top

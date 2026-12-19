"""Deterministic rule-based civic classifier (English + Nepali keywords)."""

from __future__ import annotations

import re
from typing import Any

from backend.domain.constants import CATEGORY_LABELS, category_to_department_key

CATEGORY_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "road_damage": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bpothole(s)?\b", r"\bpot hole", r"\bbroken road", r"\bdamaged road", r"\bcrater", r"\bsinkhole",
            r"\broad (is|has) (broken|damaged|washed)", r"\bcracked road", r"खाल्डो", r"खाल्डाखुँडा",
            r"सडक (बिग्र|क्षत|भत्क)", r"भत्किएको सडक",
        )
    ),
    "waste": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bgarbage\b", r"\btrash\b", r"\bwaste\b", r"\blitter", r"\bdump(ing|ed|site)?\b", r"\buncollected\b",
            r"\b(fohor|phohor)\b", r"फोहोर", r"कचरा", r"फोहोर (नउठ|जम्मा|थुप्र)",
        )
    ),
    "drainage": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bdrain(age)?\b", r"\bblocked drain", r"\bclogged", r"\bsewer\b", r"\bwaterlog", r"\bflood(ed|ing|s)?\b",
            r"\boverflow(ing)?\b", r"ढल", r"नाली", r"डुबान", r"बाढी", r"पानी जम", r"ढल (बन्द|अवरुद्ध)",
        )
    ),
    "road_safety": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\baccident(s)?\b", r"\bblack ?spot", r"\bspeed(ing)? (bump|breaker)", r"\bno (zebra|pedestrian) crossing",
            r"\bmissing (railing|barrier|guardrail)", r"\bopen (manhole|pit)\b", r"\bunsafe (road|bridge|bend)",
            r"दुर्घटना", r"दुर्घटनाग्रस्त", r"दुर्घटना बिन्दु", r"जोखिम", r"सुरक्षा",
        )
    ),
    "street_lighting": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bstreet ?lights?\b", r"\blamp ?posts?\b", r"\blights? (are|is|has been) (off|dark|broken|not working)",
            r"\bno light", r"\bdark(ness)? (at|in the) (night|lane|street|road)", r"बत्ती", r"स्ट्रिट लाइट",
            r"अँध्यारो", r"अन्धकार", r"लाइट (बन्द|बिग्र)",
        )
    ),
    "water_supply": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bdrinking water\b", r"\bno water\b", r"\bwater (supply|tap|pipe|pipeline)\b", r"\bbroken (pipe|tap)\b",
            r"\bwater leakage", r"खानेपानी", r"पानीको पाइप", r"धारा", r"पाइप (फुट|बिग्र)", r"पानी आउँदैन",
        )
    ),
    "public_infrastructure": tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bbridge\b", r"\bpark\b", r"\bschool\b", r"\bhealth ?post\b", r"\bhospital\b",
            r"\bpublic (toilet|building|tap|bench|wall)", r"\bfootpath\b", r"\bsidewalk\b", r"\bsitalpati\b",
            r"\bcommunity (building|hall)\b", r"पुल", r"विद्यालय", r"अस्पताल", r"स्वास्थ्य",
            r"सार्वजनिक (शौचालय|भवन|पार्क)", r"पार्क", r"बाटोको छेउ",
        )
    ),
}

HIGH_RISK_SIGNALS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\baccident(s)?\b", r"\binjur(ed|y|ies)\b", r"\bdeath\b", r"\bdied\b", r"\bfatal\b", r"\belectrocut",
        r"\blive (wire|electric)", r"\bcollaps(ed|ing|e)\b", r"\bfell\b", r"\bfallen\b", r"\bsinkhole\b",
        r"\bchild(ren)?\b", r"\b(risk|danger) to life\b", r"\bemergency\b", r"\bfire\b",
        r"दुर्घटना", r"घाइते", r"मृत्यु", r"करेन्ट", r"भत्कि(यो|एको)", r"ढल्यो", r"बालबालिका", r"ज्यान",
    )
)

MODERATE_SIGNALS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bschool\b", r"\bhospital\b", r"\bmain road\b", r"\bhighway\b", r"\bnight\b", r"\bdeep\b", r"\bcompletely\b",
        r"\bblocked\b", r"\boverflow", r"\bweek(s)?\b", r"\bmonth(s)?\b", r"\bchildren\b", r"\bbusy\b", r"\bbazaar\b",
        r"\bmarket\b", r"विद्यालय", r"अस्पताल", r"राति", r"गहिरो", r"हप्ता", r"महिना", r"बजार", r"व्यस्त",
    )
)

CATEGORY_SEVERITY_BASE: dict[str, int] = {
    "road_safety": 62,
    "road_damage": 44,
    "drainage": 46,
    "waste": 40,
    "street_lighting": 38,
    "water_supply": 44,
    "public_infrastructure": 40,
    "other": 34,
}


def _match_all(patterns: tuple[re.Pattern[str], ...], text: str) -> list[str]:
    found: list[str] = []
    for re_pat in patterns:
        m = re_pat.search(text)
        if m:
            label = m.group(0).lower().strip()
            if label not in found:
                found.append(label)
    return found


def _truncate(text: str, max_len: int) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _first_sentence(text: str) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    m = re.match(r"^(.{12,200}?[.!?।])(\s|$)", clean)
    return _truncate(m.group(1) if m else clean, 170)


def classify_with_rules(
    *,
    description: str,
    language: str,
    ward_number: int,
    municipality_name: str,
    translated_description: str | None = None,
    category_hint: str | None = None,
    image_count: int = 0,
) -> dict[str, Any]:
    english_text = translated_description if (language == "ne" and translated_description) else description
    combined = f"{english_text}\n{description}"

    best_key: str | None = None
    best_score = 0
    hits_by_category: dict[str, list[str]] = {}
    for key, patterns in CATEGORY_PATTERNS.items():
        hits = _match_all(patterns, combined)
        hits_by_category[key] = hits
        if len(hits) > best_score:
            best_score = len(hits)
            best_key = key

    if category_hint:
        category = best_key if (best_key and best_score >= 2) else category_hint
    else:
        category = best_key or "other"

    high_signals = _match_all(HIGH_RISK_SIGNALS, combined)
    moderate_signals = _match_all(MODERATE_SIGNALS, combined)
    score = CATEGORY_SEVERITY_BASE.get(category, 34)
    score += min(len(high_signals), 3) * 16
    score += min(len(moderate_signals), 4) * 5
    category_hits = len(hits_by_category.get(category, []))
    score += min(max(category_hits - 1, 0), 3) * 3
    if image_count > 0:
        score += 2

    if score >= 85:
        severity = "critical"
    elif score >= 62:
        severity = "high"
    elif score >= 42:
        severity = "medium"
    else:
        severity = "low"

    if category == "road_safety" and severity == "medium":
        severity = "high"
    priority_score = max(5, min(100, round(score)))

    label = CATEGORY_LABELS.get(category, "Other Civic Issue")
    place = f"Ward {ward_number}, {municipality_name}"
    if language == "en":
        summary = f"{label} in {place}: {_first_sentence(description)}"
    elif translated_description:
        summary = f"{label} in {place}: {_first_sentence(translated_description)}"
    else:
        summary = f"{label} reported in {place}. Original report is in Nepali; English translation is pending."
    summary = _truncate(summary, 280)

    department_key = category_to_department_key(category)
    hazards = list(dict.fromkeys([*(hits_by_category.get(category, [])), *high_signals]))[:8]

    return {
        "engine": "rules",
        "model": None,
        "category": category,
        "severity": severity,
        "priorityScore": priority_score,
        "summary": summary,
        "departmentKey": department_key,
        "entities": {
            "hazards": hazards,
            "urgencySignals": [*high_signals, *moderate_signals][:8],
            "language": language,
        },
        "imageFindings": [],
        "reasoning": f"Rule-based baseline: {category_hits} category keyword match(es) for {label}; {len(high_signals)} high-risk and {len(moderate_signals)} moderate urgency signal(s).",
    }

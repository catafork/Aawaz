"""OpenAI-compatible LLM refinement (with optional vision)."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from backend.config import config
from backend.domain.constants import CATEGORIES, CATEGORY_KEYS, DEPARTMENT_KEYS, DEPARTMENTS, SEVERITIES

SEVERITY_FALLBACK_PRIORITY = {"low": 25, "medium": 45, "high": 68, "critical": 88}

SYSTEM_PROMPT = f"""You are Aawaz, a civic incident analyst supporting municipalities in Nepal.
Analyse the citizen report and return ONLY a valid JSON object (no markdown, no commentary) with this shape:
{{
  "category": one of {json.dumps(CATEGORY_KEYS)},
  "severity": one of {json.dumps(SEVERITIES)},
  "priorityScore": integer 0-100,
  "summary": "one or two concise factual English sentences, max 240 characters",
  "departmentKey": one of {json.dumps(DEPARTMENT_KEYS)},
  "entities": {{ "hazards": string[], "locationHints": string[], "urgencySignals": string[] }},
  "imageFindings": string[],
  "reasoning": "one short sentence explaining the severity/category choice"
}}

Category definitions:
{chr(10).join(f"- {c['key']}: {c['label']}" for c in CATEGORIES)}

Department keys:
{chr(10).join(f"- {d['key']}: {d['name']}" for d in DEPARTMENTS)}

Severity guide:
- critical: immediate danger to life or a major hazard (injuries, live wires, structural collapse, sinkhole in traffic).
- high: significant risk or major disruption affecting many people (deep pothole on a busy road, blocked drain flooding homes, accident black spot).
- medium: a real problem that needs attention but is not immediately dangerous.
- low: minor or cosmetic issue.

Rules:
- Base every claim only on the report text and attached photos. Do not invent locations, numbers or causes.
- If photos are attached, use visible details as imageFindings; leave imageFindings empty when no photos are given.
- Never say the issue is resolved, never assign blame, and never give legal or medical advice.
- Summaries must be in English, neutral and factual."""


class _EntitiesModel(BaseModel):
    hazards: list[str] = Field(default_factory=list, max_length=10)
    locationHints: list[str] = Field(default_factory=list, max_length=6)
    urgencySignals: list[str] = Field(default_factory=list, max_length=10)


class _LlmResponseModel(BaseModel):
    category: str
    severity: str
    priorityScore: float | None = None
    summary: str = Field(min_length=10, max_length=400)
    departmentKey: str
    entities: _EntitiesModel | None = None
    imageFindings: list[str] = Field(default_factory=list, max_length=6)
    reasoning: str = Field(default="", max_length=800)


def llm_configured() -> bool:
    return bool(config.ai.api_key)


def _build_user_content(inp: dict[str, Any], include_images: bool) -> Any:
    baseline = inp["baseline"]
    lines = [
        f"Municipality: {inp['municipalityName']}, {inp['districtName']}, Nepal",
        f"Ward: {inp['wardNumber']}",
        f"Report language: {'Nepali' if inp['language'] == 'ne' else 'English'}",
        f"Citizen-selected category hint: {inp.get('categoryHint') or 'none'}",
        f"Rule-based baseline suggestion: category={baseline['category']}, severity={baseline['severity']}, departmentKey={baseline['departmentKey']}",
        "",
        "Original report:",
        inp["description"],
    ]
    if inp["language"] == "ne" and inp.get("translatedDescription"):
        lines.extend(["", "English translation of the report:", inp["translatedDescription"]])
    images: list[bytes] = inp.get("images") or []
    lines.extend(["", f"Attached photos: {len(images)}" if (include_images and images) else "Attached photos: not provided to you"])
    text_part = {"type": "text", "text": "\n".join(lines)}
    if not include_images or not images:
        return text_part
    return [
        text_part,
        *[
            {"type": "image_url", "image_url": {"url": f"data:image/webp;base64,{base64.b64encode(buf).decode('ascii')}"}}
            for buf in images
        ],
    ]


class _ProviderStatusError(RuntimeError):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


async def _call_chat_completions(model: str, content: Any) -> str:
    timeout = config.ai.timeout_ms / 1000.0
    async with httpx.AsyncClient(timeout=timeout) as client:
        res = await client.post(
            f"{config.ai.base_url}/chat/completions",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {config.ai.api_key}"},
            json={
                "model": model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": content},
                ],
            },
        )
    data = res.json() if res.content else {}
    if not res.is_success:
        msg = (data.get("error") or {}).get("message") or f"HTTP {res.status_code}"
        raise _ProviderStatusError(f"AI provider error: {msg}", res.status_code)
    raw = ((data.get("choices") or [{}])[0].get("message") or {}).get("content")
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        return "".join(part.get("text", "") for part in raw if isinstance(part, dict))
    raise RuntimeError("AI provider returned an empty response.")


def _extract_json(text: str) -> Any:
    cleaned = re.sub(r"^```(?:json)?", "", text.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise RuntimeError("AI response was not valid JSON.")


async def refine_with_llm(inp: dict[str, Any]) -> dict[str, Any]:
    if not llm_configured():
        raise RuntimeError("AI provider is not configured.")
    use_vision = config.ai.vision_enabled and bool(inp.get("images"))
    model = config.ai.vision_model if use_vision else config.ai.model

    try:
        raw_text = await _call_chat_completions(model, _build_user_content(inp, use_vision))
    except _ProviderStatusError as err:
        if use_vision and err.status in (400, 404, 422):
            raw_text = await _call_chat_completions(config.ai.model, _build_user_content(inp, False))
        else:
            raise

    try:
        parsed = _LlmResponseModel.model_validate(_extract_json(raw_text))
    except ValidationError as err:
        raise RuntimeError(f"AI response failed validation: {err.errors()[0]['msg']}") from err

    if parsed.category not in CATEGORY_KEYS or parsed.severity not in SEVERITIES or parsed.departmentKey not in DEPARTMENT_KEYS:
        raise RuntimeError("AI response contained unsupported category, severity or departmentKey.")

    score = parsed.priorityScore if parsed.priorityScore is not None else SEVERITY_FALLBACK_PRIORITY.get(parsed.severity, 45)
    priority_score = max(1, min(100, round(score)))

    return {
        "engine": "llm",
        "model": model,
        "category": parsed.category,
        "severity": parsed.severity,
        "priorityScore": priority_score,
        "summary": re.sub(r"\s+", " ", parsed.summary).strip()[:400],
        "departmentKey": parsed.departmentKey,
        "entities": {
            "hazards": parsed.entities.hazards if parsed.entities else [],
            "urgencySignals": parsed.entities.urgencySignals if parsed.entities else [],
            "locationHints": parsed.entities.locationHints if parsed.entities else [],
            "language": inp["language"],
        },
        "imageFindings": parsed.imageFindings,
        "reasoning": parsed.reasoning,
    }

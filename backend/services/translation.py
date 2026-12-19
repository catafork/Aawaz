"""Nepali -> English translation via Azure AI Translator."""

from __future__ import annotations

from typing import Any

import httpx

from backend.config import config


def translation_configured() -> bool:
    return bool(config.azure_translator.key)


async def translate_to_english(text: str) -> dict[str, Any]:
    trimmed = text.strip()
    if not trimmed:
        return {"status": "completed", "translatedText": "", "provider": "azure"}
    if not translation_configured():
        return {
            "status": "unavailable",
            "translatedText": None,
            "provider": "azure",
            "error": "Translation provider is not configured.",
        }

    url = f"{config.azure_translator.endpoint}/translate?api-version=3.0&from=ne&to=en"
    headers = {
        "Content-Type": "application/json",
        "Ocp-Apim-Subscription-Key": config.azure_translator.key,
    }
    if config.azure_translator.region:
        headers["Ocp-Apim-Subscription-Region"] = config.azure_translator.region

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(url, headers=headers, json=[{"Text": trimmed}])
        if not res.is_success:
            body = res.text[:160]
            return {
                "status": "failed",
                "translatedText": None,
                "provider": "azure",
                "error": f"Azure Translator returned {res.status_code}" + (f": {body}" if body else ""),
            }
        data = res.json()
        translated = (((data or [{}])[0].get("translations") or [{}])[0].get("text") or "").strip()
        if not translated:
            return {"status": "failed", "translatedText": None, "provider": "azure", "error": "Translation provider returned no text."}
        return {"status": "completed", "translatedText": translated, "provider": "azure"}
    except httpx.TimeoutException:
        return {"status": "failed", "translatedText": None, "provider": "azure", "error": "Translation request timed out."}
    except Exception:
        return {"status": "failed", "translatedText": None, "provider": "azure", "error": "Could not reach the translation provider."}

"""Nepali speech-to-text via Deepgram (Nova-3)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from backend.config import config
from backend.lib.errors import AppError


def speech_configured() -> bool:
    return bool(config.deepgram.api_key)


async def transcribe_audio(audio: bytes, mimetype: str) -> dict[str, Any]:
    if not speech_configured():
        raise AppError(
            503,
            "speech_not_configured",
            "Voice transcription is not configured on this server. Set DEEPGRAM_API_KEY to enable it.",
        )

    params = urlencode({
        "model": config.deepgram.model,
        "language": config.deepgram.language,
        "smart_format": "true",
        "punctuate": "true",
    })
    url = f"https://api.deepgram.com/v1/listen?{params}"

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            res = await client.post(
                url,
                headers={
                    "Authorization": f"Token {config.deepgram.api_key}",
                    "Content-Type": mimetype or "audio/webm",
                },
                content=audio,
            )
    except httpx.TimeoutException:
        raise AppError(504, "speech_timeout", "The speech service took too long to respond. Please try again.")
    except httpx.HTTPError:
        raise AppError(504, "speech_timeout", "Could not reach the speech service.")

    try:
        raw = res.json()
    except Exception:
        raw = None

    if not res.is_success:
        if res.status_code in (401, 403):
            raise AppError(502, "speech_auth_failed", "The speech provider rejected the server credentials. Check DEEPGRAM_API_KEY.")
        msg = (raw or {}).get("err_msg") or (raw or {}).get("reason") or f"HTTP {res.status_code}"
        raise AppError(502, "speech_failed", f"Speech recognition failed: {msg}")

    alternatives = (((raw or {}).get("results") or {}).get("channels") or [{}])[0].get("alternatives") or [{}]
    transcript = (alternatives[0].get("transcript") or "").strip()
    if not transcript:
        raise AppError(422, "no_speech_detected", "No speech was detected in the recording. Please record again and speak clearly.")

    return {
        "transcript": transcript,
        "provider": "deepgram",
        "model": config.deepgram.model,
        "language": config.deepgram.language,
        "durationSeconds": ((raw or {}).get("metadata") or {}).get("duration"),
    }

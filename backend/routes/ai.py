"""Speech transcription (Deepgram) and translation preview (Azure Translator) routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from starlette.datastructures import UploadFile

from backend.config import config
from backend.lib.errors import AppError, bad_request
from backend.middleware.auth import require_auth, require_profile
from backend.middleware.rate_limit import limit_with, speech_limiter, translate_limiter
from backend.services.speech import speech_configured, transcribe_audio
from backend.services.translation import translate_to_english, translation_configured

router = APIRouter(prefix="/api", tags=["ai"])


def _is_supported_audio_mime(mimetype: str) -> bool:
    mime = mimetype.lower().split(";")[0].strip()
    return mime.startswith("audio/") or mime in ("video/webm", "video/mp4", "application/octet-stream")


@router.get("/speech/status")
def speech_status() -> dict[str, Any]:
    return {
        "configured": speech_configured(),
        "provider": "deepgram",
        "model": config.deepgram.model,
        "language": config.deepgram.language,
    }


@router.post("/speech/transcribe", dependencies=[Depends(limit_with(speech_limiter))])
async def speech_transcribe(
    request: Request,
    _actor: dict[str, Any] = Depends(require_profile),
) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" not in content_type:
        raise bad_request("audio_required", "No audio recording was received.")
    form = await request.form()
    audio_file = form.get("audio")
    if not isinstance(audio_file, UploadFile):
        raise bad_request("audio_required", "No audio recording was received.")
    mime = audio_file.content_type or "audio/webm"
    if not _is_supported_audio_mime(mime):
        raise AppError(400, "unsupported_audio", "Unsupported audio format. Please record again.")
    audio_bytes = await audio_file.read(config.uploads.max_audio_bytes + 1)
    if len(audio_bytes) > config.uploads.max_audio_bytes:
        raise AppError(413, "file_too_large", "An uploaded file is too large.")

    result = await transcribe_audio(audio_bytes, mime.split(";")[0])
    return {
        "transcript": result["transcript"],
        "language": "ne" if config.deepgram.language == "ne" else config.deepgram.language,
        "provider": result["provider"],
        "model": result["model"],
        "durationSeconds": result["durationSeconds"],
    }


@router.get("/status")
def translate_status() -> dict[str, Any]:
    return {"configured": translation_configured(), "provider": "azure", "from": "ne", "to": "en"}


class TranslateBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def _clean_text(cls, v: str) -> str:
        t = v.strip()
        if not t:
            raise ValueError("Enter some Nepali text to translate.")
        if len(t) > 2000:
            raise ValueError("Text is too long to translate.")
        return t


@router.post("/translate", dependencies=[Depends(limit_with(translate_limiter))])
async def translate_preview(
    body: TranslateBody,
    _actor: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    result = await translate_to_english(body.text)
    return {"status": result["status"], "translatedText": result["translatedText"], "provider": result["provider"]}

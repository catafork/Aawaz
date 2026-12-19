from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_ROOT.parent

# Load .env from repo root first, then backend/.env (existing env vars win).
load_dotenv(REPO_ROOT / ".env", override=False)
load_dotenv(BACKEND_ROOT / ".env", override=False)


def _bool(value: str | None, fallback: bool) -> bool:
    if value is None or value == "":
        return fallback
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _trim_slash(url: str) -> str:
    return url.rstrip("/")


@dataclass(frozen=True)
class GoogleConfig:
    client_id: str
    client_secret: str
    redirect_uri: str


@dataclass(frozen=True)
class AiConfig:
    api_key: str
    base_url: str
    model: str
    vision_model: str
    vision_enabled: bool
    timeout_ms: int


@dataclass(frozen=True)
class DeepgramConfig:
    api_key: str
    model: str
    language: str


@dataclass(frozen=True)
class AzureTranslatorConfig:
    key: str
    region: str
    endpoint: str


@dataclass(frozen=True)
class UploadConfig:
    max_images_per_report: int = 4
    max_image_bytes: int = 8 * 1024 * 1024
    max_audio_bytes: int = 15 * 1024 * 1024
    max_image_dimension: int = 1600


@dataclass(frozen=True)
class MunicipalAdminConfig:
    username: str
    password: str


@dataclass
class AppConfig:
    node_env: str
    is_prod: bool
    port: int
    app_url: str
    api_url: str
    database_path: str
    upload_dir: Path
    frontend_dir: Path
    data_dir: Path
    session_secret: str
    session_ttl_days: int
    dev_auth: bool
    municipal_admin: MunicipalAdminConfig
    google: GoogleConfig
    ai: AiConfig
    deepgram: DeepgramConfig
    azure_translator: AzureTranslatorConfig
    uploads: UploadConfig
    trust_proxy: bool


def load_config() -> AppConfig:
    node_env = os.getenv("NODE_ENV") or os.getenv("APP_ENV") or "development"
    is_prod = node_env == "production"
    port = int(os.getenv("PORT", "4000"))

    session_secret = os.getenv("SESSION_SECRET", "")
    if not session_secret:
        if is_prod:
            session_secret = secrets.token_hex(32)
            print("[config] SESSION_SECRET is not set — using an ephemeral secret. Set it in production.")
        else:
            session_secret = "aawaz-development-only-secret-change-me"

    db_env = os.getenv("DATABASE_PATH")
    if db_env == ":memory:":
        database_path = ":memory:"
    elif db_env:
        database_path = str(Path(db_env).resolve())
    else:
        database_path = str((BACKEND_ROOT / "var" / "aawaz.db").resolve())

    upload_env = os.getenv("UPLOAD_DIR")
    upload_dir = Path(upload_env).resolve() if upload_env else (BACKEND_ROOT / "var" / "uploads").resolve()

    frontend_env = os.getenv("FRONTEND_DIR") or os.getenv("FRONTEND_DIST")
    frontend_dir = Path(frontend_env).resolve() if frontend_env else (REPO_ROOT / "frontend").resolve()

    ai_model = os.getenv("AI_MODEL", "gpt-4o-mini")
    ai_vision_model = os.getenv("AI_VISION_MODEL") or ai_model

    return AppConfig(
        node_env=node_env,
        is_prod=is_prod,
        port=port,
        app_url=_trim_slash(os.getenv("APP_URL") or f"http://localhost:{port}"),
        api_url=_trim_slash(os.getenv("API_URL") or f"http://localhost:{port}"),
        database_path=database_path,
        upload_dir=upload_dir,
        frontend_dir=frontend_dir,
        data_dir=(BACKEND_ROOT / "data").resolve(),
        session_secret=session_secret,
        session_ttl_days=int(os.getenv("SESSION_TTL_DAYS", "30")),
        dev_auth=_bool(os.getenv("DEV_AUTH"), False if is_prod else True),
        municipal_admin=MunicipalAdminConfig(
            username=os.getenv("MUNICIPAL_ADMIN_USER", "admin"),
            password=os.getenv("MUNICIPAL_ADMIN_PASS", "admin123"),
        ),
        google=GoogleConfig(
            client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
            client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
            redirect_uri=os.getenv("GOOGLE_REDIRECT_URI") or f"http://localhost:{port}/api/auth/google/callback",
        ),
        ai=AiConfig(
            api_key=os.getenv("AI_API_KEY", ""),
            base_url=_trim_slash(os.getenv("AI_BASE_URL", "https://api.openai.com/v1")),
            model=ai_model,
            vision_model=ai_vision_model,
            vision_enabled=_bool(os.getenv("AI_VISION"), True),
            timeout_ms=int(os.getenv("AI_TIMEOUT_MS", "25000")),
        ),
        deepgram=DeepgramConfig(
            api_key=os.getenv("DEEPGRAM_API_KEY", ""),
            model=os.getenv("DEEPGRAM_MODEL", "nova-3"),
            language=os.getenv("DEEPGRAM_LANGUAGE", "ne"),
        ),
        azure_translator=AzureTranslatorConfig(
            key=os.getenv("AZURE_TRANSLATOR_KEY", ""),
            region=os.getenv("AZURE_TRANSLATOR_REGION", ""),
            endpoint=_trim_slash(os.getenv("AZURE_TRANSLATOR_ENDPOINT", "https://api.cognitive.microsofttranslator.com")),
        ),
        uploads=UploadConfig(),
        trust_proxy=_bool(os.getenv("TRUST_PROXY"), False),
    )


config = load_config()

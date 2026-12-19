"""Aawaz FastAPI application factory and Uvicorn entrypoint."""

from __future__ import annotations

import mimetypes
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

# Allow running either `python -m backend.main` or `python backend/main.py`
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/manifest+json", ".webmanifest")

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.config import config
from backend.db.database import close_db
from backend.db.seed import ensure_base_data, ensure_demo_passwords
from backend.lib.errors import AppError, not_found
from backend.lib.time_utils import now_iso
from backend.middleware.rate_limit import api_limiter
from backend.routes.ai import router as ai_router
from backend.routes.auth import router as auth_router
from backend.routes.community import router as community_router
from backend.routes.locations import router as locations_router
from backend.routes.me import router as me_router
from backend.routes.municipal import router as municipal_router
from backend.routes.reports import router as reports_router
from backend.services.ai import llm_configured
from backend.services.auth import google_configured
from backend.services.pipeline import refinement_idle
from backend.services.speech import speech_configured
from backend.services.translation import translation_configured

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://tile.openstreetmap.org; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "manifest-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        config.upload_dir.mkdir(parents=True, exist_ok=True)
        ensure_base_data()
        ensure_demo_passwords()
        yield
        await refinement_idle()
        close_db()

    app = FastAPI(title="Aawaz API", version="1.0.0", docs_url=None if config.is_prod else "/api/docs", lifespan=lifespan)

    if not config.is_prod:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[
                "http://localhost:5500",
                "http://127.0.0.1:5500",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            ],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def security_and_rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api"):
            try:
                api_limiter.check(request)
            except AppError as err:
                return JSONResponse(status_code=err.status, content={"error": {"code": err.code, "message": err.message}})

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
        # Static assets are unhashed ES modules/CSS; always revalidate so upgrades are picked up.
        if request.url.path.startswith(("/static/", "/icons/")):
            response.headers.setdefault("Cache-Control", "no-cache")
        if config.is_prod and "Content-Security-Policy" not in response.headers:
            response.headers["Content-Security-Policy"] = CSP_HEADER
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(_req: Request, err: AppError) -> JSONResponse:
        payload: dict[str, Any] = {"code": err.code, "message": err.message}
        if err.details is not None:
            payload["details"] = err.details
        return JSONResponse(status_code=err.status, content={"error": payload})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_req: Request, err: RequestValidationError) -> JSONResponse:
        issues = [{"path": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in err.errors()]
        first = issues[0] if issues else None
        msg = (f"{first['path']}: {first['message']}" if first["path"] else first["message"]) if first else "Invalid request."
        return JSONResponse(status_code=400, content={"error": {"code": "validation_error", "message": msg, "details": issues}})

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_req: Request, err: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if err.status_code == 404 else "http_error"
        return JSONResponse(status_code=err.status_code, content={"error": {"code": code, "message": str(err.detail)}})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(req: Request, err: Exception) -> JSONResponse:
        print(f"[error] {req.method} {req.url.path}: {err}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Something went wrong on our side. Please try again."}},
        )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "aawaz-api",
            "time": now_iso(),
            "features": {
                "llm": llm_configured(),
                "speech": speech_configured(),
                "translation": translation_configured(),
                "googleAuth": google_configured(),
                "devAuth": config.dev_auth,
            },
        }

    app.include_router(auth_router)
    app.include_router(me_router)
    app.include_router(locations_router)
    app.include_router(reports_router)
    app.include_router(ai_router)
    app.include_router(community_router)
    app.include_router(municipal_router)

    @app.get("/uploads/{filename}")
    def serve_upload(filename: str) -> FileResponse:
        safe = Path(filename).name
        if not safe or safe != filename or safe.startswith("."):
            raise not_found("File not found.")
        target = (config.upload_dir / safe).resolve()
        upload_root = config.upload_dir.resolve()
        if upload_root not in target.parents or not target.is_file():
            raise not_found("File not found.")
        media_type = "image/webp" if target.suffix.lower() == ".webp" else None
        return FileResponse(
            target,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=604800, immutable", "X-Content-Type-Options": "nosniff"},
        )

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def api_not_found(rest: str) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "API endpoint not found."}})

    frontend_dir = config.frontend_dir
    if frontend_dir.is_dir():
        static_dir = frontend_dir / "static"
        icons_dir = frontend_dir / "icons"
        if static_dir.is_dir():
            app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
        if icons_dir.is_dir():
            app.mount("/icons", StaticFiles(directory=str(icons_dir)), name="icons")

        @app.get("/sw.js")
        def service_worker() -> FileResponse:
            return FileResponse(
                frontend_dir / "sw.js",
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache"},
            )

        @app.get("/manifest.webmanifest")
        def manifest() -> FileResponse:
            return FileResponse(
                frontend_dir / "manifest.webmanifest",
                media_type="application/manifest+json",
                headers={"Cache-Control": "no-cache"},
            )

        @app.get("/favicon.svg")
        def favicon() -> FileResponse:
            return FileResponse(frontend_dir / "favicon.svg", media_type="image/svg+xml")

        index_html = frontend_dir / "index.html"

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str) -> HTMLResponse:
            if full_path.startswith("uploads/") or full_path == "uploads":
                raise not_found("File not found.")
            if not index_html.is_file():
                raise not_found("Frontend index.html not found.")
            html = index_html.read_text(encoding="utf-8").replace("<head>", '<head>\n    <base href="/" />', 1)
            return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    config.upload_dir.mkdir(parents=True, exist_ok=True)
    base = ensure_base_data()
    flag = lambda v: "configured" if v else "not configured"
    print(f"\nAawaz API listening on http://localhost:{config.port}  ({config.node_env})")
    print(f"  Web app URL      : {config.app_url}")
    print(f"  Database         : {config.database_path}")
    print(f"  Base data        : {'seeded now' if base['seeded'] else 'already present'}")
    print(f"  Google OAuth     : {flag(google_configured())}")
    print(f"  AI (LLM)         : {flag(llm_configured())}")
    print(f"  Speech (Deepgram): {flag(speech_configured())}")
    print(f"  Translation      : {flag(translation_configured())}")
    print(f"  Dev sign-in      : {'enabled (development only)' if config.dev_auth else 'disabled'}\n")
    uvicorn.run("backend.main:app", host="0.0.0.0", port=config.port, reload=not config.is_prod)

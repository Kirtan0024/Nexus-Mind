"""Main FastAPI application entry point for NexusMind v1.0.0."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import BASE_DIR, get_settings
from backend.database import init_db
from backend.exceptions import configure_logging, register_exception_handlers
from backend.rate_limiter import SlidingWindowRateLimiter
from backend.routes import auth, chat, conversations
from backend.version import APP_DESCRIPTION, APP_NAME, APP_VERSION

FRONTEND_DIR: Path = BASE_DIR / "frontend"
logger = logging.getLogger("nexusmind.main")


def create_app() -> FastAPI:
    """Application factory supporting local runtime and isolated testing."""
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        logger.info(
            "Starting %s v%s (env=%s, provider=%s, model=%s, ai_configured=%s)",
            settings.app_name,
            settings.app_version,
            settings.environment,
            settings.ai_provider,
            settings.ai_model,
            settings.is_ai_configured,
        )
        yield
        logger.info("Shutting down %s v%s", settings.app_name, settings.app_version)

    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        description=APP_DESCRIPTION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # Shared rate limiter state
    app.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )

    # CORS configuration (allows local dev across ports when needed)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    # Basic security headers
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    # Exception handlers
    register_exception_handlers(app)

    # API routes
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)

    # Serve frontend static assets cleanly from the same origin
    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        def serve_index():
            return FileResponse(str(FRONTEND_DIR / "index.html"))

        @app.get("/favicon.ico", include_in_schema=False)
        def serve_favicon():
            svg_path = FRONTEND_DIR / "favicon.svg"
            if svg_path.exists():
                return FileResponse(str(svg_path), media_type="image/svg+xml")
            return FileResponse(str(FRONTEND_DIR / "index.html"))

    return app


app = create_app()

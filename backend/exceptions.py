"""Custom application exceptions, safe error handlers, and logging setup."""

from __future__ import annotations

import logging
import re

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.version import APP_NAME

logger = logging.getLogger("nexusmind")

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|authorization|bearer|x-goog-api-key|secret|token)([\"']?\s*[:=]\s*[\"']?)([^\s\"',&;]+)"
)


class SecretRedactingFilter(logging.Filter):
    """Prevents accidental API key or token leakage in application logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
            redacted = _SECRET_PATTERN.sub(r"\1\2[REDACTED]", message)
            if redacted != message:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure structured, safe console logging."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=numeric_level,
            format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        )
    else:
        root_logger.setLevel(numeric_level)

    redactor = SecretRedactingFilter()
    for handler in root_logger.handlers:
        if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
            handler.addFilter(redactor)

    logger.setLevel(numeric_level)


class NexusMindError(Exception):
    """Base application exception mapped to structured JSON API responses."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, *, status_code: int | None = None, error_code: str | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class ConversationNotFoundError(NexusMindError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "CONVERSATION_NOT_FOUND"


class AuthenticationError(NexusMindError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "AUTH_REQUIRED"


class ConflictError(NexusMindError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"


class ValidationFailedError(NexusMindError):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "VALIDATION_ERROR"


class AIServiceNotConfiguredError(NexusMindError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "AI_NOT_CONFIGURED"


class AIServiceAuthError(NexusMindError):
    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "AI_AUTH_ERROR"


class AIServiceRateLimitError(NexusMindError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_code = "AI_RATE_LIMITED"


class AIServiceTimeoutError(NexusMindError):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    error_code = "AI_TIMEOUT"


class AIServiceUnavailableError(NexusMindError):
    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "AI_UNAVAILABLE"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers to the FastAPI app."""

    @app.exception_handler(NexusMindError)
    async def handle_nexusmind_error(_request: Request, exc: NexusMindError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.error_code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            details.append(f"{loc}: {msg}" if loc else msg)
        summary = "; ".join(details) if details else "Invalid request payload."
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"error": {"code": "VALIDATION_ERROR", "message": summary}},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = str(exc.detail) if exc.detail else "Request failed."
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": message}},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error inside %s: %s", APP_NAME, type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected server error occurred. Please try again.",
                }
            },
        )

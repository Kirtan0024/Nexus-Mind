"""Health check, authenticated text/multimodal chat, and private attachment routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from backend.ai_service import BaseAIProvider, get_ai_service
from backend.auth_service import get_current_user
from backend.chat_service import (
    get_attachment_or_raise,
    process_chat_message,
    process_multimodal_chat_message,
)
from backend.config import Settings, get_settings
from backend.database import check_db_connection, get_db
from backend.exceptions import ConversationNotFoundError, ValidationFailedError
from backend.media_service import get_media_path, validate_uploaded_media
from backend.models import User
from backend.rate_limiter import create_rate_limit_response
from backend.schemas import ChatRequest, ChatResponse, HealthResponse

router = APIRouter(prefix="/api", tags=["Chat & Health"])

_VALID_LANGUAGES = {"auto", "en", "hi", "gu"}


@router.get("/health", response_model=HealthResponse, summary="Check backend health")
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health, version, DB status, and safe AI configuration flags."""
    db_ok = check_db_connection()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database="connected" if db_ok else "disconnected",
        ai_configured=settings.is_ai_configured,
        ai_provider=settings.ai_provider,
        ai_model=settings.ai_model,
        auth_enabled=True,
    )


@router.post("/chat", response_model=ChatResponse, summary="Send a text message to NexusMind")
async def send_chat_message(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ai_service: BaseAIProvider = Depends(get_ai_service),
    settings: Settings = Depends(get_settings),
) -> ChatResponse | JSONResponse:
    """Send a user message (creating or continuing a private conversation)."""
    if settings.rate_limit_enabled:
        limiter = request.app.state.rate_limiter
        allowed, retry_after = limiter.check(f"user:{current_user.id}")
        if not allowed:
            return create_rate_limit_response(retry_after)

    return await process_chat_message(
        db=db,
        user_id=current_user.id,
        ai_service=ai_service,
        settings=settings,
        request=payload,
    )


@router.post(
    "/chat/multimodal",
    response_model=ChatResponse,
    summary="Send a photo or video (with optional message) to NexusMind",
)
async def send_multimodal_chat_message(
    request: Request,
    file: UploadFile = File(...),
    message: str = Form(""),
    conversation_id: str | None = Form(None),
    language: str = Form("auto"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ai_service: BaseAIProvider = Depends(get_ai_service),
    settings: Settings = Depends(get_settings),
) -> ChatResponse | JSONResponse:
    """Upload an image or video and receive an AI explanation in the user's language."""
    if settings.rate_limit_enabled:
        limiter = request.app.state.rate_limiter
        allowed, retry_after = limiter.check(f"user:{current_user.id}")
        if not allowed:
            return create_rate_limit_response(retry_after)

    normalized_lang = (language or "auto").strip().lower()
    if normalized_lang not in _VALID_LANGUAGES:
        raise ValidationFailedError("Invalid language code. Choose auto, en, hi, or gu.")

    raw_bytes = await file.read()
    validated_media = validate_uploaded_media(
        filename=file.filename,
        content_type=file.content_type,
        data=raw_bytes,
        settings=settings,
    )
    cleaned_conv_id = conversation_id.strip() if conversation_id and conversation_id.strip() else None

    return await process_multimodal_chat_message(
        db=db,
        user_id=current_user.id,
        ai_service=ai_service,
        settings=settings,
        message=message,
        conversation_id=cleaned_conv_id,
        language=normalized_lang,  # type: ignore[arg-type]
        media=validated_media,
    )


@router.get("/attachments/{attachment_id}", summary="Retrieve a private uploaded photo or video")
def get_attachment(
    attachment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Safely serve a stored attachment file belonging strictly to the current user."""
    attachment = get_attachment_or_raise(db, attachment_id, user_id=current_user.id)
    file_path = get_media_path(attachment.stored_filename)
    if file_path is None:
        raise ConversationNotFoundError("Attachment file is no longer available.")
    return FileResponse(
        path=str(file_path),
        media_type=attachment.mime_type,
        filename=attachment.original_filename,
        content_disposition_type="inline",
    )

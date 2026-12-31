"""Business logic for private per-user conversations, media uploads, and AI chat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.ai_service import BaseAIProvider, ChatTurn, MediaAttachment
from backend.config import Settings
from backend.exceptions import ConversationNotFoundError, ValidationFailedError
from backend.language import build_system_prompt, resolve_language
from backend.media_service import (
    ValidatedMedia,
    default_prompt_for_media,
    delete_media_files,
    save_media_file,
)
from backend.models import Attachment, Conversation, Message, utc_now
from backend.schemas import (
    AttachmentOut,
    ChatRequest,
    ChatResponse,
    ConversationDetailOut,
    ConversationOut,
    LanguageCode,
    MessageOut,
)


def generate_conversation_title(first_message: str, max_length: int = 56) -> str:
    """Create a concise, Unicode-safe conversation title from the first prompt."""
    normalized = " ".join(first_message.split()).strip()
    if not normalized:
        return "New Chat"
    if len(normalized) <= max_length:
        return normalized
    truncated = normalized[:max_length].rsplit(" ", 1)[0].strip()
    if len(truncated) < 12:
        truncated = normalized[:max_length].strip()
    return f"{truncated}..."


def serialize_attachment(attachment: Attachment) -> AttachmentOut:
    return AttachmentOut(
        id=attachment.id,
        message_id=attachment.message_id,
        original_filename=attachment.original_filename,
        mime_type=attachment.mime_type,
        media_type=attachment.media_type,  # type: ignore[arg-type]
        size_bytes=attachment.size_bytes,
        url=f"/api/attachments/{attachment.id}",
        created_at=attachment.created_at,
    )


def serialize_message(message: Message) -> MessageOut:
    return MessageOut(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,  # type: ignore[arg-type]
        content=message.content,
        created_at=message.created_at,
        attachments=[serialize_attachment(att) for att in message.attachments],
    )


def create_conversation(db: Session, *, user_id: str, title: str | None = None) -> Conversation:
    """Create and persist a new empty private conversation for a user."""
    conversation = Conversation(user_id=user_id, title=title or "New Chat")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def list_conversations(db: Session, *, user_id: str) -> list[ConversationOut]:
    """Return only the specified user's conversations sorted newest-active first."""
    count_subq = (
        select(
            Message.conversation_id,
            func.count(Message.id).label("msg_count"),
        )
        .group_by(Message.conversation_id)
        .subquery()
    )

    stmt = (
        select(Conversation, func.coalesce(count_subq.c.msg_count, 0))
        .outerjoin(count_subq, Conversation.id == count_subq.c.conversation_id)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
    )

    rows = db.execute(stmt).all()
    return [
        ConversationOut(
            id=conv.id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=int(count),
        )
        for conv, count in rows
    ]


def get_conversation_or_raise(db: Session, conversation_id: str, *, user_id: str) -> Conversation:
    """Fetch a conversation strictly owned by user_id, else raise 404."""
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    )
    conversation = db.scalar(stmt)
    if conversation is None:
        raise ConversationNotFoundError("Conversation not found.")
    return conversation


def get_attachment_or_raise(db: Session, attachment_id: str, *, user_id: str) -> Attachment:
    """Fetch an attachment strictly owned by user_id, else raise 404."""
    stmt = (
        select(Attachment)
        .join(Message, Attachment.message_id == Message.id)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Attachment.id == attachment_id,
            Conversation.user_id == user_id,
        )
    )
    attachment = db.scalar(stmt)
    if attachment is None:
        raise ConversationNotFoundError("Attachment not found.")
    return attachment


def get_conversation_messages(db: Session, conversation_id: str, *, user_id: str) -> list[Message]:
    """Fetch ordered messages (with attachments) for a user-owned conversation."""
    get_conversation_or_raise(db, conversation_id, user_id=user_id)
    stmt = (
        select(Message)
        .options(selectinload(Message.attachments))
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_conversation_detail(
    db: Session, conversation_id: str, *, user_id: str
) -> ConversationDetailOut:
    """Fetch a user-owned conversation together with all its messages and attachments."""
    conversation = get_conversation_or_raise(db, conversation_id, user_id=user_id)
    messages = get_conversation_messages(db, conversation_id, user_id=user_id)
    return ConversationDetailOut(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=len(messages),
        messages=[serialize_message(msg) for msg in messages],
    )


def delete_conversation(db: Session, conversation_id: str, *, user_id: str) -> None:
    """Delete a user-owned conversation, its messages, and uploaded media files."""
    conversation = get_conversation_or_raise(db, conversation_id, user_id=user_id)
    att_stmt = (
        select(Attachment.stored_filename)
        .join(Message, Attachment.message_id == Message.id)
        .where(Message.conversation_id == conversation_id)
    )
    stored_filenames = list(db.scalars(att_stmt).all())

    db.delete(conversation)
    db.commit()

    if stored_filenames:
        delete_media_files(stored_filenames)


async def _run_chat_turn(
    *,
    db: Session,
    user_id: str,
    ai_service: BaseAIProvider,
    settings: Settings,
    raw_message: str,
    conversation_id: str | None,
    language: LanguageCode,
    media: ValidatedMedia | None = None,
) -> ChatResponse:
    """Shared atomic orchestration for private text and photo/video chat turns."""
    cleaned_message = raw_message.strip()
    if not cleaned_message and media is None:
        raise ValidationFailedError("Message cannot be empty or whitespace only.")
    if len(cleaned_message) > settings.max_message_length:
        raise ValidationFailedError(
            f"Message is too long (maximum {settings.max_message_length} characters)."
        )

    existing_conversation: Conversation | None = None
    history_messages: list[Message] = []

    if conversation_id:
        existing_conversation = get_conversation_or_raise(db, conversation_id, user_id=user_id)
        history_stmt = (
            select(Message)
            .where(Message.conversation_id == existing_conversation.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(settings.max_history_messages)
        )
        history_messages = list(reversed(db.scalars(history_stmt).all()))

    resolution = resolve_language(cleaned_message, selected_language=language)
    prompt_text = cleaned_message or (
        default_prompt_for_media(media.media_type, resolution.language) if media else ""
    )
    system_prompt = build_system_prompt(resolution)

    turns = [ChatTurn(role=msg.role, content=msg.content) for msg in history_messages]
    ai_attachments: tuple[MediaAttachment, ...] = ()
    if media is not None:
        ai_attachments = (
            MediaAttachment(
                data=media.data,
                mime_type=media.mime_type,
                media_type=media.media_type,
                filename=media.original_filename,
            ),
        )
    turns.append(ChatTurn(role="user", content=prompt_text, attachments=ai_attachments))

    ai_result = await ai_service.generate_reply(
        system_prompt=system_prompt,
        messages=turns,
    )

    stored_filename: str | None = None
    if media is not None:
        stored_filename = save_media_file(media)

    try:
        now = utc_now()
        reply_time = max(now + timedelta(microseconds=1000), datetime.now(timezone.utc))

        title_source = cleaned_message or (
            f"Video: {media.original_filename}"
            if media and media.media_type == "video"
            else f"Photo: {media.original_filename}"
            if media
            else "New Chat"
        )

        if existing_conversation is None:
            conversation = Conversation(
                user_id=user_id,
                title=generate_conversation_title(title_source),
                created_at=now,
                updated_at=reply_time,
            )
            db.add(conversation)
            db.flush()
        else:
            conversation = existing_conversation
            if not history_messages and conversation.title == "New Chat":
                conversation.title = generate_conversation_title(title_source)
            conversation.updated_at = reply_time

        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=cleaned_message,
            created_at=now,
        )
        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=ai_result.content,
            created_at=reply_time,
        )
        db.add(user_message)
        db.add(assistant_message)
        db.flush()

        if media is not None and stored_filename is not None:
            attachment = Attachment(
                message_id=user_message.id,
                original_filename=media.original_filename,
                stored_filename=stored_filename,
                mime_type=media.mime_type,
                media_type=media.media_type,
                size_bytes=media.size_bytes,
                created_at=now,
            )
            db.add(attachment)

        db.commit()
        db.refresh(conversation)
        db.refresh(user_message)
        db.refresh(assistant_message)
    except Exception:
        db.rollback()
        if stored_filename is not None:
            delete_media_files([stored_filename])
        raise

    return ChatResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        user_message=serialize_message(user_message),
        assistant_message=serialize_message(assistant_message),
        language_used=resolution.language,
        provider=ai_result.provider,
        model=ai_result.model,
    )


async def process_chat_message(
    *,
    db: Session,
    user_id: str,
    ai_service: BaseAIProvider,
    settings: Settings,
    request: ChatRequest,
) -> ChatResponse:
    """Process a standard private text chat turn."""
    return await _run_chat_turn(
        db=db,
        user_id=user_id,
        ai_service=ai_service,
        settings=settings,
        raw_message=request.message,
        conversation_id=request.conversation_id,
        language=request.language,
        media=None,
    )


async def process_multimodal_chat_message(
    *,
    db: Session,
    user_id: str,
    ai_service: BaseAIProvider,
    settings: Settings,
    message: str,
    conversation_id: str | None,
    language: LanguageCode,
    media: ValidatedMedia,
) -> ChatResponse:
    """Process a private chat turn containing an uploaded photo or video."""
    return await _run_chat_turn(
        db=db,
        user_id=user_id,
        ai_service=ai_service,
        settings=settings,
        raw_message=message,
        conversation_id=conversation_id,
        language=language,
        media=media,
    )

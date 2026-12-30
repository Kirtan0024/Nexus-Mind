"""Conversation history management API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.chat_service import (
    create_conversation,
    delete_conversation,
    get_conversation_detail,
    get_conversation_messages,
    list_conversations,
    serialize_message,
)
from backend.database import get_db
from backend.schemas import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    DeleteConversationResponse,
    MessageOut,
)

router = APIRouter(prefix="/api/chats", tags=["Conversations"])


@router.post(
    "",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation",
)
def create_chat(
    payload: ConversationCreate | None = None,
    db: Session = Depends(get_db),
) -> ConversationOut:
    """Explicitly create an empty conversation thread."""
    title = payload.title if payload else None
    conversation = create_conversation(db, title=title)
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=0,
    )


@router.get(
    "",
    response_model=list[ConversationOut],
    summary="List saved conversations",
)
def list_chats(db: Session = Depends(get_db)) -> list[ConversationOut]:
    """Return all saved conversations ordered by most recently updated."""
    return list_conversations(db)


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailOut,
    summary="Get a conversation with its messages",
)
def get_chat(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    """Return conversation metadata and full chronological message history."""
    return get_conversation_detail(db, conversation_id)


@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageOut],
    summary="Get messages for a conversation",
)
def get_chat_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    """Return chronological messages belonging to the specified conversation."""
    messages = get_conversation_messages(db, conversation_id)
    return [serialize_message(msg) for msg in messages]


@router.delete(
    "/{conversation_id}",
    response_model=DeleteConversationResponse,
    summary="Delete a conversation",
)
def delete_chat(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> DeleteConversationResponse:
    """Delete a conversation and all its messages permanently."""
    delete_conversation(db, conversation_id)
    return DeleteConversationResponse(
        deleted=True,
        conversation_id=conversation_id,
        message="Conversation deleted successfully.",
    )

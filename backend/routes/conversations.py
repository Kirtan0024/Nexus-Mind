"""Private per-user conversation history management API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.auth_service import get_current_user
from backend.chat_service import (
    create_conversation,
    delete_conversation,
    get_conversation_detail,
    get_conversation_messages,
    list_conversations,
    serialize_message,
)
from backend.database import get_db
from backend.models import User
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
    summary="Create a new private conversation",
)
def create_chat(
    payload: ConversationCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    """Explicitly create an empty conversation owned by the current user."""
    title = payload.title if payload else None
    conversation = create_conversation(db, user_id=current_user.id, title=title)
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
    summary="List current user's saved conversations",
)
def list_chats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    """Return only the authenticated user's conversations ordered by most recent."""
    return list_conversations(db, user_id=current_user.id)


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailOut,
    summary="Get a private conversation with its messages",
)
def get_chat(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    """Return metadata and full message history for a user-owned conversation."""
    return get_conversation_detail(db, conversation_id, user_id=current_user.id)


@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageOut],
    summary="Get messages for a private conversation",
)
def get_chat_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    """Return chronological messages for a user-owned conversation."""
    messages = get_conversation_messages(db, conversation_id, user_id=current_user.id)
    return [serialize_message(msg) for msg in messages]


@router.delete(
    "/{conversation_id}",
    response_model=DeleteConversationResponse,
    summary="Delete a private conversation",
)
def delete_chat(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeleteConversationResponse:
    """Delete a user-owned conversation and all its messages permanently."""
    delete_conversation(db, conversation_id, user_id=current_user.id)
    return DeleteConversationResponse(
        deleted=True,
        conversation_id=conversation_id,
        message="Conversation deleted successfully.",
    )

"""WiseBot assistant endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_optional_user, get_session_id, rate_limit
from app.core.config import get_settings
from app.core.errors import forbidden, not_found
from app.database.session import get_db
from app.models import Conversation, User
from app.schemas import ChatIn
from app.services.chat_service import PRODUCT_QUESTIONS, handle_chat

router = APIRouter(prefix="/chat", tags=["assistant"])
settings = get_settings()
chat_limit = rate_limit("chat", 40)


@router.post("", dependencies=[Depends(chat_limit)])
async def chat(payload: ChatIn, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user),
               session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    result = await handle_chat(
        db, payload.message, conversation_id=payload.conversation_id, user_id=user.id if user else None,
        session_id=session_id, product_id=payload.product_id,
    )
    result["starter_questions"] = PRODUCT_QUESTIONS
    return result


@router.get("/history")
def chat_history(conversation_id: int | None = Query(default=None), db: Session = Depends(get_db),
                 user: User | None = Depends(get_optional_user), session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    q = db.query(Conversation).options(selectinload(Conversation.messages)).order_by(Conversation.updated_at.desc())
    q = q.filter(Conversation.user_id == user.id) if user else q.filter(Conversation.session_id == session_id)
    if conversation_id:
        conv = q.filter(Conversation.id == conversation_id).first()
        if not conv:
            raise not_found("Conversation not found")
        convs = [conv]
    else:
        convs = q.limit(25).all()
    return {
        "conversations": [
            {
                "id": c.id, "title": c.title, "context": c.context,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                "messages": [
                    {"id": m.id, "role": m.role, "content": m.content, "data": m.data,
                     "created_at": m.created_at.isoformat() if m.created_at else None}
                    for m in c.messages
                ],
            }
            for c in convs
        ]
    }


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db),
                        user: User | None = Depends(get_optional_user), session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise not_found("Conversation not found")
    owner_ok = (user and conv.user_id == user.id) or (not user and conv.session_id == session_id and conv.user_id is None)
    if not owner_ok:
        raise forbidden("You can only delete your own conversations")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted", "id": conversation_id}

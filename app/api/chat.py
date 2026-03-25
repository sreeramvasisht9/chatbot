import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ChatRequest, ChatResponse
from app.db.session import get_session_factory
from app.orchestration.chat_orchestrator import (
    IdempotencyConflict,
    handle_chat_turn,
)
from app.memory.redis_session_lock import SessionLockNotAcquired

logger = logging.getLogger(__name__)

router = APIRouter()


async def get_db():
    factory = get_session_factory()
    async with factory() as session:
        yield session


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    try:
        result = await handle_chat_turn(
            db,
            external_session_id=body.session_id,
            message=body.message,
            client_message_id=body.client_message_id,
            idempotency_key=idempotency_key,
        )
        return ChatResponse(**result)
    except SessionLockNotAcquired:
        raise HTTPException(
            status_code=429,
            detail="Session is busy processing another message. Retry shortly.",
            headers={"Retry-After": "1"},
        )
    except IdempotencyConflict:
        raise HTTPException(
            status_code=409,
            detail="Idempotency-Key reused with a different request body for this session.",
        )
    except Exception:
        await db.rollback()
        logger.exception("chat failed session_id=%s", body.session_id)
        raise

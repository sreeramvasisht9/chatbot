from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import run_stateless_agent
from app.config import Settings, get_settings
from app.memory.idempotency import (
    fingerprint_request,
    get_cached_response,
    store_idempotent_response,
)
from app.memory.postgres_store import DuplicateClientMessageId, PostgresConversationStore
from app.memory.redis_session_lock import SessionLockNotAcquired, session_lock_factory
from app.tool import build_default_registry
from app.utils.retry import async_retry

logger = logging.getLogger(__name__)


class IdempotencyConflict(Exception):
    pass


async def handle_chat_turn(
    db: AsyncSession,
    *,
    external_session_id: str,
    message: str,
    client_message_id: str | None,
    idempotency_key: str | None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    tools = build_default_registry()
    fingerprint = fingerprint_request(external_session_id, message, client_message_id)

    lock = session_lock_factory(settings, external_session_id)
    try:
        async with lock:
            cached = await get_cached_response(
                db,
                settings,
                idempotency_key=idempotency_key,
                external_session_id=external_session_id,
                fingerprint=fingerprint,
            )
            if cached and cached.get("__conflict__"):
                raise IdempotencyConflict()
            if cached:
                await db.commit()
                return cached

            store = PostgresConversationStore(db)
            await store.ensure_session(external_session_id)
            history = await store.load_history(external_session_id)

            async def run_agent():
                return await run_stateless_agent(
                    settings=settings,
                    user_message=message,
                    history=history,
                    tools=tools,
                )

            result = await async_retry(run_agent, label="agent")

            tool_name = result.get("tool_name")
            tool_payload = result.get("tool_payload")
            reply = result["reply"]

            try:
                await store.append_exchange(
                    external_session_id,
                    message,
                    reply,
                    client_message_id=client_message_id,
                    tool_name=tool_name,
                    tool_payload=tool_payload,
                )
            except DuplicateClientMessageId:
                prior = await store.get_assistant_reply_for_client_message(
                    external_session_id, client_message_id or ""
                )
                if prior:
                    reply, tool_name, tool_payload = prior[0], prior[1], prior[2]
                else:
                    logger.error(
                        "duplicate client_message_id but no prior row session=%s",
                        external_session_id,
                    )
                    raise

            body: dict[str, Any] = {
                "session_id": external_session_id,
                "reply": reply,
                "tool_name": tool_name,
                "tool_payload": tool_payload,
            }

            if idempotency_key:
                await store_idempotent_response(
                    db,
                    settings,
                    idempotency_key=idempotency_key,
                    external_session_id=external_session_id,
                    fingerprint=fingerprint,
                    response_body=body,
                )

            await db.commit()
            return body
    except SessionLockNotAcquired:
        raise

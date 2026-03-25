from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import MessageModel, SessionModel
from app.memory.protocol import ChatMessage, ConversationStore

logger = logging.getLogger(__name__)


class PostgresConversationStore(ConversationStore):
    def __init__(self, db: AsyncSession):
        self._db = db

    async def ensure_session(self, external_session_id: str) -> str:
        stmt = select(SessionModel).where(SessionModel.external_session_id == external_session_id)
        row = (await self._db.execute(stmt)).scalar_one_or_none()
        if row:
            row.updated_at = datetime.now(timezone.utc)
            return str(row.id)
        now = datetime.now(timezone.utc)
        s = SessionModel(external_session_id=external_session_id, created_at=now, updated_at=now)
        self._db.add(s)
        await self._db.flush()
        return str(s.id)

    async def load_history(self, external_session_id: str) -> list[ChatMessage]:
        stmt = (
            select(MessageModel)
            .join(SessionModel)
            .where(SessionModel.external_session_id == external_session_id)
            .order_by(MessageModel.created_at.asc())
        )
        rows = (await self._db.execute(stmt)).scalars().all()
        out: list[ChatMessage] = []
        for m in rows:
            out.append(
                ChatMessage(
                    role=m.role,
                    content=m.content,
                    tool_name=m.tool_name,
                    tool_payload=m.tool_payload,
                )
            )
        return out

    async def append_exchange(
        self,
        external_session_id: str,
        user_content: str,
        assistant_content: str,
        *,
        client_message_id: str | None,
        tool_name: str | None = None,
        tool_payload: dict | None = None,
    ) -> None:
        stmt = select(SessionModel).where(SessionModel.external_session_id == external_session_id)
        session = (await self._db.execute(stmt)).scalar_one()
        now = datetime.now(timezone.utc)

        user_msg = MessageModel(
            session_id=session.id,
            role="user",
            content=user_content,
            client_message_id=client_message_id,
            created_at=now,
        )
        self._db.add(user_msg)

        asst_msg = MessageModel(
            session_id=session.id,
            role="assistant",
            content=assistant_content,
            tool_name=tool_name,
            tool_payload=tool_payload,
            created_at=now,
        )
        self._db.add(asst_msg)
        session.updated_at = now

        try:
            async with self._db.begin_nested():
                await self._db.flush()
        except IntegrityError as e:
            logger.info(
                "duplicate client_message_id for session=%s: %s",
                external_session_id,
                client_message_id,
            )
            raise DuplicateClientMessageId(client_message_id) from e

    async def get_assistant_reply_for_client_message(
        self, external_session_id: str, client_message_id: str
    ) -> tuple[str, str | None, dict | None] | None:
        """Return (assistant_content, tool_name, tool_payload) if this client_message_id was stored."""
        q = (
            select(MessageModel, SessionModel)
            .join(SessionModel)
            .where(
                SessionModel.external_session_id == external_session_id,
                MessageModel.client_message_id == client_message_id,
                MessageModel.role == "user",
            )
            .limit(1)
        )
        row = (await self._db.execute(q)).first()
        if not row:
            return None
        user_msg = row[0]
        q2 = (
            select(MessageModel)
            .where(
                MessageModel.session_id == user_msg.session_id,
                MessageModel.role == "assistant",
                MessageModel.created_at >= user_msg.created_at,
            )
            .order_by(MessageModel.created_at.asc())
            .limit(1)
        )
        asst = (await self._db.execute(q2)).scalar_one_or_none()
        if not asst:
            return None
        return (asst.content, asst.tool_name, asst.tool_payload)


class DuplicateClientMessageId(Exception):
    def __init__(self, client_message_id: str | None):
        super().__init__("duplicate client_message_id")
        self.client_message_id = client_message_id

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str
    tool_name: str | None = None
    tool_payload: dict | None = None


class ConversationStore(Protocol):
    async def ensure_session(self, external_session_id: str) -> str: ...

    async def load_history(self, external_session_id: str) -> list[ChatMessage]: ...

    async def append_exchange(
        self,
        external_session_id: str,
        user_content: str,
        assistant_content: str,
        *,
        client_message_id: str | None,
        tool_name: str | None = None,
        tool_payload: dict | None = None,
    ) -> None: ...


class SessionLock(Protocol):
    async def __aenter__(self) -> None: ...

    async def __aexit__(self, exc_type, exc, tb) -> None: ...

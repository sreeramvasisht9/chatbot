from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=256)
    message: str = Field(..., min_length=1, max_length=8000)
    client_message_id: Optional[str] = Field(
        default=None,
        max_length=256,
        description="Optional id for deduplicating the same user message within a session.",
    )


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_name: Optional[str] = None
    tool_payload: Optional[Dict[str, Any]] = None

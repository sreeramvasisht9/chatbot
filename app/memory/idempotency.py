from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import IdempotencyRecordModel


def fingerprint_request(session_id: str, message: str, client_message_id: str | None) -> str:
    raw = json.dumps(
        {"session_id": session_id, "message": message, "client_message_id": client_message_id},
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def hash_idempotency_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


async def get_cached_response(
    db: AsyncSession,
    _settings: Settings,
    *,
    idempotency_key: str | None,
    external_session_id: str,
    fingerprint: str,
) -> dict | None:
    if not idempotency_key:
        return None
    key_hash = hash_idempotency_key(idempotency_key)
    now = datetime.now(timezone.utc)
    stmt = (
        select(IdempotencyRecordModel)
        .where(
            IdempotencyRecordModel.key_hash == key_hash,
            IdempotencyRecordModel.session_external_id == external_session_id,
            IdempotencyRecordModel.expires_at > now,
        )
        .limit(1)
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        return None
    if row.request_fingerprint != fingerprint:
        return {"__conflict__": True}
    return row.response_body


async def store_idempotent_response(
    db: AsyncSession,
    settings: Settings,
    *,
    idempotency_key: str,
    external_session_id: str,
    fingerprint: str,
    response_body: dict,
) -> None:
    key_hash = hash_idempotency_key(idempotency_key)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=settings.idempotency_ttl_seconds)
    rec = IdempotencyRecordModel(
        key_hash=key_hash,
        session_external_id=external_session_id,
        request_fingerprint=fingerprint,
        response_body=response_body,
        created_at=now,
        expires_at=expires,
    )
    try:
        async with db.begin_nested():
            db.add(rec)
            await db.flush()
    except IntegrityError:
        pass


async def prune_expired_idempotency(db: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    await db.execute(delete(IdempotencyRecordModel).where(IdempotencyRecordModel.expires_at <= now))

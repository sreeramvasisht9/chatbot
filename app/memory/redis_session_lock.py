from __future__ import annotations

import asyncio
import logging
import uuid

import redis.asyncio as redis

from app.config import Settings

logger = logging.getLogger(__name__)


class RedisSessionLock:
    """Distributed lock per external session id using Redis SET NX EX."""

    def __init__(self, settings: Settings, external_session_id: str):
        self._settings = settings
        self._external_session_id = external_session_id
        self._token = str(uuid.uuid4())
        self._client: redis.Redis | None = None
        self._key = f"chat:session_lock:{external_session_id}"

    async def _get_client(self) -> redis.Redis:
        if self._client is None:
            self._client = redis.from_url(
                self._settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
        return self._client

    async def __aenter__(self) -> None:
        client = await self._get_client()
        ttl = self._settings.session_lock_ttl_seconds
        ok = await client.set(self._key, self._token, nx=True, ex=ttl)
        if not ok:
            raise SessionLockNotAcquired(self._external_session_id)
        return None

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._client is None:
            return
        try:
            current = await self._client.get(self._key)
            if current == self._token:
                await self._client.delete(self._key)
        except Exception:
            logger.exception("redis lock release failed for session=%s", self._external_session_id)


class SessionLockNotAcquired(Exception):
    def __init__(self, session_id: str):
        super().__init__(f"Could not acquire lock for session {session_id}")
        self.session_id = session_id


class LocalAsyncSessionLock:
    """In-process lock keyed by session id. Safe only for single worker."""

    _locks: dict[str, asyncio.Lock] = {}
    _locks_guard = asyncio.Lock()

    def __init__(self, external_session_id: str):
        self._external_session_id = external_session_id
        self._held: asyncio.Lock | None = None

    async def __aenter__(self) -> None:
        async with LocalAsyncSessionLock._locks_guard:
            if self._external_session_id not in LocalAsyncSessionLock._locks:
                LocalAsyncSessionLock._locks[self._external_session_id] = asyncio.Lock()
            self._held = LocalAsyncSessionLock._locks[self._external_session_id]
        assert self._held is not None
        await self._held.acquire()
        return None

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._held:
            self._held.release()


def session_lock_factory(settings: Settings, external_session_id: str):
    if settings.redis_url:
        return RedisSessionLock(settings, external_session_id)
    return LocalAsyncSessionLock(external_session_id)

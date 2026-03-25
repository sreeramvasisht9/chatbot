from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def async_retry(
    op: Callable[[], Awaitable[T]],
    *,
    label: str,
) -> T:
    settings = get_settings()
    delay = settings.retry_base_delay_seconds
    last_exc: Exception | None = None
    for attempt in range(1, settings.max_retries + 1):
        try:
            return await op()
        except Exception as e:
            last_exc = e
            if attempt >= settings.max_retries:
                break
            jitter = random.uniform(0, delay * 0.25)
            logger.warning("%s attempt %s failed: %s — retrying", label, attempt, e)
            await asyncio.sleep(delay + jitter)
            delay *= 2
    assert last_exc is not None
    raise last_exc

"""In-process asyncio-based memory store implementation."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from ..logger import get_logger
from .base import ClaimResult, IStore, StoreEntry


log = get_logger(__name__)


class MemoryStore(IStore):
    def __init__(self, *, ttl_seconds: float) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be > 0")
        self._data: dict[str, StoreEntry] = {}
        self._ttl = float(ttl_seconds)

    async def get(self, key: str) -> Optional[StoreEntry]:
        entry = self._data.get(key)
        if entry is None:
            return None
        if entry.expires_at <= time.time():
            self._data.pop(key, None)
            return None
        return entry

    async def set_processing(
        self,
        key: str,
        *,
        body_hash: str,
        request_body: dict[str, Any],
        future: asyncio.Future,
    ) -> ClaimResult:
        existing = self._data.get(key)
        now = time.time()
        if existing is not None and existing.expires_at > now:
            return ClaimResult(created=False, entry=existing)

        entry = StoreEntry(
            status="processing",
            body_hash=body_hash,
            request_body=request_body,
            response=None,
            status_code=None,
            future=future,
            created_at=now,
            expires_at=now + self._ttl,
        )
        self._data[key] = entry
        return ClaimResult(created=True, entry=entry)

    async def complete(
        self,
        key: str,
        *,
        response: dict[str, Any],
        status_code: int,
    ) -> None:
        entry = self._data.get(key)
        if entry is None:
            return
        entry.status = "completed"
        entry.response = response
        entry.status_code = status_code
        entry.future = None

    async def fail(self, key: str) -> None:
        self._data.pop(key, None)

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def sweep_expired(self, now: Optional[float] = None) -> int:
        now = now if now is not None else time.time()
        to_drop = [k for k, v in self._data.items() if v.expires_at <= now]
        for k in to_drop:
            self._data.pop(k, None)
        if to_drop:
            log.debug("idempotency.sweep", extra={"removed": len(to_drop)})
        return len(to_drop)

    async def size(self) -> int:
        return len(self._data)

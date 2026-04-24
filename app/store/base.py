"""Abstract backend storage contract for idempotency state."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal, Optional
import asyncio
import time


Status = Literal["processing", "completed"]


@dataclass
class StoreEntry:
    """Single entry stored per Idempotency-Key."""

    status: Status
    body_hash: str
    request_body: dict[str, Any]
    response: Optional[dict[str, Any]] = None
    status_code: Optional[int] = None
    future: Optional[asyncio.Future] = None
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0


@dataclass
class ClaimResult:
    """Outcome of an attempt to reserve a key for a new request."""

    created: bool
    entry: StoreEntry


class IStore(ABC):
    """Abstract idempotency store."""

    @abstractmethod
    async def get(self, key: str) -> Optional[StoreEntry]:
        """Return the live entry for ``key``, or ``None`` if missing/expired."""

    @abstractmethod
    async def set_processing(
        self,
        key: str,
        *,
        body_hash: str,
        request_body: dict[str, Any],
        future: asyncio.Future,
    ) -> ClaimResult:
        """Atomically reserve ``key``."""

    @abstractmethod
    async def complete(
        self,
        key: str,
        *,
        response: dict[str, Any],
        status_code: int,
    ) -> None:
        """Transition the entry to ``completed`` and cache the response."""

    @abstractmethod
    async def fail(self, key: str) -> None:
        """Drop a failed entry so the caller can retry."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Hard-delete a key (admin/test tooling)."""

    @abstractmethod
    async def sweep_expired(self, now: Optional[float] = None) -> int:
        """Remove entries with ``expires_at <= now``. Returns count removed."""

    @abstractmethod
    async def size(self) -> int:
        """Number of entries currently tracked (diagnostics)."""

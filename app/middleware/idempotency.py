"""Pay-Once Protocol core idempotency middleware."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from ..hashing import hash_body
from ..logger import get_logger
from ..store.base import IStore, StoreEntry


log = get_logger(__name__)


HandlerFn = Callable[..., Awaitable[tuple[int, dict[str, Any]]]]


@dataclass(frozen=True)
class IdempotentResult:
    status_code: int
    body: dict[str, Any]
    cache_hit: bool


class IdempotencyConflict(HTTPException):
    """Raised when the same key arrives with a different body."""

    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            detail={
                "error": "idempotency_conflict",
                "message": "Idempotency key already used for a different request body",
            },
        )


async def run_idempotent(
    *,
    store: IStore,
    idempotency_key: str,
    request_id: str,
    request_body: dict[str, Any],
    handler: HandlerFn,
    handler_kwargs: Optional[dict[str, Any]] = None,
) -> IdempotentResult:
    """Enforce the Pay-Once Protocol and return the final result."""
    body_h = hash_body(request_body)

    existing = await store.get(idempotency_key)
    if existing is not None:
        return await _serve_existing(
            existing=existing,
            body_hash=body_h,
            request_id=request_id,
            key=idempotency_key,
        )

    loop = asyncio.get_running_loop()
    future: asyncio.Future[IdempotentResult] = loop.create_future()

    claim = await store.set_processing(
        idempotency_key,
        body_hash=body_h,
        request_body=request_body,
        future=future,
    )

    if not claim.created:
        log.debug(
            "idempotency.claim_race",
            extra={"requestId": request_id, "idempotencyKey": idempotency_key},
        )
        future.cancel()
        return await _serve_existing(
            existing=claim.entry,
            body_hash=body_h,
            request_id=request_id,
            key=idempotency_key,
        )

    log.info(
        "idempotency.claimed",
        extra={"requestId": request_id, "idempotencyKey": idempotency_key},
    )

    try:
        status_code, response_body = await handler(**(handler_kwargs or {}))
    except Exception as exc:
        await store.fail(idempotency_key)
        if not future.done():
            future.set_exception(exc)
        raise

    await store.complete(
        idempotency_key,
        response=response_body,
        status_code=status_code,
    )
    result = IdempotentResult(
        status_code=status_code,
        body=response_body,
        cache_hit=False,
    )
    if not future.done():
        future.set_result(result)
    return result


async def _serve_existing(
    *,
    existing: StoreEntry,
    body_hash: str,
    request_id: str,
    key: str,
) -> IdempotentResult:
    """Render a result for a key that already exists in the store."""
    if existing.body_hash != body_hash:
        log.warning(
            "idempotency.conflict",
            extra={"requestId": request_id, "idempotencyKey": key},
        )
        raise IdempotencyConflict()

    if existing.status == "processing" and existing.future is not None:
        log.info(
            "idempotency.await_inflight",
            extra={"requestId": request_id, "idempotencyKey": key},
        )
        original: IdempotentResult = await asyncio.shield(existing.future)
        return IdempotentResult(
            status_code=original.status_code,
            body=original.body,
            cache_hit=True,
        )

    log.info(
        "idempotency.cache_hit",
        extra={"requestId": request_id, "idempotencyKey": key},
    )
    assert existing.status_code is not None and existing.response is not None
    return IdempotentResult(
        status_code=existing.status_code,
        body=existing.response,
        cache_hit=True,
    )


def to_response(result: IdempotentResult) -> JSONResponse:
    headers = {}
    if result.cache_hit:
        headers["X-Cache-Hit"] = "true"
    return JSONResponse(
        status_code=result.status_code,
        content=result.body,
        headers=headers,
    )

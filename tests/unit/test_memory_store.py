"""Unit tests for MemoryStore."""

from __future__ import annotations

import asyncio

import pytest

from app.store.memory import MemoryStore


def _dummy_future() -> asyncio.Future:
    loop = asyncio.get_event_loop()
    return loop.create_future()


@pytest.mark.asyncio
async def test_set_processing_is_first_writer_wins():
    store = MemoryStore(ttl_seconds=10)
    first = await store.set_processing(
        "k", body_hash="h1", request_body={}, future=_dummy_future()
    )
    second = await store.set_processing(
        "k", body_hash="h2", request_body={}, future=_dummy_future()
    )
    assert first.created is True
    assert second.created is False
    assert second.entry.body_hash == "h1"


@pytest.mark.asyncio
async def test_get_returns_none_for_missing_keys():
    store = MemoryStore(ttl_seconds=10)
    assert await store.get("nope") is None


@pytest.mark.asyncio
async def test_complete_transitions_status_and_response():
    store = MemoryStore(ttl_seconds=10)
    await store.set_processing(
        "k", body_hash="h1", request_body={}, future=_dummy_future()
    )
    await store.complete("k", response={"ok": True}, status_code=200)
    entry = await store.get("k")
    assert entry is not None
    assert entry.status == "completed"
    assert entry.response == {"ok": True}
    assert entry.status_code == 200
    assert entry.future is None


@pytest.mark.asyncio
async def test_fail_removes_the_entry():
    store = MemoryStore(ttl_seconds=10)
    await store.set_processing(
        "k", body_hash="h1", request_body={}, future=_dummy_future()
    )
    await store.fail("k")
    assert await store.get("k") is None


@pytest.mark.asyncio
async def test_ttl_expiry_is_lazy_and_sweeper_works():
    store = MemoryStore(ttl_seconds=0.05)  # 50 ms
    await store.set_processing(
        "k", body_hash="h1", request_body={}, future=_dummy_future()
    )
    assert await store.size() == 1
    await asyncio.sleep(0.1)
    assert await store.get("k") is None  # lazy removal

    await store.set_processing(
        "k2", body_hash="h2", request_body={}, future=_dummy_future()
    )
    await asyncio.sleep(0.1)
    removed = await store.sweep_expired()
    assert removed >= 1
    assert await store.size() == 0


def test_constructor_rejects_non_positive_ttl():
    with pytest.raises(ValueError):
        MemoryStore(ttl_seconds=0)
    with pytest.raises(ValueError):
        MemoryStore(ttl_seconds=-1)

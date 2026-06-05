"""Per file_hash asyncio locks for concurrent ingest deduplication (IM04)."""

from __future__ import annotations

import asyncio

_locks: dict[str, asyncio.Lock] = {}
_guard = asyncio.Lock()


async def lock_for_file_hash(file_hash: str) -> asyncio.Lock:
    """Return a process-local lock for the given content hash."""
    async with _guard:
        lock = _locks.get(file_hash)
        if lock is None:
            lock = asyncio.Lock()
            _locks[file_hash] = lock
        return lock

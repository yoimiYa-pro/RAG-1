"""Thread-pool offload helpers for async orchestrators (IM01)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


async def run_sync(
    fn: Callable[..., T],
    /,
    *args: object,
    **kwargs: object,
) -> T:
    """Offload a blocking call to the default thread pool."""
    return await asyncio.to_thread(fn, *args, **kwargs)

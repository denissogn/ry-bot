"""Work that may finish later than the reply it was started for."""

import asyncio
import logging
from typing import Any, Coroutine, Optional, TypeVar

from bot.errors import ServiceError

log = logging.getLogger("ry.background")
T = TypeVar("T")


class Background:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[Any]] = set()

    def start(self, work: Coroutine[Any, Any, T]) -> "asyncio.Task[Optional[T]]":
        async def guarded() -> Optional[T]:
            try:
                return await work
            except ServiceError:
                return None  # already logged where it happened
            except Exception:
                log.exception("Background work failed")
                return None

        task = asyncio.create_task(guarded())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def within(self, seconds: float, work: Coroutine[Any, Any, T]) -> Optional[T]:
        """The result if it is ready in time, else None. Slow work carries on,
        so its result is saved and ready for the next command."""
        task = self.start(work)
        await asyncio.wait({task}, timeout=seconds)
        return task.result() if task.done() and not task.cancelled() else None

    async def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

"""Publish due work independently of foreground cognition."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

from jarvis.work_delivery import WorkDelivery

WORK_RESCAN_SECONDS = 60.0


class WorkWakeTimer:
    def __init__(
        self,
        *,
        work: WorkDelivery,
        on_event: Callable[[], None],
    ) -> None:
        self._work = work
        self._on_event = on_event
        self._changed = asyncio.Event()

    def notify_changed(self) -> None:
        self._changed.set()

    async def run(self) -> None:
        while True:
            self._changed.clear()
            delay = WORK_RESCAN_SECONDS
            next_due = await self._work.next_due_at(datetime.now(UTC))
            if next_due is not None:
                now = datetime.now(UTC)
                if next_due <= now:
                    if await self._work.publish_due(now) is not None:
                        self._on_event()
                    await asyncio.sleep(0)
                    continue
                delay = min(delay, (next_due - now).total_seconds())
            try:
                await asyncio.wait_for(self._changed.wait(), timeout=delay)
            except TimeoutError:
                pass

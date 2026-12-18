"""Fence Jarvis with a session lock on its dedicated PostgreSQL connection."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

DEPLOYMENT_LOCK_KEY = int.from_bytes(
    hashlib.sha256(b"jarvis-deployment-v1").digest()[:8],
    byteorder="big",
    signed=True,
)


class DeploymentAlreadyOwned(RuntimeError):
    """Another Jarvis process owns this deployment."""


class DeploymentOwnershipDefect(RuntimeError):
    """The database could not establish or release deployment ownership."""


class Database(Protocol):
    def begin(self) -> AbstractAsyncContextManager[AsyncConnection]: ...
    def connect(self) -> AbstractAsyncContextManager[AsyncConnection]: ...


async def lock_conversation(connection: AsyncConnection, conversation_id: str) -> None:
    await connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": "jarvis-native:" + conversation_id},
    )


def memory_is_admitted(connection: AsyncConnection) -> bool:
    """Stamp canonical publication eligibility from the serving connection."""
    return connection.info.get("jarvis_memory_admitted") is True


class OwnedDatabase:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection
        self._lock = asyncio.Lock()
        self._transaction_task: asyncio.Task[object] | None = None
        self._cancel_at_exit = False
        self.active = True

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[AsyncConnection]:
        async with self._lock:
            if (
                not self.active
                or self._connection.closed
                or self._connection.invalidated
            ):
                raise DeploymentOwnershipDefect(
                    "deployment owner connection is unusable"
                )
            self._transaction_task = asyncio.current_task()
            try:
                async with self._connection.begin():
                    yield self._connection
            except DBAPIError as exc:
                if exc.connection_invalidated:
                    self.active = False
                    raise DeploymentOwnershipDefect(
                        "deployment owner connection was lost"
                    ) from exc
                raise
            finally:
                self._transaction_task = None
                cancel, self._cancel_at_exit = self._cancel_at_exit, False
            if cancel:
                raise asyncio.CancelledError

    def connect(self) -> AbstractAsyncContextManager[AsyncConnection]:
        return self.begin()

    def cancel_between_transactions(self, *tasks: asyncio.Task[None]) -> None:
        """Stop each task at once or when its current lease transaction completes."""
        for task in tasks:
            if task is self._transaction_task:
                self._cancel_at_exit = True
            else:
                task.cancel()


@asynccontextmanager
async def deployment_ownership(
    engine: AsyncEngine, *, memory_admitted: bool = False
) -> AsyncIterator[OwnedDatabase]:
    async with engine.connect() as connection:
        connection.info["jarvis_memory_admitted"] = memory_admitted
        try:
            if not await connection.scalar(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": DEPLOYMENT_LOCK_KEY}
            ):
                raise DeploymentAlreadyOwned("another process owns this writer")
            await connection.commit()
        except BaseException as exc:
            # A session lock survives rollback if commit fails.
            await connection.invalidate()
            if isinstance(exc, DBAPIError):
                raise DeploymentOwnershipDefect(
                    "writer lock acquisition failed"
                ) from exc
            raise
        database = OwnedDatabase(connection)
        try:
            yield database
        finally:
            database.active = False
            if connection.closed or connection.invalidated:
                raise DeploymentOwnershipDefect("deployment owner connection was lost")
            try:
                if not await connection.scalar(
                    text("SELECT pg_advisory_unlock(:key)"),
                    {"key": DEPLOYMENT_LOCK_KEY},
                ):
                    raise DeploymentOwnershipDefect("writer lock was not held")
            except BaseException as exc:
                await connection.invalidate()
                if isinstance(exc, DBAPIError):
                    raise DeploymentOwnershipDefect(
                        "writer lock release failed"
                    ) from exc
                raise


__all__ = [
    "DEPLOYMENT_LOCK_KEY",
    "Database",
    "DeploymentAlreadyOwned",
    "DeploymentOwnershipDefect",
    "OwnedDatabase",
    "deployment_ownership",
]

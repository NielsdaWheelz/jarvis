"""Run the public archive and private embedding listeners under one writer lease."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import ssl
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from socket import (
    AF_INET,
    AF_INET6,
    AF_UNIX,
    IPPROTO_IPV6,
    IPV6_V6ONLY,
    SO_REUSEADDR,
    SOL_SOCKET,
    socket,
)

import httpx
import uvicorn
from pydantic import SecretStr
from sqlalchemy import text
from universal_memory import MemoryStore

from jarvis.db import APPLICATION_SCHEMA_REVISION, SERVICE_MEMORY_READS
from jarvis.embeddings import OpenAIEmbedder
from jarvis.memory_config import MemoryConfig
from jarvis.memory_http import create_memory_app, create_tailscale_app
from jarvis.memory_rpc import create_internal_app
from jarvis.memory_service import MemoryService
from jarvis.ownership import MEMORY_LOCK_KEY, deployment_ownership
from jarvis.settings import MemoryServerSettings
from jarvis.tool_results import memory_result_size, memory_view_size

_LOG = logging.getLogger(__name__)
PEM_RELOAD_SECONDS = 60
TAILSCALE_RETRY_SECONDS = 5


class _Server(uvicorn.Server):
    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield  # All listeners share the process shutdown signal.

    async def serve(self, sockets: list[socket] | None = None) -> None:
        try:
            await super().serve(sockets)
        except SystemExit as error:
            raise RuntimeError("memory endpoint could not start") from error


@contextmanager
def _private_listener(path: Path) -> Iterator[socket]:
    directory = path.parent.stat()
    if (
        not stat.S_ISDIR(directory.st_mode)
        or directory.st_uid != os.geteuid()
        or directory.st_mode & 0o027
    ):
        raise RuntimeError("memory socket requires a protected service-owned directory")
    # A killed predecessor may leave its socket behind. The memory key is held.
    if path.is_socket():
        path.unlink()
    with socket(AF_UNIX) as listener:
        listener.bind(str(path))
        if path.stat().st_gid != directory.st_gid:
            raise RuntimeError("memory socket must inherit the private client group")
        path.chmod(0o660)
        # The runtime directory is service-managed. Only unlink on acquisition:
        # a fenced predecessor exiting late must never unlink its successor.
        yield listener


def _load_pem(path: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_alpn_protocols(["http/1.1"])
    context.load_cert_chain(path)
    return context


async def _serve_tailscale(
    memory: MemoryService,
    settings: MemoryServerSettings,
    pem: Path,
    force_stop: asyncio.Event,
) -> None:
    current_ctx = _load_pem(pem)

    def select_certificate(
        ssl_obj: ssl.SSLObject | ssl.SSLSocket,
        _name: str | None,
        _context: ssl.SSLContext,
    ) -> None:
        # OpenSSL also calls this with name=None when the client omits SNI.
        ssl_obj.context = current_ctx

    listener_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    listener_ctx.set_alpn_protocols(["http/1.1"])
    listener_ctx.sni_callback = select_certificate
    with socket(AF_INET) as ipv4, socket(AF_INET6) as ipv6:
        ipv4.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        ipv6.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        ipv6.setsockopt(IPPROTO_IPV6, IPV6_V6ONLY, 1)
        ipv4.bind((settings.memory_tailscale_ipv4, settings.memory_tailscale_port))
        ipv6.bind((settings.memory_tailscale_ipv6, settings.memory_tailscale_port))
        server = _Server(
            uvicorn.Config(
                create_tailscale_app(memory, settings),
                proxy_headers=False,
                ssl_context_factory=lambda _config, _default: listener_ctx,
                lifespan="on",
                timeout_graceful_shutdown=5,
                access_log=False,
                log_level="warning",
            )
        )

        async def serve() -> None:
            sockets = [ipv4, ipv6]
            try:
                await server.serve(sockets)
            finally:
                # Uvicorn creates servers after lifespan startup, but only
                # calls shutdown itself once every socket has started.
                if not server.started and hasattr(server, "servers"):
                    await server.shutdown(sockets)

        serving = asyncio.create_task(serve())
        try:
            # The supervisor doubles as the reload timer. Leave uvicorn in
            # charge of draining its requests and closing the MCP lifespan.
            while True:
                done, _ = await asyncio.wait((serving,), timeout=PEM_RELOAD_SECONDS)
                if done:
                    return serving.result()
                try:
                    current_ctx = _load_pem(pem)
                except OSError:
                    _LOG.exception("could not reload tailscale certificate")
        except asyncio.CancelledError:
            if force_stop.is_set():
                server.config.timeout_graceful_shutdown = 0
            server.should_exit = True
            await asyncio.gather(serving, return_exceptions=True)
            raise


async def _supervise_tailscale(
    memory: MemoryService,
    settings: MemoryServerSettings,
    pem: Path,
    force_stop: asyncio.Event,
) -> None:
    while True:
        try:
            await _serve_tailscale(memory, settings, pem, force_stop)
        except (OSError, RuntimeError):
            _LOG.exception("tailscale memory listener unavailable")
        await asyncio.sleep(TAILSCALE_RETRY_SECONDS)


async def serve_memory(settings: MemoryServerSettings, key: SecretStr) -> None:
    config = MemoryConfig.load(settings.memory_config_path)
    async with (
        settings.open_engine() as engine,
        settings.open_engine(memory_reads=SERVICE_MEMORY_READS) as reads,
    ):
        async with (
            deployment_ownership(engine, lock_key=MEMORY_LOCK_KEY) as database,
            httpx.AsyncClient(trust_env=False, follow_redirects=False) as http,
        ):
            async with database.connect() as connection:
                revision, role = (
                    await connection.execute(
                        text("SELECT version_num, current_user FROM alembic_version")
                    )
                ).one()
                if role != "jarvis_memory":
                    raise RuntimeError(
                        "memory service requires the memory database role"
                    )
                if revision != APPLICATION_SCHEMA_REVISION:
                    raise RuntimeError("memory service requires the selected schema")
            memory = MemoryService(
                database=database,
                owner_available=database.check_available,
                library=MemoryStore(
                    reads, result_size=memory_result_size, view_size=memory_view_size
                ),
                embedder=OpenAIEmbedder(key, http_client=http),
                admitted_lanes=config.admitted_lanes,
                nexus_admitted_owner=config.nexus_admitted_owner,
            )
            public = _Server(
                uvicorn.Config(
                    create_memory_app(memory, config),
                    host="127.0.0.1",
                    port=settings.memory_http_port,
                    lifespan="on",
                    access_log=False,
                    log_level="warning",
                )
            )
            private = _Server(
                uvicorn.Config(
                    create_internal_app(memory),
                    lifespan="on",
                    access_log=False,
                    log_level="warning",
                )
            )
            with _private_listener(settings.memory_socket_path) as listener:
                shutdown = asyncio.Event()
                force_stop = asyncio.Event()
                loop = asyncio.get_running_loop()
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.add_signal_handler(sig, shutdown.set)
                loss = asyncio.create_task(database.wait_for_loss(shutdown))
                stopping = asyncio.create_task(shutdown.wait())
                tasks: list[asyncio.Task[object]] = [
                    asyncio.create_task(public.serve()),
                    asyncio.create_task(private.serve([listener])),
                    asyncio.create_task(memory.run_indexer(shutdown)),
                    loss,
                    stopping,
                ]
                tailscale = None
                if (pem := settings.memory_tailscale_pem_path) is not None:
                    tailscale = asyncio.create_task(
                        _supervise_tailscale(memory, settings, pem, force_stop)
                    )
                try:
                    done, _ = await asyncio.wait(
                        tasks, return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in done:
                        task.result()
                    if not shutdown.is_set():
                        raise RuntimeError("memory service task stopped unexpectedly")
                finally:
                    if not shutdown.is_set() or (
                        loss.done()
                        and not loss.cancelled()
                        and loss.exception() is not None
                    ):
                        # A dead owner cannot drain work. Cancel even stalled uploads.
                        force_stop.set()
                        public.config.timeout_graceful_shutdown = 0
                        private.config.timeout_graceful_shutdown = 0
                    public.should_exit = private.should_exit = True
                    shutdown.set()
                    stopping.cancel()
                    if tailscale is not None:
                        tailscale.cancel()
                        tasks.append(tailscale)
                    await asyncio.gather(*tasks, return_exceptions=True)
                    for sig in (signal.SIGTERM, signal.SIGINT):
                        loop.remove_signal_handler(sig)

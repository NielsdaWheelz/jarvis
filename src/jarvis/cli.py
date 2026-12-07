"""Minimal Jarvis service and operator entry points."""

from __future__ import annotations

import argparse
import asyncio
import grp
import json
import logging
import os
import socket
import ssl
import stat
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol, cast
from uuid import UUID

import httpx
import uvicorn
from llm_agent_kernel import CancellationToken, CodexProvider, ProviderConfiguration
from provider_runtime.agent_runtime import (
    AgentRuntime,
    AgentRuntimeDefect,
    AgentRuntimeError,
)
from pydantic import SecretStr
from sqlalchemy import RowMapping, text
from sqlalchemy.engine import make_url
from universal_memory import MemoryError, MemoryStore

from jarvis._atomic_json import read_private_json
from jarvis.actions import ActionStore
from jarvis.activation import (
    ActivationCheck,
    ActivationFinding,
    MaintenanceAuthority,
    action_activation_verdicts,
    activation_prerequisites,
    quiet_source_start,
)
from jarvis.admission import JarvisOwner
from jarvis.agent_control import AgentController
from jarvis.antigravity_personal import HostConfig, recover_interactive
from jarvis.codex_config import NEON_CONTROL_SOCKET, CodexHostConfig
from jarvis.commands import run
from jarvis.config import ConfigurationError, StartupDefect
from jarvis.connectors import GoogleTokenManager
from jarvis.db import (
    APPLICATION_SCHEMA_REVISION,
    ASSISTANT_MEMORY_READS,
    create_engine,
    normalize_database_url,
)
from jarvis.definitions import (
    RoleDefinitions,
    build_compactor,
    build_definitions,
    build_dreamer,
    session_policy_digest,
)
from jarvis.embeddings import OpenAIEmbedder
from jarvis.events import EventStore
from jarvis.fcm import FcmSender
from jarvis.gmail_cut import (
    CUT_RECEIPT,
    historical_mail,
    verified_cut_ids,
)
from jarvis.home_http import create_home_app
from jarvis.home_pages import DEFAULT_EXPORT, NOTES_ROOT
from jarvis.kernel import (
    RouteSelector,
    build_agent_runtime,
    build_kernel_runtime,
    main_provider_configuration,
    resolve_neon_provider,
    resolve_paid_provider,
    resolve_role_providers,
)
from jarvis.mail_editor import MailEditor
from jarvis.memory_config import MemoryConfig
from jarvis.memory_operator import memory_status as memory_status
from jarvis.memory_operator import retry_memory as retry_memory
from jarvis.memory_rpc import MemoryRPC
from jarvis.memory_service import MemoryService
from jarvis.memory_tools import compose_memory_catalog
from jarvis.memory_workers import DreamerRunCompleted, DreamerWorker, MemoryWorker
from jarvis.messages import MessageStore
from jarvis.native_cutover import (
    cutover_native,
    maintenance_work,
    require_native_data,
    require_native_files,
)
from jarvis.native_diagnostics import log_native_failure
from jarvis.native_runtime import (
    NativeRunner,
    neon_paid_ready,
    recover_native_products,
)
from jarvis.nexus_library import LibraryError
from jarvis.nexus_work import NexusWork
from jarvis.owner_gmail import OwnerGmail
from jarvis.owner_gmail_state import (
    enroll_editor_epoch,
    invalidate_editor_epoch,
    owner_drive_reader,
    owner_gmail_directory,
    owner_workspace_tokens,
    read_editor_stamp,
)
from jarvis.ownership import (
    Database,
    DeploymentAlreadyOwned,
    deployment_ownership,
    maintenance_ownership,
)
from jarvis.parked import list_parked
from jarvis.phone import PHONE_DIRECTORY, PhoneSlot
from jarvis.presence import Presence
from jarvis.proactivity import WorkWakeTimer
from jarvis.process_security import deny_same_identity_process_inspection
from jarvis.read_dispatch import ReadToolDispatcher
from jarvis.read_positions import PostgresReadRecorder
from jarvis.service import JarvisService
from jarvis.settings import (
    CutoverSettings,
    IsolatedRoleSettings,
    MemoryJobSettings,
    NativeStateSettings,
    PausedSettings,
    Settings,
    embedding_key_from_env,
)
from jarvis.state import PausedState
from jarvis.tool_composition import (
    ToolComposition,
    build_tool_composition,
    google_tokens,
)
from jarvis.tool_results import memory_result_size, memory_view_size
from jarvis.work import WorkStore
from jarvis.workspace_enrollment import enroll_workspace
from jarvis.workspace_grants import identify_workspace_grant, observe_workspace_grant
from jarvis.workspace_host import WorkspaceHost, current_workspace_read
from jarvis.workspace_mcp import WorkspaceError
from jarvis.workspace_write_models import DraftEditorStamp
from jarvis.write_dispatch import (
    ActionRecovery,
    WriteToolDispatcher,
)

LOGGER = logging.getLogger(__name__)
HOME_SOCKET_GROUP = "jarvis-home"


class _MemoryWriter(Database, Protocol):
    async def check_available(self) -> bool: ...


@asynccontextmanager
async def _memory_service(
    settings: Settings | MemoryJobSettings,
    config: MemoryConfig,
    database: _MemoryWriter,
    *,
    offline_key: SecretStr | None = None,
) -> AsyncIterator[MemoryService]:
    async with settings.open_engine(memory_reads=ASSISTANT_MEMORY_READS) as reads:
        transport = (
            httpx.AsyncHTTPTransport(uds=str(settings.memory_socket_path), retries=0)
            if offline_key is None
            else None
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://memory",
            trust_env=False,
            follow_redirects=False,
            # One provider embedding (45s) plus bounded read-pool work.
            timeout=60.0,
        ) as http:
            yield MemoryService(
                library=MemoryStore(
                    reads, result_size=memory_result_size, view_size=memory_view_size
                ),
                database=database,
                owner_available=database.check_available
                if offline_key is None
                else None,
                embedder=OpenAIEmbedder(offline_key, http_client=http)
                if offline_key is not None
                else None,
                remote=MemoryRPC(http) if offline_key is None else None,
                admitted_lanes=config.admitted_lanes,
                nexus_admitted_owner=config.nexus_admitted_owner,
                owner_scope=settings.owner_scope,
                owner_archive_key=settings.owner_archive_key,
            )


@asynccontextmanager
async def _isolated_provider(
    settings: MemoryJobSettings,
    host: CodexHostConfig,
    role: Literal["compactor", "dreamer"],
) -> AsyncIterator[tuple[ProviderConfiguration, CodexProvider, RouteSelector]]:
    runtime = build_agent_runtime(
        provider_state_root=settings.runtime_state_directory,
        codex_endpoints={"personal": host.personal.socket},
    )
    kernel = None
    try:
        providers = await resolve_role_providers(runtime, host.personal.key, role)
        kernel = build_kernel_runtime(
            runtime=runtime, shared_cwd_parent=Path(host.cognition_cwd_parent)
        )
        yield providers[role], kernel.provider, RouteSelector(runtime, host)
    finally:
        if kernel is None:
            await runtime.close()
        else:
            await kernel.close()


def _private_directory(path: Path, name: str) -> None:
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        raise StartupDefect(f"{name} is unavailable") from exc
    if not path.is_dir() or mode & 0o077:
        raise StartupDefect(f"{name} must be a private directory")


def _shared_cognition_directory(path: Path, group: str) -> None:
    try:
        metadata = path.stat()
        group_id = grp.getgrnam(group).gr_gid
    except (KeyError, OSError) as exc:
        raise StartupDefect("cognition cwd parent is unavailable") from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o2750
        or metadata.st_uid != os.geteuid()
        or metadata.st_gid != group_id
    ):
        raise StartupDefect(
            "cognition cwd parent must be owned by Jarvis and the configured group "
            "with mode 02750"
        )


def _file_scratch_layout(
    settings: IsolatedRoleSettings | CutoverSettings, host: CodexHostConfig
) -> None:
    path = settings.file_scratch_directory
    try:
        metadata = path.stat()
        group_id = grp.getgrnam(host.client_group).gr_gid
    except (KeyError, OSError) as exc:
        raise StartupDefect("native file scratch is unavailable") from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o750
        or metadata.st_uid != os.geteuid()
        or metadata.st_gid != group_id
        or path == Path("/")
        or path.is_relative_to(settings.runtime_state_directory)
        or settings.runtime_state_directory.is_relative_to(path)
        or path.is_relative_to(Path(host.notes_repository))
        or Path(host.notes_repository).is_relative_to(path)
    ):
        raise StartupDefect(
            "native file scratch must be app-owned mode 0750 in the client group, "
            "separate from private state and the notes checkout"
        )


def _validate_runtime_layout(
    settings: IsolatedRoleSettings | CutoverSettings, host: CodexHostConfig
) -> None:
    _private_directory(settings.runtime_state_directory, "runtime state directory")
    _shared_cognition_directory(Path(host.cognition_cwd_parent), host.client_group)
    _file_scratch_layout(settings, host)
    try:
        host.verify_notes_repository()
    except ValueError as exc:
        raise StartupDefect(str(exc)) from exc


async def initialize_state(
    settings: NativeStateSettings, host: CodexHostConfig
) -> None:
    """Record the initial pause once on a fresh database at the release schema."""

    _shared_cognition_directory(Path(host.cognition_cwd_parent), host.client_group)
    directory = settings.runtime_state_directory
    if directory.exists():
        _private_directory(directory, "runtime state directory")
    else:
        try:
            directory.mkdir(mode=0o700)
        except OSError as exc:
            raise StartupDefect("runtime state directory could not be created") from exc
    require_native_files(directory)
    async with settings.open_engine() as engine:
        async with deployment_ownership(engine) as database:
            async with database.connect() as connection:
                revision = await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
            if revision != APPLICATION_SCHEMA_REVISION:
                raise StartupDefect(
                    "initialize-state requires a fresh database at schema "
                    + APPLICATION_SCHEMA_REVISION
                )
            await MessageStore(database).initialize_paused(settings.owner_scope)


async def recover_startup_actions(
    *,
    action_recovery: ActionRecovery,
    paused: PausedState,
) -> int:
    inactive = await paused.is_paused()
    recovered = await action_recovery.recover(allow_queued_execution=not inactive)
    await action_recovery.recover_staged_files()
    return recovered


class _HomeListener(uvicorn.Server):
    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        # The application owns signals; uvicorn would capture and re-raise them.
        yield


def _bind_home_socket(path: Path, group: str) -> socket.socket:
    """Listen on a 0660 socket whose group comes from systemd's setgid directory."""
    try:
        directory = path.parent.stat()
        group_id = grp.getgrnam(group).gr_gid
    except (KeyError, OSError) as exc:
        raise StartupDefect("home socket directory is unavailable") from exc
    if (
        not stat.S_ISDIR(directory.st_mode)
        or not directory.st_mode & stat.S_ISGID
        or directory.st_mode & 0o007
        or directory.st_gid != group_id
    ):
        raise StartupDefect(
            f"home socket directory must be setgid group {group} without world access"
        )
    # Deployment ownership excludes a live peer; a socket left by a crash is stale.
    if path.is_socket():
        path.unlink()
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(path))
    except BaseException:
        listener.close()
        raise
    try:
        os.chmod(path, 0o660)
        if path.stat().st_gid != group_id:
            raise StartupDefect(f"home socket must inherit group {group}")
        listener.listen()
    except BaseException:
        listener.close()
        path.unlink(missing_ok=True)
        raise
    return listener


async def run_service(
    service: JarvisService,
    app: Callable[..., Awaitable[None]],
    socket_path: Path,
    shutdown: asyncio.Event,
    *,
    group: str = HOME_SOCKET_GROUP,
) -> None:
    """Serve the home after startup; stop ingress before draining the worker."""
    if shutdown.is_set():
        return
    listener_socket = _bind_home_socket(socket_path, group)
    server = _HomeListener(
        uvicorn.Config(
            app,
            lifespan="off",
            ws="none",
            log_config=None,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            timeout_graceful_shutdown=30,
        )
    )
    worker = asyncio.create_task(service.run_worker(), name="jarvis-worker")
    serving = asyncio.create_task(
        server.serve(sockets=[listener_socket]), name="jarvis-home"
    )
    stopping = asyncio.create_task(shutdown.wait(), name="jarvis-shutdown-request")
    try:
        done, _ = await asyncio.wait(
            {worker, serving, stopping}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in done:
            task.result()
        if not shutdown.is_set():
            raise RuntimeError("home listener or worker stopped before shutdown")
    finally:
        server.should_exit = True
        results = list(await asyncio.gather(serving, return_exceptions=True))
        service.request_shutdown()
        stopping.cancel()
        await asyncio.gather(stopping, return_exceptions=True)
        results.extend(await asyncio.gather(worker, return_exceptions=True))
        listener_socket.close()
        socket_path.unlink(missing_ok=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result


async def _compose_main(
    *,
    owner: JarvisOwner,
    settings: Settings,
    host: CodexHostConfig,
    agent_runtime: AgentRuntime,
    actions: ActionStore,
    work: WorkStore,
    events: EventStore,
    memory: MemoryService,
    tokens: GoogleTokenManager,
    google_api_http: httpx.AsyncClient,
    nexus_http: httpx.AsyncClient,
    maps_http: httpx.AsyncClient,
    brave_http: httpx.AsyncClient,
    qualify_neon: bool = False,
    editor_stamp: DraftEditorStamp | None = None,
) -> tuple[ToolComposition, RoleDefinitions, AgentController]:
    """Compose the release's tools and role plans from the live codex catalog."""

    providers = await resolve_role_providers(
        agent_runtime, host.personal.key, "main", "compactor", "dreamer"
    )
    if qualify_neon and host.google_neon.socket.is_socket():
        await resolve_neon_provider(agent_runtime)
    agents = AgentController(
        cli_path=settings.agent_cli_path,
        state_directory=settings.agent_state_directory,
        actions=actions,
        source_conversation_id=settings.owner_scope,
    )
    composition = build_tool_composition(
        owner=owner,
        settings=settings,
        tokens=tokens,
        workspace_access=current_workspace_read,
        google_api_http=google_api_http,
        nexus_http=nexus_http,
        maps_http=maps_http,
        brave_http=brave_http,
        memory=memory,
        actions=actions,
        agents=agents,
        work=work,
        events=events,
        editor_stamp=editor_stamp,
    )
    definitions = build_definitions(
        catalog=composition.catalog,
        main_provider=main_provider_configuration(
            providers["main"], notes_repository=host.notes_repository
        ),
        compactor_provider=providers["compactor"],
        dreamer_provider=providers["dreamer"],
        owner_timezone=settings.owner_timezone,
    )
    return composition, definitions, agents


async def serve(settings: Settings, host: CodexHostConfig) -> None:
    """Translate the Runner's first SIGINT into a cooperative stop request."""
    shutdown = asyncio.Event()
    running = asyncio.create_task(_serve(settings, host, shutdown), name="jarvis-owned")
    try:
        await asyncio.shield(running)
    except asyncio.CancelledError:
        shutdown.set()
        await running
        raise


async def _serve(
    settings: Settings, host: CodexHostConfig, shutdown: asyncio.Event
) -> None:
    """Own the deployment, recover, then serve the private home."""

    if Path(host.notes_repository) != NOTES_ROOT:
        raise StartupDefect(f"the web home requires the notes checkout at {NOTES_ROOT}")
    deny_same_identity_process_inspection()
    _validate_runtime_layout(settings, host)
    require_native_files(settings.runtime_state_directory)
    async with settings.open_engine() as engine:
        config = MemoryConfig.load(settings.memory_config_path)
        agent_runtime = None
        kernel_runtime = None
        async with deployment_ownership(
            engine, memory_admitted=config.jarvis_admitted
        ) as database:
            try:
                store = MessageStore(database)
                owner = JarvisOwner(
                    database,
                    settings.owner_scope,
                    nexus_account_id=str(settings.nexus_library_account_id),
                )
                await require_native_data(database, conversation_id=owner.scope_id)
                # A scope without canonical control would read as unpaused.
                if await store.current_control(owner.scope_id) is None:
                    raise StartupDefect("serve requires initialized canonical control")
                paused = PausedState(store, owner.scope_id)
                dispatch_lane = asyncio.Lock()
                async with AsyncExitStack() as clients:
                    google_oauth_http = await clients.enter_async_context(
                        httpx.AsyncClient(trust_env=False, follow_redirects=False)
                    )
                    google_api_http = await clients.enter_async_context(
                        httpx.AsyncClient(trust_env=False, follow_redirects=False)
                    )
                    maps_http = await clients.enter_async_context(
                        httpx.AsyncClient(trust_env=False, follow_redirects=False)
                    )
                    brave_http = await clients.enter_async_context(
                        httpx.AsyncClient(trust_env=False, follow_redirects=False)
                    )
                    fcm_http = await clients.enter_async_context(
                        httpx.AsyncClient(trust_env=False, follow_redirects=False)
                    )
                    memory = await clients.enter_async_context(
                        _memory_service(settings, config, database)
                    )
                    tokens = google_tokens(settings, google_oauth_http)
                    await observe_workspace_grant(database, tokens.enrollment())
                    editor_directory = owner_gmail_directory(
                        settings.owner_gmail_state_directory
                    )
                    editor_stamp = read_editor_stamp(editor_directory)
                    editor = MailEditor(
                        database,
                        OwnerGmail(
                            google_api_http,
                            owner_workspace_tokens(
                                settings,
                                editor_directory,
                                google_oauth_http,
                                product="gmail",
                            ),
                            tokens.enrollment,
                        ),
                        epoch=editor_stamp.epoch if editor_stamp else None,
                    )
                    await editor.startup()
                    clients.push_async_callback(editor.drain)
                    drive_reader = owner_drive_reader(
                        settings,
                        editor_directory,
                        tokens,
                        google_oauth_http,
                        google_api_http,
                    )
                    actions = ActionStore(database)
                    nexus_http = await clients.enter_async_context(
                        httpx.AsyncClient(
                            trust_env=False,
                            follow_redirects=False,
                            http2=True,
                            verify=ssl.create_default_context(),
                        )
                    )
                    work = WorkStore(
                        database,
                        settings.owner_scope,
                        NexusWork(
                            nexus_http,
                            settings.nexus_origin,
                            settings.nexus_work_token.get_secret_value(),
                        ),
                    )
                    events = EventStore(
                        database,
                        settings.owner_scope,
                    )

                    agent_runtime = build_agent_runtime(
                        provider_state_root=settings.runtime_state_directory,
                        codex_endpoints=host.endpoints,
                        neon_origin=host.google_neon.adapter_origin,
                        antigravity_endpoint=host.agy_neon.socket,
                    )
                    composition, definitions, agents = await _compose_main(
                        owner=owner,
                        settings=settings,
                        host=host,
                        agent_runtime=agent_runtime,
                        actions=actions,
                        work=work,
                        events=events,
                        memory=memory,
                        tokens=tokens,
                        google_api_http=google_api_http,
                        nexus_http=nexus_http,
                        maps_http=maps_http,
                        brave_http=brave_http,
                        editor_stamp=editor_stamp,
                    )
                    workspace = WorkspaceHost(
                        owner,
                        enrollment=tokens.enrollment,
                        foreground_endpoint=composition.google_read.client.foreground_endpoint,
                    )
                    await recover_native_products(
                        owner, workspace=workspace, settle_losses=False
                    )
                    await work.delivery.recompute_calendar_wakes()
                    _require_mail_cut(
                        await historical_mail(actions),
                        settings.runtime_state_directory / CUT_RECEIPT,
                    )
                    await composition.attachments.reset_scratch()
                    await composition.mail_files.sweep(
                        await actions.active_mail_stages()
                    )
                    kernel_runtime = build_kernel_runtime(
                        runtime=agent_runtime,
                        shared_cwd_parent=Path(host.cognition_cwd_parent),
                    )
                    from provider_runtime.agent_runtime.neon_control import NeonControl

                    neon_control = NeonControl(NEON_CONTROL_SOCKET)

                    routes = RouteSelector(
                        agent_runtime,
                        host,
                        paid_ready=lambda: neon_paid_ready(owner, neon_control),
                        paid_provider=lambda route: resolve_paid_provider(
                            agent_runtime, route
                        ),
                    )

                    compactor = MemoryWorker(
                        definition=definitions.compactor,
                        plan=definitions.plans["compactor"],
                        owner=owner,
                        provider=kernel_runtime.provider,
                        memory=memory,
                        routes=routes,
                        owner_timezone=settings.owner_timezone,
                    )
                    dreamer = DreamerWorker(
                        definition=definitions.dreamer,
                        plan=definitions.plans["dreamer"],
                        owner=owner,
                        provider=kernel_runtime.provider,
                        memory=memory,
                        routes=routes,
                        owner_timezone=settings.owner_timezone,
                        nightly_time=settings.memory_nightly_time,
                    )
                    delivery = FcmSender(fcm_http, settings.fcm_project)
                    phone = PhoneSlot(
                        PHONE_DIRECTORY / "slot.json",
                        lambda: service.request_delivery(),
                    )
                    presence = Presence(database, settings.owner_scope)
                    action_recovery = ActionRecovery(
                        actions=actions,
                        work=work,
                        library=composition.library,
                        attachments=composition.attachments,
                        mail_files=composition.mail_files,
                        plan=definitions.plans["main"],
                        source_conversation_id=settings.owner_scope,
                        delegation_changed=agents.delegations.notify_changed,
                        presence=presence,
                    )

                    async def recover_original(
                        action_id: UUID, *, allow_queued_execution: bool
                    ) -> None:
                        async with dispatch_lane:
                            await action_recovery.recover_action(
                                action_id,
                                allow_queued_execution=allow_queued_execution,
                            )

                    runner = NativeRunner(
                        store=store,
                        opening_reads=engine,
                        owner=owner,
                        kernel_runtime=kernel_runtime,
                        route_selector=routes,
                        recover_action=recover_original,
                        neon_control=neon_control,
                        definitions=definitions,
                        actions=actions,
                        presence=presence,
                        dispatcher_factory=lambda checkpoint, _journal: (
                            WriteToolDispatcher(
                                checkpoint=checkpoint,
                                owner_token=owner.token,
                                dispatch_lane=dispatch_lane,
                                actions=actions,
                                workspace_writes=composition.workspace_writes,
                                workspace_grant=tokens.enrollment,
                                attachments=composition.attachments,
                                mail_files=composition.mail_files,
                                agents=agents,
                                presence=presence,
                                read=ReadToolDispatcher(
                                    host_secrets=settings.host_secrets,
                                    recorder=PostgresReadRecorder(
                                        database,
                                        web_source_operation=(
                                            composition.web_source_operation
                                        ),
                                    ),
                                    memory=memory,
                                    cutoff=checkpoint.memory_cutoff,
                                    workspace=workspace,
                                ),
                                source_conversation_id=settings.owner_scope,
                                host_secrets=settings.host_secrets,
                            )
                        ),
                        memory=memory,
                        workspace=workspace,
                    )
                    work_timer = WorkWakeTimer(
                        work=work.delivery, on_event=lambda: runner.notify_work()
                    )
                    work.notify_changed = work_timer.notify_changed
                    service = JarvisService(
                        settings=settings,
                        database=database,
                        workspace=workspace,
                        workspace_approvals=composition.workspace_approvals,
                        dispatch_workspace_approval=composition.dispatch_workspace_approval,
                        paused=paused,
                        delivery=delivery,
                        phone=phone,
                        runner=runner,
                        background=compactor.run_one,
                        memory_due=compactor.next_due_at,
                        memory=memory,
                        dreamer=dreamer.run_one,
                        action_plan=definitions.plans["main"],
                        action_recovery=action_recovery,
                        delegations=agents.delegations,
                        dispatch_lane=dispatch_lane,
                        work_timer=work_timer,
                        event_poller=composition.event_poller,
                        attachments=composition.attachments,
                        presence=presence,
                    )
                    events.publication_allowed = service.events_publication_allowed
                    events.notify_input = service.request_work
                    composition.library.notify_home_work = service.request_work
                    if shutdown.is_set():
                        return
                    await actions.require_worker_cutover_drained()
                    await recover_interactive(runner)
                    recovered_actions = await recover_startup_actions(
                        action_recovery=action_recovery,
                        paused=paused,
                    )
                    if recovered_actions:
                        LOGGER.warning(
                            "Recovered interrupted actions: count=%d",
                            recovered_actions,
                        )

                    await service.startup()
                    if shutdown.is_set():
                        return
                    app = create_home_app(
                        database=database,
                        scope=settings.owner_scope,
                        owner_timezone=settings.owner_timezone,
                        work=work,
                        memory=memory.library,
                        attachments=composition.attachments,
                        submit=service.submit,
                        pages=DEFAULT_EXPORT,
                        phone=phone,
                        presence=service.presence,
                        source_enrollment=tokens.enrollment,
                        gmail_reads=composition.google_read,
                        mail_editor=editor,
                        drive_reader=drive_reader,
                        library=composition.library,
                        observe_chat=runner.observe_owner,
                        permissions=runner.permissions,
                        workspace_approvals=composition.workspace_approvals,
                    )
                    await run_service(service, app, settings.home_socket_path, shutdown)
            finally:
                if kernel_runtime is not None:
                    await kernel_runtime.close()
                elif agent_runtime is not None:
                    await agent_runtime.close()


async def workspace_operator(settings: Settings, arguments: argparse.Namespace) -> None:
    async with settings.open_engine() as engine:
        async with (
            deployment_ownership(engine) as database,
            httpx.AsyncClient(trust_env=False, follow_redirects=False) as http,
        ):
            if arguments.command.startswith(("owner-gmail-", "owner-drive-")):
                product: Literal["gmail", "drive"] = (
                    "drive" if arguments.command.startswith("owner-drive-") else "gmail"
                )
                directory = owner_gmail_directory(settings.owner_gmail_state_directory)
                restore = arguments.command == "owner-gmail-invalidate-restore"
                if restore:
                    invalidate_editor_epoch(directory)
                human = owner_workspace_tokens(
                    settings, directory, http, product=product
                )
                if arguments.command.endswith("-enroll"):
                    await require_native_data(
                        database, conversation_id=settings.owner_scope
                    )
                    workspace = google_tokens(settings, http).enrollment()
                    if workspace is None:
                        raise WorkspaceError("grant_unavailable")
                    enrollment = await enroll_workspace(
                        human,
                        directory / "client.json",
                        expected_email=workspace.account,
                        expected_subject=workspace.subject,
                        pending_label_id=None,
                        confirm=lambda text: input(f"{text}\ntype yes: ") == "yes",
                        show_url=print,
                    )
                    if product == "gmail":
                        enroll_editor_epoch(directory, enrollment.subject)
                    print(f"connected the owner {product} client.")
                else:
                    if (current := human.enrollment()) is not None:
                        await human.disconnect(current.grant_id)
                    print(
                        "invalidated the editor epoch for restore."
                        if restore
                        else f"disconnected the owner {product} client."
                    )
                return
            await require_native_data(database, conversation_id=settings.owner_scope)
            if arguments.command == "workspace-confirm-removed":
                await EventStore(database, settings.owner_scope).confirm_removed_ack(
                    arguments.account,
                    grant_id=arguments.grant_id,
                    label_id=arguments.label_id,
                    message_id=arguments.message,
                )
                print("recorded the verified absence of the named pending label.")
                return
            tokens = google_tokens(settings, http)
            if arguments.command in {"workspace-enroll", "workspace-disconnect"}:
                await observe_workspace_grant(database, tokens.enrollment())
            if arguments.command == "workspace-identify-grant":
                result = await identify_workspace_grant(
                    database,
                    settings.owner_scope,
                    arguments.grant_id,
                    arguments.subject,
                    tokens.enrollment(),
                )
                print(json.dumps(result, sort_keys=True))
                return
            if arguments.command == "workspace-enroll":
                enrollment = await enroll_workspace(
                    tokens,
                    arguments.client,
                    expected_email=arguments.email,
                    pending_label_id=arguments.label,
                    drive=arguments.drive,
                    gmail_attachments=arguments.gmail_attachments,
                    confirm=lambda text: input(f"{text}\ntype yes: ") == "yes",
                    show_url=print,
                )
                await observe_workspace_grant(database, enrollment)
                print(f"enrolled {enrollment.account} in {enrollment.project_id}.")
                return
            enrollment = tokens.enrollment()
            if enrollment is None:
                raise WorkspaceError("grant_unavailable")
            if arguments.command == "workspace-disconnect":
                await tokens.disconnect(enrollment.grant_id)
                print("workspace access disabled. revoke this app in google too.")
                return
            if arguments.command == "workspace-restore-gap":
                recorded = await EventStore(
                    database, settings.owner_scope
                ).record_restored_interval(
                    enrollment.account,
                    cut_at=arguments.cut,
                    restored_at=arguments.restored,
                )
                print(
                    "arrival gap recorded."
                    if recorded
                    else "arrival gap already recorded."
                )
                return
            if arguments.command == "workspace-enroll-arrivals":
                receipt = read_private_json(arguments.handoff)
                if (
                    receipt is None
                    or receipt.get("account") != enrollment.account
                    or receipt.get("grant_id") != str(enrollment.grant_id)
                    or receipt.get("label_id") != enrollment.pending_label_id
                    or enrollment.pending_label_id is None
                    or receipt.get("verified_handoff") is not True
                    or "expected_progress" not in receipt
                ):
                    raise ValueError("the receipt does not match this enrollment")
                prior = receipt["expected_progress"]
                if prior is not None and not isinstance(prior, dict):
                    raise ValueError("the inventoried cursor is invalid")
                await EventStore(database, settings.owner_scope).enroll(
                    enrollment.account,
                    enrollment.grant_id,
                    enrollment.pending_label_id,
                    expected_progress=cast(dict[str, object] | None, prior),
                )
                print("the event cursor now names the verified pending label.")
                return
            raise ValueError("unknown workspace maintenance command")


def _require_mail_cut(history: Sequence[RowMapping], receipt: Path) -> frozenset[UUID]:
    cleared = verified_cut_ids(history, receipt)
    if cleared is None:
        raise StartupDefect(
            "historical Gmail sends require a complete stopped cut audit"
        )
    return cleared


async def release_parked(
    settings: PausedSettings, message_ids: tuple[UUID, ...]
) -> None:
    """Clear only the named parked markers while holding deployment ownership."""

    async with settings.open_engine() as engine:
        async with deployment_ownership(engine) as database:
            await MessageStore(database).clear_parked(
                source_conversation_id=settings.owner_scope, message_ids=message_ids
            )


async def stopped_native_cutover(
    settings: CutoverSettings, host: CodexHostConfig
) -> int:
    """Write the private stopped inventory without provider or connector work."""
    _validate_runtime_layout(settings, host)
    async with settings.open_engine() as engine:
        async with deployment_ownership(engine) as database:
            return await cutover_native(
                database,
                directory=settings.runtime_state_directory,
                conversation_id=settings.owner_scope,
            )


async def _require_paused(database: Database, settings: PausedSettings) -> None:
    require_native_files(settings.runtime_state_directory)
    scope = settings.owner_scope
    await require_native_data(database, conversation_id=scope)
    if not await MessageStore(database).paused(scope):
        raise StartupDefect("activation requires a canonical deployment pause")


async def check_paused(settings: PausedSettings) -> None:
    """Check stopped canonical pause without opening a provider or connector."""
    async with settings.open_engine() as engine:
        async with deployment_ownership(engine) as database:
            await _require_paused(database, settings)


async def check_activation(
    settings: Settings,
    host: CodexHostConfig | None = None,
    *,
    authority: MaintenanceAuthority | None = None,
) -> ActivationCheck:
    """Classify unfinished execution authority without admitting any work."""

    deny_same_identity_process_inspection()
    async with settings.open_engine() as engine:
        async with (
            deployment_ownership(engine) as database,
            httpx.AsyncClient(
                trust_env=False, follow_redirects=False, http2=True
            ) as http,
        ):
            scope = settings.owner_scope
            source_scope = (
                scope if authority is None else authority.source_scope or scope
            )
            work = await maintenance_work(database, scope=source_scope)
            findings = await activation_prerequisites(
                database, settings, work, authority
            )
            if findings:
                return ActivationCheck(work.control, findings)
            actions = ActionStore(database)
            try:
                cleared_old_mail = _require_mail_cut(
                    await historical_mail(actions),
                    settings.runtime_state_directory / CUT_RECEIPT,
                )
            except StartupDefect as error:
                return ActivationCheck(
                    work.control,
                    (
                        ActivationFinding(
                            None,
                            "historical",
                            "gmail.send_draft",
                            "mail_audit_required",
                            str(error),
                        ),
                    ),
                )
            async with AsyncExitStack() as resources:
                try:
                    selected_host = (
                        host if host is not None else settings.codex_host_config
                    )
                    if authority is not None:
                        _validate_runtime_layout(settings, selected_host)
                    config = MemoryConfig.load(settings.memory_config_path)
                    agent_runtime = build_agent_runtime(
                        provider_state_root=settings.runtime_state_directory,
                        codex_endpoints=selected_host.endpoints,
                        neon_origin=selected_host.google_neon.adapter_origin,
                        antigravity_endpoint=selected_host.agy_neon.socket,
                    )
                    resources.push_async_callback(agent_runtime.close)
                    memory = await resources.enter_async_context(
                        _memory_service(settings, config, database)
                    )

                    composition, definitions, _ = await _compose_main(
                        owner=JarvisOwner(
                            database,
                            scope,
                            nexus_account_id=str(settings.nexus_library_account_id),
                        ),
                        settings=settings,
                        host=selected_host,
                        agent_runtime=agent_runtime,
                        actions=actions,
                        work=WorkStore(
                            database,
                            scope,
                            NexusWork(
                                http,
                                settings.nexus_origin,
                                settings.nexus_work_token.get_secret_value(),
                            ),
                        ),
                        events=EventStore(database, scope),
                        memory=memory,
                        tokens=google_tokens(settings, http),
                        google_api_http=http,
                        nexus_http=http,
                        maps_http=http,
                        brave_http=http,
                        qualify_neon=True,
                    )
                    await composition.library.verify()
                except (
                    LibraryError,
                    AgentRuntimeError,
                    AgentRuntimeDefect,
                    ConfigurationError,
                    OSError,
                    RuntimeError,
                    ValueError,
                ) as error:
                    if authority is None:
                        raise
                    detail = (
                        str(error)
                        if isinstance(error, StartupDefect)
                        else f"target runtime check failed ({type(error).__name__})"
                    )
                    safe = await quiet_source_start(database, work, authority, scope)
                    return ActivationCheck(
                        work.control,
                        (
                            ActivationFinding(
                                None,
                                "target",
                                None,
                                "target_check",
                                detail,
                                safe,
                            ),
                        ),
                    )
                return ActivationCheck(
                    work.control,
                    await action_activation_verdicts(
                        actions,
                        definitions.plans["main"],
                        source_conversation_id=source_scope,
                        cleared_old_mail=cleared_old_mail,
                        authority=authority,
                        work=work,
                    ),
                )


async def dream_once(
    settings: MemoryJobSettings, host: CodexHostConfig
) -> DreamerRunCompleted | None:
    """One bounded stopped manual dream, without changing its nightly marker."""
    _validate_runtime_layout(settings, host)
    config = MemoryConfig.load(settings.memory_config_path)
    async with settings.open_engine() as engine:
        async with (
            deployment_ownership(
                engine, memory_admitted=config.jarvis_admitted
            ) as database,
            _memory_service(settings, config, database) as memory,
            _isolated_provider(settings, host, "dreamer") as (
                provider,
                kernel,
                routes,
            ),
        ):
            definition, plan = build_dreamer(
                catalog=compose_memory_catalog(memory),
                provider=provider,
                owner_timezone=settings.owner_timezone,
            )
            worker = DreamerWorker(
                definition=definition,
                plan=plan,
                owner=JarvisOwner(database, settings.owner_scope),
                provider=kernel,
                memory=memory,
                routes=routes,
                owner_timezone=settings.owner_timezone,
                nightly_time=settings.memory_nightly_time,
            )
            return await worker.run_at(
                as_of=datetime.now(UTC), cancellation=CancellationToken()
            )


async def rebuild_memory(
    settings: MemoryJobSettings,
    host: CodexHostConfig,
    cutoff: int | None = None,
    resume: bool = False,
) -> None:
    """Refold the frozen archive, or resume the same derived graph under maintenance."""
    _validate_runtime_layout(settings, host)
    config, declaration_digest = MemoryConfig.load_effective(
        settings.memory_config_path
    )
    policy_digest = session_policy_digest()
    migration_url = os.environ.get("JARVIS_MIGRATION_DATABASE_URL")
    if not migration_url:
        raise ConfigurationError("full rebuild requires the migration database role")
    runtime_database = make_url(
        normalize_database_url(settings.database_url.get_secret_value())
    )
    migration_database = make_url(normalize_database_url(migration_url))
    if (
        runtime_database.host,
        runtime_database.port,
        runtime_database.database,
    ) != (
        migration_database.host,
        migration_database.port,
        migration_database.database,
    ):
        raise ConfigurationError("maintenance must use the configured database")
    memory_settings = settings.model_copy(
        update={"database_url": SecretStr(migration_url)}
    )
    async with memory_settings.open_engine() as engine:
        async with (
            maintenance_ownership(
                engine, memory_admitted=config.jarvis_admitted
            ) as database,
            _memory_service(
                memory_settings,
                config,
                database,
                offline_key=embedding_key_from_env(),
            ) as memory,
            _isolated_provider(memory_settings, host, "compactor") as (
                provider,
                kernel,
                routes,
            ),
        ):
            definition, plan = build_compactor(
                catalog=compose_memory_catalog(memory),
                provider=provider,
                owner_timezone=settings.owner_timezone,
            )
            worker = MemoryWorker(
                definition=definition,
                plan=plan,
                owner=JarvisOwner(database, settings.owner_scope),
                provider=kernel,
                memory=memory,
                routes=routes,
                owner_timezone=settings.owner_timezone,
            )
            admitted = await memory.library.cutoff()
            if cutoff is None:
                cutoff = admitted
            if not 0 <= cutoff <= admitted:
                raise ValueError("cutoff must be within the admitted archive")
            async with database.begin() as connection:
                if not resume:
                    await memory.library.rebuild(connection)
                bound = await connection.scalar(
                    text("""
                    UPDATE memory_state SET rebuild_declaration_sha256=:declaration,
                        rebuild_policy_sha256=:policy
                    WHERE id=1 AND ((rebuild_declaration_sha256=:declaration
                        AND rebuild_policy_sha256=:policy) OR (
                        rebuild_declaration_sha256 IS NULL AND view_through=0
                        AND leaf_scheduled_through=0
                        AND NOT EXISTS (SELECT FROM memory_node)
                        AND NOT EXISTS (SELECT FROM memory_compaction_work)))
                    RETURNING rebuild_declaration_sha256
                    """),
                    {"declaration": declaration_digest, "policy": policy_digest},
                )
                if bound is None:
                    raise ConfigurationError(
                        "memory rebuild declaration or policy differs or is unrecorded"
                    )

            try:
                await worker.ensure_ready(cutoff, CancellationToken())
            except MemoryError as error:
                reason = {
                    "compaction_blocked": "incomplete compaction",
                    "compaction_parked": "parked leaf or pairing work",
                    "pairing_index_pending": "root index missing a scheduled retry",
                    "pairing_parked_embeddings": "parked root embeddings",
                    "compaction_wait_exhausted": "retry wait expired without progress",
                }.get(error.code)
                if reason is None:
                    raise
                raise RuntimeError(
                    f"memory rebuild at cutoff {cutoff}: {reason}"
                ) from None


async def owner_chat_operator(arguments: argparse.Namespace) -> None:
    from jarvis.antigravity_personal import resolve_unknown, retire_binding

    destination = os.environ.get("JARVIS_MIGRATION_DATABASE_URL")
    scope = os.environ.get("JARVIS_OWNER_SCOPE")
    if not destination or not scope:
        raise StartupDefect(
            "owner-chat-route requires the operator database and owner scope"
        )
    engine = create_engine(destination)
    try:
        if arguments.route_command == "fresh-session":
            await retire_binding(engine, scope)
        elif arguments.route_command == "resolve":
            await resolve_unknown(
                engine,
                scope,
                arguments.message_id,
                discard_queued=arguments.discard_queued,
            )
        else:
            selection = None
            if arguments.route == "antigravity_personal":
                if not arguments.model or not arguments.effort or arguments.emergency:
                    raise StartupDefect("select a qualified model and effort")
                selection = (arguments.model, arguments.effort)
                if selection not in HostConfig.load().qualified:
                    raise StartupDefect(
                        "the host has no qualification for this model and effort"
                    )
            elif arguments.model is not None or arguments.effort is not None:
                raise StartupDefect("main supplies its own model and effort")
            await MessageStore(engine).set_owner_chat_route(
                scope,
                selection,
                emergency=arguments.emergency,
            )
    finally:
        await engine.dispose()


def run_host_command(arguments: argparse.Namespace) -> int:
    try:
        if arguments.command == "owner-chat-route":
            asyncio.run(owner_chat_operator(arguments))
            return 0
        if arguments.command == "release-parked":
            message_ids = tuple(arguments.message_ids)
            if len(set(message_ids)) != len(message_ids):
                raise StartupDefect("release IDs must be unique")
            asyncio.run(release_parked(PausedSettings.from_env(), message_ids))
            print(f"Released {len(message_ids)} parked message(s).")
            return 0
        if arguments.command == "check-paused":
            asyncio.run(check_paused(PausedSettings.from_env()))
            print("canonical deployment pause confirmed")
            return 0
        if arguments.command == "initialize-state":
            initial = NativeStateSettings.from_env()
            asyncio.run(
                initialize_state(
                    initial, CodexHostConfig.load(initial.codex_host_config_path)
                )
            )
            return 0
        if arguments.command == "cutover-native":
            cutover = CutoverSettings.from_env()
            count = asyncio.run(
                stopped_native_cutover(
                    cutover, CodexHostConfig.load(cutover.codex_host_config_path)
                )
            )
            print(
                f"private cutover inventory retained: records={count}; "
                "activation unchanged"
            )
            return 0
        if arguments.command == "dream":
            job = MemoryJobSettings.from_env()
            result = asyncio.run(dream_once(job, job.codex_host_config))
            if result is None:
                print("dream did not complete; admitted progress is preserved")
            else:
                print(
                    "dream completed: "
                    f"notes={len(result.created_note_ids)} "
                    f"seed={result.seed_start}+{result.seed_end - result.seed_start}"
                )
            return 0
        if arguments.command == "rebuild-memory":
            job = MemoryJobSettings.from_env()
            asyncio.run(
                rebuild_memory(
                    job, job.codex_host_config, arguments.cutoff, arguments.resume
                )
            )
            print("memory rebuild completed")
            return 0
        settings = Settings.from_env()
        if arguments.command == "serve":
            asyncio.run(serve(settings, settings.codex_host_config))
        elif arguments.command in {
            "owner-gmail-enroll",
            "owner-gmail-disconnect",
            "owner-drive-enroll",
            "owner-drive-disconnect",
            "owner-gmail-invalidate-restore",
            "workspace-enroll",
            "workspace-disconnect",
            "workspace-restore-gap",
            "workspace-enroll-arrivals",
            "workspace-identify-grant",
            "workspace-confirm-removed",
        }:
            asyncio.run(workspace_operator(settings, arguments))
        elif arguments.command == "check-activation":
            authority = (
                MaintenanceAuthority.model_validate_json(sys.stdin.buffer.read(16_385))
                if arguments.maintenance
                else None
            )
            try:
                check = asyncio.run(check_activation(settings, authority=authority))
            except DeploymentAlreadyOwned:
                check = ActivationCheck(
                    None,
                    (
                        ActivationFinding(
                            None,
                            "deployment",
                            None,
                            "busy",
                            "another jarvis process owns the deployment",
                        ),
                    ),
                )
            if arguments.maintenance:
                print(json.dumps(check.as_json(), sort_keys=True, default=str))
            else:
                for item in check.findings:
                    print(
                        f"action {item.id} {item.status} {item.tool} "
                        f"{item.verdict}. {item.detail}"
                    )
                compatible = sum(
                    item.verdict == "compatible" for item in check.findings
                )
                in_flight = sum(item.verdict == "in_flight" for item in check.findings)
                incompatible = len(check.findings) - compatible - in_flight
                print(
                    f"activation check: compatible={compatible} "
                    f"incompatible={incompatible} in_flight={in_flight}"
                )
            return 0 if check.passed else 1
        else:  # pragma: no cover
            raise AssertionError("unknown command")
    except (AgentRuntimeError, AgentRuntimeDefect) as exc:
        log_native_failure(LOGGER, exc, attempt_id=None, boundary="command")
        return 1
    except WorkspaceError as exc:
        LOGGER.error("workspace command failed: %s", exc.kind)
        return 1
    return 0


__all__ = [
    "StartupDefect",
    "check_activation",
    "check_paused",
    "dream_once",
    "initialize_state",
    "list_parked",
    "rebuild_memory",
    "release_parked",
    "run",
    "serve",
    "stopped_native_cutover",
]

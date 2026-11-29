"""Temporary source qualification of the owner route through the home API."""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from llm_agent_kernel import CancellationToken
from llm_tools import PromptSections, RunLimits
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from jarvis.admission import JarvisOwner
from jarvis.antigravity_personal import HostConfig
from jarvis.home_http import HOME_ORIGIN, create_home_app
from jarvis.messages import MessageStore, append_waking_input
from jarvis.native_runtime import NativeRunner
from jarvis.presence import Presence


class OwnerRoute(unittest.IsolatedAsyncioTestCase):
    async def test_owner_replay_and_host_event_keep_their_original_routes(self):
        database = create_async_engine(os.environ["JARVIS_AGY_TEST_DSN"])
        self.addAsyncCleanup(database.dispose)
        store = MessageStore(database)
        scope = str(uuid4())
        with tempfile.TemporaryDirectory() as directory:
            pages = Path(directory)

            async def submit(submission_id, body, ref, uploads, *, control=None):
                result = await store.submit(
                    submission_id,
                    body,
                    ref,
                    uploads,
                    control=control,
                    scope=scope,
                    spool=pages,
                    pages=pages,
                )
                return result.message.id, result.inserted

            app = create_home_app(
                database=database,
                scope=scope,
                owner_timezone="UTC",
                work=None,
                attachments=AsyncMock(),
                submit=submit,
                pages=pages,
                phone=None,
                presence=None,
            )
            headers = {
                "origin": HOME_ORIGIN,
                "X-Jarvis-Viewer-Contract": "one-main-v2",
            }
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url=HOME_ORIGIN,
                headers=headers,
            ) as client:
                first_url = f"/api/messages/{uuid4()}"
                first = await client.put(first_url, json={"text": "first"})
                self.assertEqual(first.status_code, 201, first.text)
                async with database.connect() as connection:
                    self.assertEqual(
                        await connection.scalar(
                            text("SELECT route_owner FROM message WHERE id=:id"),
                            {"id": first.json()["id"]},
                        ),
                        "main",
                    )
                async with database.begin() as connection:
                    await connection.execute(
                        text(
                            "UPDATE message SET request_state='completed' WHERE id=:id"
                        ),
                        {"id": first.json()["id"]},
                    )
                    await connection.execute(
                        text(
                            "INSERT INTO owner_chat_route "
                            "(conversation_id, route, model, effort) "
                            "VALUES (:scope, 'antigravity_personal', 'carbon', 'high')"
                        ),
                        {"scope": scope},
                    )
                new_url = f"/api/messages/{uuid4()}"
                queued = await client.put(new_url, json={"text": "new"})
                self.assertEqual(queued.status_code, 201, queued.text)
                repeated = await client.put(new_url, json={"text": "new"})
                self.assertEqual(repeated.status_code, 200)
                self.assertEqual(queued.json()["id"], repeated.json()["id"])
                changed = await client.put(new_url, json={"text": "changed"})
                self.assertEqual(changed.status_code, 409)
                replay = await client.put(first_url, json={"text": "first"})
                self.assertEqual(replay.json()["id"], first.json()["id"])

                async with database.begin() as connection:
                    event = await append_waking_input(
                        connection,
                        role="host",
                        source="fixture",
                        text="host work",
                        source_conversation_id=scope,
                        source_message_id=str(uuid4()),
                        created_at=datetime.now(UTC),
                    )
                self.assertEqual(
                    (await store.next_pending_input(source_conversation_id=scope)).id,
                    event.message.id,
                )
                async with database.connect() as connection:
                    self.assertEqual(
                        await connection.scalar(
                            text("SELECT route_owner FROM message WHERE id=:id"),
                            {"id": queued.json()["id"]},
                        ),
                        "antigravity_personal",
                    )

    async def test_real_jarvis_wire_survives_resume_and_fences_uncertain_prompt(self):
        database = create_async_engine(os.environ["JARVIS_AGY_TEST_DSN"])
        self.addAsyncCleanup(database.dispose)
        scope = str(uuid4())
        store = MessageStore(database)
        owner = JarvisOwner(database, scope)
        memory = AsyncMock()
        memory.library.ready_view.return_value = SimpleNamespace(admitted_through=0)
        presence = Presence(database, scope)
        dispatcher = SimpleNamespace(check_effects=lambda: False)
        profile = SimpleNamespace(
            ordered_grants=(),
            run_limits=RunLimits(
                max_calls=16,
                max_input_bytes=48_000,
                max_output_bytes=48_000,
                max_external_attempts=0,
                max_in_flight=1,
                max_elapsed_seconds=None,
            ),
        )
        runner = NativeRunner(
            store=store,
            opening_reads=database,
            owner=owner,
            kernel_runtime=None,
            route_selector=None,
            definitions=SimpleNamespace(
                plans={"main": SimpleNamespace(profile=profile)},
                main=SimpleNamespace(
                    role=SimpleNamespace(instructions=PromptSections(()))
                ),
            ),
            memory=memory,
            dispatcher_factory=lambda *_: dispatcher,
            actions=None,
            presence=presence,
        )
        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            root = Path(directory)
            executable = root / "agy"
            executable.write_text(
                "#!"
                + sys.executable
                + "\n"
                + Path(__file__).with_name("antigravity_personal_double.py").read_text()
            )
            executable.chmod(0o700)
            executable.with_suffix(".path").write_text(os.environ["PYTHONPATH"])
            profile_path = root / "profile"
            settings = profile_path / ".gemini/antigravity-cli/settings.json"
            settings.parent.mkdir(parents=True)
            settings.write_text(
                json.dumps(
                    {
                        "useG1Credits": False,
                        "enableTerminalSandbox": True,
                        "toolPermission": "request-review",
                        "agentMode": "",
                    }
                )
            )
            host = HostConfig(
                binary=str(executable),
                sha256=sha256(executable.read_bytes()).hexdigest(),
                settings=str(settings),
                profile=str(profile_path),
                workspace=str(root),
                bridge_directory=str(root),
                bridge_gid=0,
                launcher=["/usr/bin/env"],
                enrollment=f"fixture-{scope}",
                tier="fixture",
                qualified=[("carbon", "high")],
            )

            async def submit(submission_id, body, ref, uploads, *, control=None):
                result = await store.submit(
                    submission_id,
                    body,
                    ref,
                    uploads,
                    control=control,
                    scope=scope,
                    spool=root,
                    pages=root,
                )
                return result.message.id, result.inserted

            app = create_home_app(
                database=database,
                scope=scope,
                owner_timezone="UTC",
                work=None,
                attachments=AsyncMock(),
                submit=submit,
                pages=root,
                phone=None,
                presence=presence,
                observe_chat=runner.observe_owner,
                permissions=runner.permissions,
            )
            headers = {"origin": HOME_ORIGIN, "X-Jarvis-Viewer-Contract": "one-main-v2"}
            with patch.object(HostConfig, "load", return_value=host):
                await store.set_owner_chat_route(scope, ("carbon", "high"))
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url=HOME_ORIGIN,
                    headers=headers,
                ) as client:
                    first_url = f"/api/messages/{uuid4()}"
                    (root / "hold-opening").touch()
                    self.assertEqual(
                        (
                            await client.put(first_url, json={"text": "start"})
                        ).status_code,
                        201,
                    )
                    await client.get("/api/messages")
                    stalled = asyncio.create_task(runner.run(CancellationToken()))
                    async with asyncio.timeout(4):
                        while not (root / "opening").exists():  # noqa: ASYNC110
                            await asyncio.sleep(0.02)
                    runner._owner_present_until = 0
                    (root / "release-opening").touch()
                    self.assertEqual((await stalled).status, "no_work")
                    (root / "hold-opening").unlink()
                    for body in (
                        "start",
                        "resume",
                        "ask first",
                        "lose the connection",
                        "wait",
                    ):
                        message_url = (
                            first_url if body == "start" else f"/api/messages/{uuid4()}"
                        )
                        reply = await client.put(message_url, json={"text": body})
                        self.assertEqual(
                            reply.status_code,
                            200 if body == "start" else 201,
                            reply.text,
                        )
                        self.assertEqual(
                            (await client.get("/api/messages")).status_code,
                            200,
                        )
                        turn = asyncio.create_task(runner.run(CancellationToken()))
                        if body == "ask first":
                            submission_url = message_url.replace(
                                "/messages/", "/submissions/"
                            )
                            async with asyncio.timeout(4):
                                while not (  # noqa: ASYNC110
                                    card := (await client.get(submission_url)).json()[
                                        "permission"
                                    ]
                                ):
                                    await asyncio.sleep(0.025)
                            # Poll the installed client surface.
                            path = f"{submission_url}/permissions/{card['id']}"
                            self.assertEqual(card["target"], "outline.md")
                            self.assertEqual(
                                [item["id"] for item in card["options"]], ["yes", "no"]
                            )
                            self.assertEqual(
                                (
                                    await client.post(
                                        path, json={"option_id": "always"}
                                    )
                                ).status_code,
                                409,
                            )
                            forged = path.replace(
                                submission_url, f"/api/submissions/{uuid4()}"
                            )
                            self.assertEqual(
                                (
                                    await client.post(forged, json={"option_id": "yes"})
                                ).status_code,
                                409,
                            )
                            self.assertEqual(
                                (
                                    await client.post(path, json={"option_id": "no"})
                                ).status_code,
                                200,
                            )
                            self.assertEqual(
                                (
                                    await client.post(path, json={"option_id": "no"})
                                ).status_code,
                                200,
                            )
                            self.assertEqual(
                                (
                                    await client.post(path, json={"option_id": "yes"})
                                ).status_code,
                                409,
                            )
                        outcome = await asyncio.wait_for(turn, 15)
                        self.assertEqual(
                            outcome.status,
                            "no_work" if body == "wait" else "progressed",
                        )
                    history = (await client.get("/api/messages")).text
                    self.assertIn("answer to start", history)
                    self.assertIn("answer to resume", history)
                    self.assertIn("answer to ask first", history)
                    self.assertIn("agy may have acted", history)
                    self.assertNotIn("must never show", history)
                    self.assertNotIn("answer to wait", history)

                async with database.connect() as connection:
                    claims = (
                        await connection.execute(
                            text(
                                "SELECT state, attempt_id FROM agy_chat_turn"
                                " WHERE conversation_id=:scope"
                            ),
                            {"scope": scope},
                        )
                    ).all()
                    self.assertEqual(
                        sorted(row.state for row in claims),
                        ["queued", "settled", "settled", "settled", "unknown"],
                    )
                    self.assertEqual(
                        sum(row.attempt_id is not None for row in claims), 4
                    )
                    self.assertEqual(
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM native_attempt"
                                " WHERE conversation_id=:scope"
                                " AND submission_evidence IS NOT NULL"
                            ),
                            {"scope": scope},
                        ),
                        0,
                    )


if __name__ == "__main__":
    unittest.main()

import json
import os
import subprocess
import sys
import unittest
from contextlib import nullcontext
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from llm_tools import ParsedJson, ToolCatalog, raw_input_digest
from sqlalchemy import create_engine

from jarvis.activation import (
    MaintenanceAuthority,
    action_activation_verdicts,
    quiet_source_start,
)
from jarvis.agent_tools import AGENT_DELEGATE_ID, agent_family
from jarvis.codex_config import CodexHostConfig
from jarvis.db import action, message
from jarvis.native_cutover import MaintenanceWork, OwnerControl

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
COMMIT = "a" * 40
CHANGE = str(UUID(int=1))
UNITS = ["jarvis.service", "jarvis-backup.service"]


def load_script(name):
    loader = SourceFileLoader(name.replace("-", "_"), str(DEPLOY / name))
    spec = spec_from_loader(loader.name, loader)
    assert spec is not None
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


with patch.object(sys, "path", [str(DEPLOY), *sys.path]):
    provision = load_script("provision-change")
    hold = load_script("cutover-hold")


class ContainedHostTests(unittest.TestCase):
    def test_personal_socket_tree_outlives_both_personal_units(self):
        host = load_script("codex-host")
        config = CodexHostConfig.model_validate(
            dict(
                schema_version=8,
                development_user="daemon",
                jarvis_user="jarvis",
                client_group="codex-clients",
                binary="/opt/codex",
                cognition_cwd_parent="/run/jarvis-codex-cognition",
                notes_repository="/var/lib/jarvis-notes",
                personal=dict(
                    key="personal",
                    host_user="daemon",
                    account_home="/home/personal",
                    endpoint="unix:///run/jarvis-contained/app-server.sock",
                    expected_user_id="user",
                    expected_account_id="account",
                    expected_plan_type="pro",
                ),
                google_neon=dict(
                    host_user="nobody",
                    host_home="/home/neon",
                    endpoint="unix:///run/jarvis-contained-neon/app-server.sock",
                    adapter_origin="http://127.0.0.1:8000",
                    credential_name="gemini-api-key",
                    project_id="project",
                ),
                agy_neon=dict(
                    host_user="jarvis-agy",
                    host_home="/run/jarvis-agy-host/home",
                    endpoint="unix:///run/jarvis-agy-host/control.sock",
                    binary="/opt/agy",
                ),
            )
        )
        config.require_deployment_layout()
        output = Path(self.enterContext(TemporaryDirectory()))
        host.render_units(config, output / "mapping", output)
        self.assertEqual(
            (output / "jarvis-contained.conf").read_text(),
            "d /run/jarvis-contained 0710 daemon codex-clients -\n"
            "d /run/jarvis-contained/exec 0700 daemon codex-clients -\n",
        )
        for name in (
            "jarvis-codex-contained.service",
            "jarvis-notes-bootstrap.service",
        ):
            unit = (output / name).read_text()
            self.assertNotIn("RuntimeDirectory", unit)
            self.assertIn(
                'ReadWritePaths=/run/jarvis-contained "/home/personal" '
                "/var/lib/jarvis-notes",
                unit.splitlines(),
            )
        neon = (output / "jarvis-codex-contained-neon.service").read_text()
        self.assertRegex(neon, r'(?m)^InaccessiblePaths=.*"-/run/jarvis-contained"')
        self.assertIn(
            "RuntimeDirectory=jarvis-contained-neon jarvis-contained-neon/exec\n"
            "RuntimeDirectoryMode=0710\nRuntimeDirectoryPreserve=restart\n",
            neon,
        )


class PrivateProvisioning(unittest.TestCase):
    def test_candidate_and_live_checks_bracket_publication_under_custody(self):
        for changed, blocked in ((True, False), (False, False), (True, True)):
            with self.subTest(changed=changed, blocked=blocked):
                self.provision(changed=changed, blocked=blocked)

    def provision(self, *, changed, blocked):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "custody"
            (state / "held").mkdir(parents=True)
            release = Path("/opt/jarvis/releases") / COMMIT
            live = root / "jarvis.env"
            original = b"JARVIS_OWNER_SCOPE=fixture\nJARVIS_OWNER_ARCHIVE_KEY=key\n"
            live.write_bytes(original)
            proposed = original + (
                b"JARVIS_CODEX_HOST_CONFIG_PATH=/host\n" if changed else b""
            )
            worker = root / "worker"
            worker.write_bytes(b"worker")
            worker.chmod(0o755)
            google = root / "google-oauth-state.json"
            google.write_bytes(b"{}")
            payload = {
                "jarvis.env": proposed.decode(),
                "agent": ["fixture", str(root), str(worker)],
            }
            steps = []
            stdin = SimpleNamespace(buffer=BytesIO(json.dumps(payload).encode()))

            def resolve(path, **_):
                return release if path == Path("/opt/jarvis/current") else path

            def custody(command, **_):
                _, step, _, *args = command
                steps.append(step)
                self.assertIn("private-state", hold.OPERATIONS)
                if step == "begin":
                    self.assertEqual(args[0], "private-state")
                    self.assertEqual(hold.unit_names(args[4]), UNITS)
                    self.assertIn("--idle-check", args)
                return {"status": "unknown", "begin": "held"}.get(step)

            def release_check(action, *args, **kwargs):
                if action == "check_maintenance":
                    _, source, report, *extra = args
                    self.assertEqual(
                        json.loads(source.read_bytes()),
                        {
                            "source_scope": "fixture",
                            "authority_changes": ["native"] if changed else [],
                        },
                    )
                    staged = kwargs["env"].get("MAINTENANCE_GOOGLE_STATE")
                    if staged is not None:
                        steps.append("candidate")
                        self.assertEqual(Path(staged).read_bytes(), google.read_bytes())
                        self.assertEqual(extra[0].read_bytes(), proposed)
                        self.assertEqual(live.read_bytes(), original)
                    else:
                        steps.append("published")
                        self.assertFalse(extra)
                        self.assertEqual(live.read_bytes(), proposed)
                    report.write_text(
                        json.dumps(
                            {
                                "outcome": "blocked" if blocked else "compatible",
                                "control": "pause",
                            }
                        )
                    )
                    return SimpleNamespace(returncode=int(blocked))
                if action == "safe_source_return":
                    return SimpleNamespace(returncode=1)
                self.assertIn(
                    action, {"check_release_schema", "require_no_cutover_hold"}
                )
                return SimpleNamespace(stdout=provision.APPLICATION_SCHEMA_REVISION)

            def publish_candidate(script, stage, *, source_env):
                steps.append("write")
                self.assertEqual(script, "memory_credentials.py")
                self.assertTrue(source_env)
                live.write_bytes((stage / "jarvis.env").read_bytes())

            with (
                patch.object(provision, "AGENT_STATE", root),
                patch.object(provision, "AGENT_CLI", worker),
                patch.object(provision, "GOOGLE", google),
                patch.object(provision, "ETC", root),
                patch.object(provision, "STATE", state),
                patch.object(provision, "RELEASE", release),
                patch.object(provision.os, "geteuid", return_value=0),
                patch.object(provision.os, "umask"),
                patch.object(provision.os, "fchown"),
                patch.object(provision.os, "chown"),
                patch.object(
                    provision.pwd,
                    "getpwnam",
                    return_value=SimpleNamespace(
                        pw_gid=os.getgid(), pw_uid=os.getuid()
                    ),
                ),
                patch.object(Path, "resolve", resolve),
                patch.object(sys, "stdin", stdin),
                patch.object(
                    sys, "argv", ["provision-change", "private-state", CHANGE, COMMIT]
                ),
                patch.object(provision, "release_check", side_effect=release_check),
                patch.object(provision, "root_command", side_effect=publish_candidate),
                patch.object(
                    provision,
                    "subprocess",
                    SimpleNamespace(
                        PIPE=subprocess.PIPE,
                        run=custody,
                        check_output=custody,
                    ),
                ),
            ):
                if blocked:
                    with self.assertRaisesRegex(RuntimeError, "change held"):
                        provision.main()
                    self.assertEqual(steps, ["status", "begin", "candidate"])
                    self.assertEqual(live.read_bytes(), original)
                else:
                    provision.main()
                    self.assertEqual(
                        steps,
                        [
                            "status",
                            "begin",
                            "candidate",
                            "applying",
                            "check",
                            "write",
                            "published",
                            "commit",
                            "start",
                        ],
                    )

    def test_private_worker_install_follows_changed_authority(self):
        for bootstrap, changes, options in (
            (False, [], ()),
            (False, ["worker"], ("--install-worker",)),
            (True, [], ("--bootstrap",)),
        ):
            with (
                self.subTest(bootstrap=bootstrap, changes=changes),
                TemporaryDirectory() as tmp,
                patch.object(provision, "root_command") as command,
                patch.object(provision.os, "fchown"),
            ):
                stage = Path(tmp)
                for name in ("jarvis.env", "google-oauth-state.json"):
                    (stage / name).write_bytes(b"fixture")
                with (
                    patch.object(provision, "ETC", stage),
                    patch.object(
                        provision, "GOOGLE", stage / "google-oauth-state.json"
                    ),
                ):
                    provision.apply_private(
                        stage,
                        ["fixture"],
                        b"fixture",
                        CHANGE,
                        bootstrap=bootstrap,
                        authority_changes=changes,
                    )
                command.assert_called_once_with(
                    "memory_credentials.py",
                    stage,
                    *options,
                    source_env=not bootstrap,
                )
                self.assertEqual((stage / "agent.json").exists(), bool(options))


class ActivationTests(unittest.IsolatedAsyncioTestCase):
    async def test_terminal_delegation_needs_current_plan_until_acknowledged(self):
        # Execute the real SQLAlchemy statements against just the referenced columns.
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        sql = self.enterContext(engine.begin())
        conn = Mock(
            execute=AsyncMock(wraps=sql.execute),
            scalar=AsyncMock(wraps=sql.scalar),
        )
        database = Mock()
        database.begin.return_value = database.connect.return_value = nullcontext(conn)
        for table in (message, action):
            sql.exec_driver_sql(
                f"create table {table.name} ({','.join(table.c.keys())})"
            )
        origin = uuid4()
        sql.execute(message.insert().values(id=origin, source_conversation_id="1"))
        sql.execute(
            action.insert().values(
                id=uuid4(),
                origin_message_id=origin,
                tool_name=AGENT_DELEGATE_ID,
                status="succeeded",
                result={"ack_pending": True},
            )
        )
        catalog = ToolCatalog.compose((agent_family(Mock()),))
        binding = catalog.binding(AGENT_DELEGATE_ID)
        args = {
            "request_ref": str(origin),
            "existing_action_ref": None,
            "arguments": {"brief": "test", "mode": "direct", "after": str(uuid4())},
        }
        contract = Mock(
            plan_revision="old",
            implementation_revision=binding.implementation_revision,
            tool_contract_revision=binding.spec.tool_contract_revision,
            policy_revision=binding.policy_revision,
            replay_policy=binding.replay_policy,
            input_digest=raw_input_digest(ParsedJson(args)),
        )
        stored = Mock(
            tool_name=AGENT_DELEGATE_ID,
            arguments=args,
            workspace_effect=None,
            execution_contract=contract,
            current_execution_contract=contract,
        )
        actions = Mock(
            engine=database,
            get=AsyncMock(return_value=stored),
            unreported_terminal=AsyncMock(return_value=[]),
        )

        work = MaintenanceWork(
            OwnerControl(uuid4(), "resume", 1, ()), (), False, (), ()
        )
        authority = MaintenanceAuthority(authority_changes=frozenset())

        async def findings(revision: str):
            return await action_activation_verdicts(
                actions,
                Mock(catalog_view=catalog, plan_revision=revision),
                source_conversation_id="1",
                cleared_old_mail=frozenset(),
                authority=authority,
                work=work,
            )

        (current,) = await findings("old")
        (changed,) = await findings("new")
        self.assertEqual(current.verdict, "compatible")
        self.assertEqual(changed.verdict, "binding")

        waiting = uuid4()
        sql.execute(
            message.insert().values(
                id=waiting,
                source_conversation_id="1",
                request_state="waiting",
                wait_reason="approval",
            )
        )
        sql.execute(
            action.insert().values(
                id=uuid4(),
                origin_message_id=waiting,
                tool_name=AGENT_DELEGATE_ID,
                status="awaiting_approval",
            )
        )
        self.assertFalse(await quiet_source_start(database, work, authority, "1"))
        self.assertEqual(
            {item.status: item.source_start_safe for item in await findings("new")},
            {"succeeded": False, "awaiting_approval": False},
        )
        sql.execute(
            action.update()
            .where(action.c.origin_message_id == origin)
            .values(result={"ack_pending": False})
        )
        self.assertTrue(await quiet_source_start(database, work, authority, "1"))
        (approval,) = await findings("new")
        self.assertEqual(approval.status, "awaiting_approval")
        self.assertTrue(approval.source_start_safe)

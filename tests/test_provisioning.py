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

from sqlalchemy import create_engine

from jarvis.activation import (
    MaintenanceAuthority,
    action_activation_verdicts,
    quiet_source_start,
)
from jarvis.agent_tools import AGENT_DELEGATE_ID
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
            google = root / "google-oauth-state.json"
            google.write_bytes(b"{}")
            payload = {
                "jarvis.env": proposed.decode(),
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

    def test_private_state_sender_and_receiver(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        installed = root / "installed"
        installed.mkdir()
        live = installed / "jarvis.env"
        google = installed / "google-oauth-state.json"
        source = root / "private.env"
        environment = "".join(
            f"JARVIS_{key}=fixture\n"
            for key in (
                "OWNER_SCOPE",
                "OWNER_ARCHIVE_KEY",
                "MAPS_API_KEY",
                "NEXUS_ORIGIN",
                "NEXUS_WORK_TOKEN",
                "NEXUS_LIBRARY_ACCOUNT_ID",
                "NEXUS_LIBRARY_TOKEN",
                "NEXUS_LIBRARY_TIER",
            )
        )
        ssh = root / "ssh"
        ssh.write_text(f"""#!/bin/bash
if [[ "$*" == *readlink* ]]; then
  echo /opt/jarvis/releases/{COMMIT}
else
  echo "$@" >&2
  cat
fi
""")
        ssh.chmod(0o755)

        def publish_candidate(script, stage, *options, source_env):
            self.assertEqual(script, "memory_credentials.py")
            self.assertEqual(options, ("--bootstrap",) if not source_env else ())
            for destination in (live, google):
                provision.publish(destination, (stage / destination.name).read_bytes())

        for flag, change, repair in (
            ("--bootstrap", COMMIT, []),
            ("--change", CHANGE, []),
            ("--change", str(UUID(int=2)), ["--repair-of", CHANGE]),
        ):
            bootstrap = flag == "--bootstrap"
            operation = "bootstrap" if bootstrap else "private-state"
            stage = root / change
            stage.mkdir()
            source.write_text(environment + f"JARVIS_BRAVE_API_KEY={change}\n")
            if not bootstrap:
                google.write_bytes(b'{"status":"connected"}')
            result = subprocess.run(
                [
                    "/bin/bash",
                    "-u",
                    DEPLOY / "install-private-state",
                    flag,
                    change,
                    *repair,
                ],
                capture_output=True,
                check=True,
                env={
                    "PATH": f"{root}:{os.environ['PATH']}",
                    "JARVIS_SOURCE_ENVIRONMENT": str(source),
                },
            )
            self.assertEqual(
                result.stderr.decode().split("/deploy/provision-change ")[1].split(),
                [operation, change, COMMIT, *repair],
            )
            payload = json.loads(result.stdout)
            self.assertEqual(set(payload), {"jarvis.env"})
            self.assertNotIn("JARVIS_AGENT_", payload["jarvis.env"])
            with (
                patch.object(provision, "ETC", installed),
                patch.object(provision, "GOOGLE", google),
                patch.object(provision.os, "chown"),
                patch.object(provision.os, "fchown"),
                patch.object(provision.pwd, "getpwnam", return_value=Mock()),
                patch.object(
                    provision, "root_command", side_effect=publish_candidate
                ) as command,
            ):
                previous = live.read_bytes() if not bootstrap else None
                if not bootstrap:
                    for key in ("JARVIS_OWNER_SCOPE", "JARVIS_OWNER_ARCHIVE_KEY"):
                        altered = payload["jarvis.env"].replace(
                            f"{key}=fixture", f"{key}=other"
                        )
                        with self.assertRaisesRegex(RuntimeError, "original owner"):
                            provision.materialize(stage, {"jarvis.env": altered}, False)
                        self.assertEqual(live.read_bytes(), previous)
                expected = provision.materialize(stage, payload, bootstrap)
                provision.preserve_local_workspace(stage, bootstrap=bootstrap)
                self.assertEqual(live.read_bytes() if live.exists() else None, previous)
                provision.apply_private(stage, expected, bootstrap=bootstrap)
                self.assertEqual(live.read_bytes(), payload["jarvis.env"].encode())
                self.assertEqual(
                    json.loads(google.read_bytes())["status"],
                    "disconnected" if bootstrap else "connected",
                )
                command.assert_called_once_with(
                    "memory_credentials.py",
                    stage,
                    *(["--bootstrap"] if bootstrap else []),
                    source_env=not bootstrap,
                )

    def test_first_release_switches_after_stopped_checks(self):
        script = (DEPLOY / "activate-release").read_text()
        authority = next(
            line
            for line in script.splitlines()
            if line.endswith('>"$scratch/authority.json"')
        )
        install = script[script.index("install_selection()") : script.index("pages=/")]
        with TemporaryDirectory() as tmp:
            current = Path(tmp) / "current"
            current.symlink_to("releases/old")
            subprocess.run(
                [
                    "/bin/bash",
                    "-euc",
                    """
systemctl() { return 0; }
sync() { return 0; }
install() { cp "$7" "$8"; }
mv() { command mv -f "$2" "$3"; }
"""
                    + install.replace("/opt/jarvis", "$scratch").replace(
                        "/etc/systemd/system", "$scratch"
                    )
                    + authority
                    + "\ninstall_selection",
                ],
                env={"scratch": tmp, "release": str(DEPLOY.parent), "commit": COMMIT},
                check=True,
            )
            self.assertEqual(str(current.readlink()), f"releases/{COMMIT}")
            self.assertEqual(
                (Path(tmp) / "jarvis.service").read_bytes(),
                (DEPLOY / "jarvis.service").read_bytes(),
            )
            self.assertEqual(
                json.loads((Path(tmp) / "authority.json").read_bytes()),
                {"authority_changes": []},
            )
        self.assertLess(script.index(authority), script.index("if ! check_maintenance"))
        self.assertIn('\ninstall_selection\n"$custody" commit', script)
        self.assertNotIn("install-private-state", script)

    def test_containment_probes_only_scoped_discovery(self):
        script = (DEPLOY / "verify-containment").read_text()
        checks = script[
            script.index('[[ " $(systemctl show -p SupplementaryGroups') : script.index(
                "sudo -n systemctl is-active --quiet jarvis.service"
            )
        ]
        probe = script[
            script.index("systemd-run --quiet --wait --pipe --collect --uid=jarvis") :
        ]
        probe = probe[: probe.index("\n\n")]
        for snapshot, groups, home, privileges, valid in (
            ("{}", "a skid-client b", "yes", "yes", True),
            ('{"hosts":[]}', "skid-client", "yes", "yes", True),
            ('{"sessions":[{}]}', "skid-client", "yes", "yes", False),
            ('{"quotas":[]}', "skid-client", "yes", "yes", False),
            ("{}", "a skid-client-old", "yes", "yes", False),
            ("{}", "skid-client", "no", "yes", False),
            ("{}", "skid-client", "yes", "no", False),
        ):
            completed = subprocess.run(
                [
                    "/bin/bash",
                    "-euc",
                    """set -o pipefail
systemctl() {
  [[ "$*" == "show -p $3 --value jarvis.service" ]] && echo "${!3}"
}
systemd-run() {
  [[ "$*" == *--uid=jarvis*--property=SupplementaryGroups=skid-client* ]] &&
  [[ "$*" == *--unix-socket*"/run/skid/jarvis/sock"* ]] &&
  [[ "$*" == */skid.v1.SkidService/GetSnapshot ]] &&
  echo "$snapshot"
}
"""
                    + checks
                    + probe,
                ],
                env={
                    "snapshot": snapshot,
                    "PATH": os.environ["PATH"],
                    "SupplementaryGroups": groups,
                    "ProtectHome": home,
                    "NoNewPrivileges": privileges,
                },
                capture_output=True,
            )
            self.assertEqual(completed.returncode == 0, valid, completed.stderr)


class ActivationTests(unittest.IsolatedAsyncioTestCase):
    async def test_unacknowledged_v18_delegation_blocks_activation(self):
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
        stored = Mock(
            tool_name=AGENT_DELEGATE_ID,
            execution_contract=Mock(implementation_revision="jarvis-agent-control-v18"),
            workspace_effect=None,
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

        async def findings():
            return await action_activation_verdicts(
                actions,
                Mock(),
                source_conversation_id="1",
                cleared_old_mail=frozenset(),
                authority=authority,
                work=work,
            )

        (changed,) = await findings()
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
            {item.status: item.source_start_safe for item in await findings()},
            {"succeeded": False, "awaiting_approval": False},
        )
        sql.execute(
            action.update()
            .where(action.c.origin_message_id == origin)
            .values(result={"ack_pending": False})
        )
        self.assertTrue(await quiet_source_start(database, work, authority, "1"))
        (approval,) = await findings()
        self.assertEqual(approval.status, "awaiting_approval")
        self.assertTrue(approval.source_start_safe)

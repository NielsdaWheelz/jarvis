import json
import os
import stat
import subprocess
import sys
import unittest
from contextlib import asynccontextmanager
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
COMMIT = "a" * 40
CHANGE = str(UUID(int=1))
UNITS = ["jarvis.service", "jarvis-memory.service", "jarvis-backup.service"]
DECLARATION = (DEPLOY / "memory-config.example.json").read_bytes()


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
    credentials = sys.modules["memory_credentials"]


class MemoryProvisioning(unittest.TestCase):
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
            live = root / "memory.json"
            live.write_bytes(DECLARATION)
            (root / "jarvis.env").write_text("JARVIS_OWNER_SCOPE=fixture\n")
            candidate = json.loads(DECLARATION)
            if changed:
                candidate["origins"] = ["https://memory.example.com"]
            proposed = json.dumps(candidate, indent=2).encode()
            steps = []
            stdin = SimpleNamespace(
                buffer=BytesIO(json.dumps({"memory.json": proposed.decode()}).encode())
            )

            def custody(command, **_):
                _, step, _, *args = command
                steps.append(step)
                self.assertIn("memory-config", hold.OPERATIONS)
                if step == "begin":
                    self.assertEqual(args[0], "memory-config")
                    self.assertEqual(hold.unit_names(args[4]), UNITS)
                    self.assertIn("--idle-check", args)
                return {"status": "unknown", "begin": "held"}.get(step)

            def release_check(action, *args, **kwargs):
                if action == "check_maintenance":
                    _, source, report = args  # no replacement environment file
                    self.assertEqual(
                        json.loads(source.read_bytes()),
                        {
                            "source_scope": "fixture",
                            "authority_changes": ["memory"] if changed else [],
                        },
                    )
                    env = kwargs["env"]
                    self.assertNotIn("MAINTENANCE_GOOGLE_STATE", env)
                    staged = env.get("MAINTENANCE_MEMORY_CONFIG")
                    if staged is not None:
                        steps.append("candidate")
                        self.assertEqual(Path(staged).read_bytes(), proposed)
                        self.assertEqual(
                            stat.S_IMODE(Path(staged).stat().st_mode), 0o640
                        )
                        self.assertEqual(live.read_bytes(), DECLARATION)
                    else:
                        steps.append("published")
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

            def publish_candidate(script, stage, option, *, source_env):
                steps.append("write")
                self.assertEqual(
                    (script, option, source_env),
                    (
                        "memory_credentials.py",
                        "--memory-only",
                        True,
                    ),
                )
                live.write_bytes((stage / "memory.json").read_bytes())

            with (
                patch.object(provision, "ETC", root),
                patch.object(provision, "STATE", state),
                patch.object(provision, "RELEASE", release),
                patch.object(provision.os, "geteuid", return_value=0),
                patch.object(provision.os, "umask"),
                patch.object(provision.os, "fchown"),
                patch.object(
                    provision.grp, "getgrnam", return_value=SimpleNamespace(gr_gid=42)
                ),
                patch.object(Path, "resolve", return_value=release),
                patch.object(sys, "stdin", stdin),
                patch.object(
                    sys, "argv", ["provision-change", "memory-config", CHANGE, COMMIT]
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
                    self.assertEqual(live.read_bytes(), DECLARATION)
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

    def test_memory_config_cannot_take_over_an_applying_private_hold(self):
        with TemporaryDirectory() as tmp:
            state = Path(tmp)
            (state / "held").mkdir()
            binding = {"id": CHANGE, "operation": "private-state", "units": UNITS}
            with (
                patch.object(hold, "STATE", state),
                patch.object(hold, "phase", return_value=(None, None)),
                patch.object(hold, "committed_receipts", return_value=[]),
                patch.object(hold, "hold_receipt", return_value={"binding": binding}),
                self.assertRaisesRegex(
                    RuntimeError, "only repair a memory configuration hold"
                ),
            ):
                hold.begin(
                    {
                        "id": str(UUID(int=2)),
                        "repair_of": CHANGE,
                        "operation": "memory-config",
                        "units": UNITS,
                    }
                )


class CredentialPublication(unittest.IsolatedAsyncioTestCase):
    async def test_memory_only_publishes_exact_bytes_under_schema_check(self):
        @asynccontextmanager
        async def ownership(engine):
            yield engine

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            etc = root / "etc"
            etc.mkdir()
            (root / "memory.json").write_bytes(DECLARATION)
            legacy = (
                "jarvis.env",
                "embedding.env",
                "memory.env",
                "google-oauth-state.json",
            )
            for name in legacy:
                (etc / name).write_text(name)
            engine = SimpleNamespace(dispose=AsyncMock())
            with (
                patch.dict(os.environ, JARVIS_MIGRATION_DATABASE_URL="unused"),
                patch("jarvis.db.create_engine", return_value=engine),
                patch("jarvis.ownership.maintenance_ownership", ownership),
                patch.object(credentials, "ETC", etc),
                patch.object(credentials.os, "chown") as chown,
                patch.object(credentials.os, "fchown") as fchown,
                patch.object(
                    credentials.grp, "getgrnam", return_value=SimpleNamespace(gr_gid=42)
                ),
                patch.object(
                    credentials, "require_initialized_schema", new_callable=AsyncMock
                ) as check,
                patch.object(credentials, "subprocess", Mock()) as commands,
            ):
                await credentials.install_staged(root, "--memory-only")
            check.assert_awaited_once_with(engine)
            engine.dispose.assert_awaited_once()
            commands.run.assert_not_called()
            chown.assert_called_once_with(etc, 0, 42)
            fchown.assert_called_once()
            self.assertEqual(fchown.call_args.args[1:], (0, 42))
            self.assertEqual(stat.S_IMODE(etc.stat().st_mode), 0o710)
            self.assertEqual(stat.S_IMODE((etc / "memory.json").stat().st_mode), 0o640)
            self.assertEqual((etc / "memory.json").read_bytes(), DECLARATION)
            self.assertEqual({p.name for p in etc.iterdir()}, {*legacy, "memory.json"})
            for name in legacy:
                self.assertEqual((etc / name).read_text(), name)

    def test_private_worker_install_follows_changed_authority(self):
        for bootstrap, changes, options in (
            (False, ["memory"], ()),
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
                (stage / "memory.json").write_bytes(DECLARATION)
                for name in (
                    "jarvis.env",
                    "embedding.env",
                    "memory.env",
                    "google-oauth-state.json",
                ):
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
                        (b"fixture",) * 3,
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

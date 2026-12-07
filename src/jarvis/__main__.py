"""Parse Jarvis commands before loading the service and operator dependencies."""

import argparse
import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from uuid import UUID


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jarvis")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the Jarvis private home service")
    commands.add_parser("serve-memory", help="serve shared memory and capture")
    commands.add_parser("initialize-state", help="initialize private host state")
    commands.add_parser("check-paused", help="check the stopped canonical pause")
    activation = commands.add_parser(
        "check-activation",
        help="check unfinished actions against this release while stopped",
    )
    activation.add_argument(
        "--maintenance",
        action="store_true",
        help="read authority changes and print a JSON verdict",
    )
    commands.add_parser(
        "cutover-native",
        help="inventory stopped obligations before common-main cutover",
    )
    enrollment = commands.add_parser(
        "workspace-enroll", help="enroll a workspace grant while stopped"
    )
    enrollment.add_argument(
        "--client",
        type=Path,
        help="desktop client setup file (required for initial enrollment)",
    )
    enrollment.add_argument("--email", required=True)
    enrollment.add_argument("--label")
    enrollment.add_argument("--drive", action="store_true")
    enrollment.add_argument(
        "--gmail-attachments",
        action="store_true",
        help="request mailbox read-only access for selected attachments",
    )
    commands.add_parser(
        "workspace-disconnect",
        help="invalidate the local workspace grant while stopped",
    )
    commands.add_parser(
        "owner-gmail-enroll", help="connect the stopped owner gmail editor"
    )
    commands.add_parser(
        "owner-gmail-disconnect", help="disconnect the stopped owner gmail editor"
    )
    commands.add_parser(
        "owner-drive-enroll", help="connect the stopped owner drive reader"
    )
    commands.add_parser(
        "owner-drive-disconnect", help="disconnect the stopped owner drive reader"
    )
    commands.add_parser(
        "owner-gmail-invalidate-restore",
        help="invalidate the stopped editor before restoring the database",
    )
    restore_gap = commands.add_parser(
        "workspace-restore-gap", help="record the coverage gap from a verified restore"
    )
    restore_gap.add_argument("--cut", required=True, type=datetime.fromisoformat)
    restore_gap.add_argument("--restored", required=True, type=datetime.fromisoformat)
    arrival = commands.add_parser(
        "workspace-enroll-arrivals", help="bind a stopped verified arrival handoff"
    )
    arrival.add_argument("--handoff", required=True, type=Path)
    identify = commands.add_parser(
        "workspace-identify-grant",
        help="list unidentified workspace grants or identify one grant while stopped",
    )
    identify.add_argument("grant_id", type=UUID, nargs="?")
    identify.add_argument(
        "--subject", help="exact Google subject of this historical grant"
    )
    repair = commands.add_parser(
        "workspace-confirm-removed",
        help="confirm you verified removal of the pending label on a named message",
    )
    repair.add_argument("message")
    repair.add_argument("--account", required=True)
    repair.add_argument("--grant-id", required=True, type=UUID)
    repair.add_argument("--label-id", required=True)
    commands.add_parser("dream", help="run one isolated dream while stopped")
    rebuild = commands.add_parser(
        "rebuild-memory", help="refold derived memory while stopped"
    )
    rebuild.add_argument("--cutoff", type=int, help="exclusive admission position")
    rebuild.add_argument(
        "--resume",
        action="store_true",
        help="continue the existing derived graph without resetting completed work",
    )
    memory = commands.add_parser("memory", help="inspect or repair shared memory")
    memory_commands = memory.add_subparsers(dest="memory_command", required=True)
    memory_commands.add_parser(
        "status", help="inspect capture, publication and tree progress"
    )
    capture = memory_commands.add_parser(
        "retry-capture", help="retry a repaired source without moving its boundary"
    )
    capture.add_argument(
        "source", metavar="SOURCE", help="conversation uuid or provider:native_id"
    )
    compression = memory_commands.add_parser(
        "retry-compression", help="retry one parked pairing or compression job"
    )
    compression.add_argument("work_id", type=int, help="job id from memory status")
    route = commands.add_parser("owner-chat-route", help="choose the owner chat agent")
    subcommands = route.add_subparsers(dest="route_command", required=True)
    change = subcommands.add_parser("set")
    change.add_argument("route", choices=("main", "antigravity_personal"))
    change.add_argument("--model")
    change.add_argument("--effort")
    change.add_argument("--emergency", action="store_true")
    subcommands.add_parser(
        "fresh-session", help="retire the current subscriber session"
    )
    resolve = subcommands.add_parser("resolve", help="clear a reconciled unknown turn")
    resolve.add_argument("message_id", type=UUID)
    resolve.add_argument("--discard-queued", action="store_true")
    commands.add_parser("list-parked", help="inspect parked inputs and their commands")
    release = commands.add_parser(
        "release-parked",
        help="release explicitly named parked input after operator correction",
    )
    release.add_argument("message_ids", metavar="MESSAGE_ID", type=UUID, nargs="+")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    arguments = _parser().parse_args(argv)
    from jarvis.commands import run

    return run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())

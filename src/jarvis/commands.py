"""Select the installed command before composing its service dependencies."""

from __future__ import annotations

import argparse
import logging


def run(arguments: argparse.Namespace) -> int:
    if arguments.command == "list-parked":
        from jarvis.parked import list_command

        return list_command()

    from sqlalchemy.exc import SQLAlchemyError

    logger = logging.getLogger("jarvis.cli")
    try:
        from jarvis.cli import run_host_command

        return run_host_command(arguments)
    except (RuntimeError, OSError, ValueError, SQLAlchemyError) as error:
        logger.error("Jarvis command failed: type=%s", type(error).__name__)
        return 1
    except KeyboardInterrupt:
        logger.info("Jarvis stopped by operator signal")
        return 130

"""Select the installed command before composing its service dependencies."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging


def run(arguments: argparse.Namespace) -> int:
    if arguments.command == "list-parked":
        from jarvis.parked import list_command

        return list_command()

    from sqlalchemy.exc import SQLAlchemyError
    from universal_memory import MemoryError

    logger = logging.getLogger("jarvis.cli")
    try:
        if arguments.command == "serve-memory":
            from jarvis.memory_server import serve_memory
            from jarvis.settings import MemoryServerSettings, embedding_key_from_env

            asyncio.run(
                serve_memory(MemoryServerSettings.from_env(), embedding_key_from_env())
            )
        elif arguments.command == "memory":
            from jarvis.database_config import DatabaseSettings
            from jarvis.memory_operator import memory_status, retry_memory
            from jarvis.settings import MemoryStatusSettings

            if arguments.memory_command == "status":
                print(
                    json.dumps(
                        asyncio.run(memory_status(MemoryStatusSettings.from_env())),
                        sort_keys=True,
                    )
                )
            else:
                source = (
                    arguments.source
                    if arguments.memory_command == "retry-capture"
                    else None
                )
                asyncio.run(
                    retry_memory(
                        DatabaseSettings.from_env(),
                        source,
                        work_id=getattr(arguments, "work_id", None),
                    )
                )
                print(
                    "memory retry armed; "
                    "original boundaries and completed progress preserved"
                )
        else:
            from jarvis.cli import run_host_command

            return run_host_command(arguments)
    except MemoryError as error:
        logger.error("Jarvis command failed: code=%s", error.code)
        return 1
    except (RuntimeError, OSError, ValueError, SQLAlchemyError) as error:
        logger.error("Jarvis command failed: type=%s", type(error).__name__)
        return 1
    except KeyboardInterrupt:
        logger.info("Jarvis stopped by operator signal")
        return 130
    return 0

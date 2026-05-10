from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from alembic.config import Config

from alembic import command
from bot.config import load_settings

logger = logging.getLogger(__name__)


def _ensure_sqlite_dir(url: str) -> None:
    if url.startswith("sqlite"):
        path_part = url.split("///", 1)[-1].lstrip("/")
        if path_part:
            Path(path_part).parent.mkdir(parents=True, exist_ok=True)


def _run_upgrade_sync() -> None:
    _ensure_sqlite_dir(load_settings().database_url)
    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.upgrade(cfg, "head")


async def run_migrations() -> None:
    logger.info("Running database migrations to head...")
    await asyncio.to_thread(_run_upgrade_sync)
    logger.info("Migrations complete.")

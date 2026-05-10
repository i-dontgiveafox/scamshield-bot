from __future__ import annotations

import logging
from pathlib import Path

from bot.db.services import add_global_hash, list_global_hashes
from bot.db.session import session_scope
from bot.utils.image_pipeline import _compute_phash_sync

logger = logging.getLogger(__name__)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


async def load_seed_images() -> int:
    """Hash any image files in seeds/scam_images/ and add them to the global
    DB if it's empty. Returns the number of seeds added.

    Idempotent: only runs if the global table has zero rows. Operators can
    re-seed manually by truncating `scam_image_hash`.
    """
    seeds_dir = _project_root() / "seeds" / "scam_images"
    if not seeds_dir.is_dir():
        return 0

    async with session_scope() as session:
        existing = await list_global_hashes(session)
        if existing:
            return 0

        added = 0
        for path in sorted(seeds_dir.iterdir()):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                continue
            try:
                phash = _compute_phash_sync(path.read_bytes())
            except OSError as exc:
                logger.warning("Failed to read seed %s: %s", path, exc)
                continue
            if phash is None:
                continue
            row = await add_global_hash(
                session,
                phash=phash,
                label=path.stem,
                submitted_by_guild_id=None,
                approved_by_user_id=None,
            )
            if row is not None:
                added += 1

        if added:
            logger.info("Seeded %d known scam image hashes", added)
        return added

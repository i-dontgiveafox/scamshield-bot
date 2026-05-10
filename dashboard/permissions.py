from __future__ import annotations

import time
from typing import Any

# Discord permission bitfield: MANAGE_GUILD = 1 << 5
MANAGE_GUILD = 0x20

_cache: dict[tuple[int, int], tuple[float, bool]] = {}
CACHE_TTL = 60.0


def can_manage_guild(user_guild: dict[str, Any]) -> bool:
    """Check the cached `permissions` int returned by /users/@me/guilds.

    Discord includes a permissions int per guild in the user-guilds response —
    cheaper than fetching member info for each guild. This represents the
    user's permissions in that guild.
    """
    perms_raw = user_guild.get("permissions")
    if perms_raw is None:
        return False
    try:
        perms = int(perms_raw)
    except (TypeError, ValueError):
        return False
    # Owner check
    if user_guild.get("owner") is True:
        return True
    return (perms & MANAGE_GUILD) != 0


def cache_get(user_id: int, guild_id: int) -> bool | None:
    entry = _cache.get((user_id, guild_id))
    if entry is None:
        return None
    expires, value = entry
    if time.monotonic() > expires:
        _cache.pop((user_id, guild_id), None)
        return None
    return value


def cache_put(user_id: int, guild_id: int, allowed: bool) -> None:
    _cache[(user_id, guild_id)] = (time.monotonic() + CACHE_TTL, allowed)

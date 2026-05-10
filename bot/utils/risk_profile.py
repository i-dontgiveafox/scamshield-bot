from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import discord


def build_risk_profile(member: discord.Member) -> dict[str, Any]:
    """Cheap behavioural signal pack rendered into the mod alert.

    None of these on their own prove compromise — together they help mods
    decide quickly. Common patterns of compromised accounts:
      - account is years old (legitimate user) but joined the server
        days ago and this is their first activity
      - or account is brand new, no avatar, no roles, joined seconds before
        sending @everyone
    """
    now = datetime.now(UTC)

    created = (
        member.created_at.replace(tzinfo=UTC)
        if member.created_at.tzinfo is None
        else member.created_at
    )
    account_age_days = (now - created).days

    joined = member.joined_at
    if joined is not None:
        joined = joined.replace(tzinfo=UTC) if joined.tzinfo is None else joined
        days_in_server: int | None = (now - joined).days
    else:
        days_in_server = None

    role_count = max(0, len(member.roles) - 1)

    return {
        "account_age_days": account_age_days,
        "days_in_server": days_in_server,
        "is_new_account": account_age_days < 30,
        "is_recently_joined": days_in_server is not None and days_in_server < 7,
        "has_avatar": member.avatar is not None,
        "role_count": role_count,
        "is_boosting": member.premium_since is not None,
    }


def summarise_risk_profile(profile: dict[str, Any]) -> str:
    bits: list[str] = []
    age = profile.get("account_age_days")
    if age is not None:
        bits.append(f"account {age}d old")

    days = profile.get("days_in_server")
    if days is None:
        bits.append("not currently a member")
    else:
        bits.append(f"in server {days}d")

    if profile.get("is_new_account"):
        bits.append("new account")
    if profile.get("is_recently_joined"):
        bits.append("recently joined")
    if not profile.get("has_avatar"):
        bits.append("no avatar")
    if profile.get("is_boosting"):
        bits.append("server booster")

    return " · ".join(bits)

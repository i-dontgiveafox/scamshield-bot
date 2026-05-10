from __future__ import annotations

import logging
import secrets
import urllib.parse
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from bot.config import load_settings

logger = logging.getLogger(__name__)

DISCORD_API = "https://discord.com/api/v10"
SESSION_COOKIE = "scamshield_session"
STATE_COOKIE = "scamshield_oauth_state"
SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days

_serializer: URLSafeTimedSerializer | None = None


def _get_serializer() -> URLSafeTimedSerializer:
    global _serializer
    if _serializer is None:
        s = load_settings()
        if not s.dashboard_secret_key:
            raise RuntimeError(
                "DASHBOARD_SECRET_KEY is not set. Generate one with "
                "`python -c 'import secrets; print(secrets.token_urlsafe(32))'` "
                "and put it in your .env file."
            )
        _serializer = URLSafeTimedSerializer(s.dashboard_secret_key, salt="scamshield-session")
    return _serializer


def _redirect_uri() -> str:
    s = load_settings()
    return f"{s.dashboard_base_url.rstrip('/')}{s.dashboard_oauth_redirect_path}"


def build_authorize_url(state: str) -> str:
    s = load_settings()
    params = {
        "client_id": str(s.discord_application_id),
        "response_type": "code",
        "scope": "identify guilds",
        "redirect_uri": _redirect_uri(),
        "state": state,
        "prompt": "consent",
    }
    return f"https://discord.com/api/oauth2/authorize?{urllib.parse.urlencode(params)}"


async def exchange_code(code: str) -> dict[str, Any]:
    s = load_settings()
    if s.discord_client_secret is None:
        raise HTTPException(status_code=500, detail="Discord OAuth client secret not configured")
    data = {
        "client_id": str(s.discord_application_id),
        "client_secret": s.discord_client_secret,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": _redirect_uri(),
    }
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"{DISCORD_API}/oauth2/token",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    if resp.status_code != 200:
        logger.warning("OAuth token exchange failed: %s %s", resp.status_code, resp.text)
        raise HTTPException(status_code=400, detail="OAuth token exchange failed")
    return resp.json()


async def fetch_user(access_token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{DISCORD_API}/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Failed to fetch user")
    return resp.json()


async def fetch_user_guilds(access_token: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{DISCORD_API}/users/@me/guilds",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if resp.status_code != 200:
        return []
    return resp.json()


def make_session(user_id: int, username: str, access_token: str) -> str:
    payload = {
        "uid": user_id,
        "name": username,
        "tok": access_token,
        "iat": datetime.now(UTC).isoformat(),
    }
    return _get_serializer().dumps(payload)


def read_session(request: Request) -> dict[str, Any] | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    try:
        return _get_serializer().loads(raw, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return None


def random_state() -> str:
    return secrets.token_urlsafe(24)


def session_lifetime_seconds() -> int:
    return SESSION_MAX_AGE


def state_cookie_lifetime_seconds() -> int:
    return 600  # 10 minutes

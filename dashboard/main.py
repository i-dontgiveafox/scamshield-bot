from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from bot.config import load_settings
from bot.db.migrate import run_migrations
from bot.db.models import Action
from bot.db.services import (
    add_allowlist,
    get_or_create_guild_config,
    list_phrases,
    remove_allowlist,
    set_action,
    set_alert_channel,
    set_dm_recovery,
)
from bot.db.session import dispose_engine, session_scope
from bot.utils.quota import get_quota_state
from dashboard.auth import (
    SESSION_COOKIE,
    STATE_COOKIE,
    build_authorize_url,
    exchange_code,
    fetch_user,
    fetch_user_guilds,
    make_session,
    random_state,
    read_session,
    session_lifetime_seconds,
    state_cookie_lifetime_seconds,
)
from dashboard.permissions import cache_get, cache_put, can_manage_guild

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_migrations()
    yield
    await dispose_engine()


app = FastAPI(
    title="ScamShield Dashboard",
    description="Per-server configuration UI for ScamShield",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


def require_session(request: Request) -> dict:
    sess = read_session(request)
    if sess is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return sess


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    sess = read_session(request)
    if sess is None:
        return templates.TemplateResponse(request, "login.html", {"request": request})
    guilds = await fetch_user_guilds(sess["tok"])
    manageable = [g for g in guilds if can_manage_guild(g)]
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"request": request, "user": sess, "guilds": manageable},
    )


@app.get("/auth/login")
async def auth_login() -> RedirectResponse:
    state = random_state()
    url = build_authorize_url(state)
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=state_cookie_lifetime_seconds(),
        httponly=True,
        secure=False,  # set True behind TLS
        samesite="lax",
    )
    return response


@app.get("/auth/callback")
async def auth_callback(request: Request, code: str, state: str) -> RedirectResponse:
    cookie_state = request.cookies.get(STATE_COOKIE)
    if not cookie_state or cookie_state != state:
        raise HTTPException(status_code=400, detail="OAuth state mismatch")

    token_data = await exchange_code(code)
    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(status_code=400, detail="No access token")

    user = await fetch_user(access_token)
    sess = make_session(int(user["id"]), user.get("username", "user"), access_token)

    response = RedirectResponse("/", status_code=302)
    response.set_cookie(
        SESSION_COOKIE,
        sess,
        max_age=session_lifetime_seconds(),
        httponly=True,
        secure=False,
        samesite="lax",
    )
    response.delete_cookie(STATE_COOKIE)
    return response


@app.post("/auth/logout")
async def auth_logout() -> RedirectResponse:
    response = RedirectResponse("/", status_code=302)
    response.delete_cookie(SESSION_COOKIE)
    return response


async def _verify_can_manage(sess: dict, guild_id: int) -> None:
    cached = cache_get(sess["uid"], guild_id)
    if cached is True:
        return
    if cached is False:
        raise HTTPException(status_code=403, detail="No Manage Server permission")
    guilds = await fetch_user_guilds(sess["tok"])
    target = next((g for g in guilds if int(g["id"]) == guild_id), None)
    if target is None:
        cache_put(sess["uid"], guild_id, False)
        raise HTTPException(status_code=403, detail="Not in that server")
    allowed = can_manage_guild(target)
    cache_put(sess["uid"], guild_id, allowed)
    if not allowed:
        raise HTTPException(status_code=403, detail="No Manage Server permission")


@app.get("/guild/{guild_id}", response_class=HTMLResponse)
async def guild_view(request: Request, guild_id: int, sess: dict = Depends(require_session)):
    await _verify_can_manage(sess, guild_id)
    async with session_scope() as session:
        cfg = await get_or_create_guild_config(session, guild_id)
        phrases = await list_phrases(session, guild_id)
    quota = await get_quota_state(guild_id)
    return templates.TemplateResponse(
        request,
        "guild.html",
        {
            "request": request,
            "user": sess,
            "guild_id": guild_id,
            "cfg": cfg,
            "phrases": phrases,
            "quota": quota,
            "actions": [a.value for a in Action],
        },
    )


@app.post("/guild/{guild_id}/action")
async def update_action(
    guild_id: int, action: str, sess: dict = Depends(require_session)
) -> RedirectResponse:
    await _verify_can_manage(sess, guild_id)
    try:
        action_enum = Action(action)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid action") from exc
    async with session_scope() as session:
        await set_action(session, guild_id, action_enum)
    return RedirectResponse(f"/guild/{guild_id}", status_code=303)


@app.post("/guild/{guild_id}/alerts")
async def update_alerts(
    guild_id: int, channel_id: str, sess: dict = Depends(require_session)
) -> RedirectResponse:
    await _verify_can_manage(sess, guild_id)
    try:
        cid: int | None = int(channel_id) if channel_id.strip() else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid channel id") from exc
    async with session_scope() as session:
        await set_alert_channel(session, guild_id, cid)
    return RedirectResponse(f"/guild/{guild_id}", status_code=303)


@app.post("/guild/{guild_id}/dm")
async def update_dm(
    guild_id: int, enabled: str = "off", sess: dict = Depends(require_session)
) -> RedirectResponse:
    await _verify_can_manage(sess, guild_id)
    async with session_scope() as session:
        await set_dm_recovery(session, guild_id, enabled.lower() == "on")
    return RedirectResponse(f"/guild/{guild_id}", status_code=303)


@app.post("/guild/{guild_id}/allow")
async def allow_user(
    guild_id: int, user_id: str, sess: dict = Depends(require_session)
) -> RedirectResponse:
    await _verify_can_manage(sess, guild_id)
    try:
        uid = int(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid user id") from exc
    async with session_scope() as session:
        await add_allowlist(session, guild_id, uid)
    return RedirectResponse(f"/guild/{guild_id}", status_code=303)


@app.post("/guild/{guild_id}/deny")
async def deny_user(
    guild_id: int, user_id: str, sess: dict = Depends(require_session)
) -> RedirectResponse:
    await _verify_can_manage(sess, guild_id)
    try:
        uid = int(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid user id") from exc
    async with session_scope() as session:
        await remove_allowlist(session, guild_id, uid)
    return RedirectResponse(f"/guild/{guild_id}", status_code=303)


def run() -> None:
    import uvicorn

    s = load_settings()
    if not s.dashboard_secret_key:
        raise SystemExit(
            "DASHBOARD_SECRET_KEY is not set in .env — refusing to start the dashboard."
        )
    uvicorn.run(
        "dashboard.main:app",
        host="0.0.0.0",  # noqa: S104 — dashboard binds publicly behind reverse proxy
        port=8000,
        log_level=s.log_level.lower(),
    )


if __name__ == "__main__":
    run()

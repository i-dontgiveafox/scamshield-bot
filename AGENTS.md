# Repository Guidelines

## Project Structure & Module Organization

ScamShield is a Python 3.12 Discord moderation bot with a FastAPI dashboard.
Core bot startup lives in `bot/main.py`; slash commands and detectors are in
`bot/cogs/`; shared utilities are in `bot/utils/`; SQLAlchemy models and service
functions are in `bot/db/`. The dashboard app is under `dashboard/`, with Jinja
templates in `dashboard/templates/` and CSS in `dashboard/static/`. Alembic
migrations live in `alembic/versions/`, seed phrase and image-hash inputs live in
`seeds/`, deployment examples live in `deploy/`, and tests live in `tests/`.

## Build, Test, and Development Commands

Use the local venv on Windows:

```powershell
.\.venv\Scripts\activate
pip install -e ".[dev]"
```

Key commands:

- `pytest`: run the test suite with coverage for `bot`.
- `ruff check .`: lint imports, async code, security rules, and common bugs.
- `ruff format .`: format Python files.
- `pyright`: run static type checks for `bot`, `dashboard`, and `tests`.
- `alembic upgrade head`: apply database migrations.
- `python -m bot.main` or `scamshield`: run the Discord bot.
- `python -m dashboard.main` or `scamshield-dashboard`: run the dashboard on port `8000`.
- `docker compose up --build`: run bot and dashboard containers.

## Coding Style & Naming Conventions

Ruff targets Python 3.12 with 100-character lines. Use 4-space indentation,
explicit type annotations on public functions, `snake_case` for functions and
variables, `PascalCase` for classes, and clear cog names such as
`SpamDetector` or `OcrCheck`. Keep Discord command handlers thin; put reusable
database logic in `bot/db/services.py` and reusable detection logic in
`bot/utils/`.

## Testing Guidelines

Pytest discovers tests from `tests/`. Name files `test_*.py` and test functions
`test_<behavior>()`. Add focused unit tests for pure utilities first, especially
rolling-window, quota, rate-limit, and parsing behavior. Before submitting, run
`pytest`, `ruff check .`, and `pyright`.

## Commit & Pull Request Guidelines

This checkout does not include Git history, so use concise imperative commits
such as `Fix Pyright venv resolution` or `Add OCR quota tests`. Pull requests
should describe the behavior change, list verification commands, mention any
new environment variables or migrations, and include dashboard screenshots when
UI templates or CSS change.

## Security & Configuration Tips

Copy `.env.example` to `.env` and keep real secrets out of version control.
Required secrets include `DISCORD_BOT_TOKEN`, `DISCORD_APPLICATION_ID`, and
`OWNER_USER_ID`; dashboard OAuth also needs `DISCORD_CLIENT_SECRET` and
`DASHBOARD_SECRET_KEY`. Never commit `data/scamshield.db`, `.env`, cache
directories, or generated credentials.

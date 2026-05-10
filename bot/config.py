from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    discord_bot_token: str = Field(..., min_length=1)
    discord_application_id: int
    discord_client_secret: str | None = None
    dev_guild_id: int | None = None
    database_url: str = "sqlite+aiosqlite:///./data/scamshield.db"
    owner_user_id: int | None = None
    premium_sku_id: int | None = None
    log_level: str = "INFO"

    openai_api_key: str | None = None
    openai_vision_model: str = "gpt-4o-mini"
    monthly_spend_cap_usd: float = 50.0

    free_tier_credits: int = 10
    premium_tier_credits: int = 500
    premium_ai_tier_credits: int = -1  # -1 = unlimited

    ai_rate_limit_per_minute: int = 10

    # Empty default = dashboard refuses to start until the operator sets one.
    # Bot itself doesn't need this; only the FastAPI process does.
    dashboard_secret_key: str = ""
    dashboard_base_url: str = "http://localhost:8000"
    dashboard_oauth_redirect_path: str = "/auth/callback"

    @field_validator(
        "dev_guild_id",
        "owner_user_id",
        "premium_sku_id",
        "openai_api_key",
        "discord_client_secret",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, v: object) -> object:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


def load_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

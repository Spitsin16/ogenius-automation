from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    postgres_db: str = "ogenius"
    postgres_user: str = "ogenius"
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    instagram_mode: Literal["mock"] = "mock"
    instagram_live_send: bool = False
    monitoring_token: SecretStr = SecretStr("")
    instagram_webhook_verify_token: SecretStr = SecretStr("")
    instagram_app_secret: SecretStr = SecretStr("")
    instagram_account_id: str = ""
    instagram_access_token: SecretStr = SecretStr("")
    instagram_insights_access_token: SecretStr = SecretStr("")
    instagram_graph_version: str = "v27.0"
    public_asset_base_url: str = ""
    asset_directory: str = "/app/uploads"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()

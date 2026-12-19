from decimal import Decimal
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Dharti Agri Rentals API"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://dharti:dharti@localhost:5432/dharti"
    test_database_url: str = "postgresql+psycopg://dharti:dharti@localhost:5432/dharti_test"

    jwt_secret: str = "change-me-in-production-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    dev_fixed_otp: str = "123456"

    queue_strategy: str = "fairqueue"
    allocation_strategy: str = "nearest"
    travel_provider: str = "graph"
    agripulse_provider: str = "simulated"
    travel_buffer_minutes: int = 30
    business_timezone: str = "Asia/Kolkata"
    business_day_start_hour: int = 6
    business_day_end_hour: int = 20

    media_root: str = "./media"
    media_url_prefix: str = "/media"

    cors_origins: str = "http://localhost:3000"

    small_tool_daily_rate: Decimal = Decimal("300.00")
    small_tool_deposit: Decimal = Decimal("1000.00")
    subsidy_default_claim_pct: Decimal = Decimal("40.00")
    demo_tools: bool = False

    @field_validator("cors_origins")
    @classmethod
    def strip_cors(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

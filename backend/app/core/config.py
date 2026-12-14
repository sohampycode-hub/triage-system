from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_NAME: str = "Emergency Triage Management System"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    DATABASE_URL: str = (
        "postgresql+asyncpg://triage_user:Soham2006@localhost:5432/triage_db"
    )
    ENCRYPTION_MASTER_KEY: str = "xs8igiqx0oTxfaI9toIvlBxb6d71p7uipOmiysQ2FtY="
    BOOTSTRAP_TOKEN: str = ""

    JWT_SECRET_KEY: str = "soham1sudip2sanjoy3subhadeep4fcukcodersmakautwb2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    MFA_CHALLENGE_EXPIRE_MINUTES: int = 5

    ACCESS_COOKIE_NAME: str = "triage_access_token"
    REFRESH_COOKIE_NAME: str = "triage_refresh_token"
    MFA_COOKIE_NAME: str = "triage_mfa_challenge"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"
    OSRM_BASE_URL: str = "https://router.project-osrm.org/route/v1/driving"
    EXTERNAL_API_TIMEOUT_SECONDS: float = 8.0

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        env = self.APP_ENV.strip().lower()
        if env in {"production", "prod", "staging"}:
            weak_jwt = {
                "",
                "replace_with_a_long_random_secret_key",
                "soham1sudip2sanjoy3subhadeep4fcukcodersmakautwb2026",
            }
            weak_enc = {
                "",
                "replace_with_a_fernet_or_aes_key",
                "xs8igiqx0oTxfaI9toIvlBxb6d71p7uipOmiysQ2FtY=",
            }
            if self.JWT_SECRET_KEY in weak_jwt or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong secret (>= 32 chars) in non-development environments."
                )
            if self.ENCRYPTION_MASTER_KEY in weak_enc:
                raise ValueError(
                    "ENCRYPTION_MASTER_KEY must be explicitly configured in non-development environments."
                )
        return self


settings = Settings()
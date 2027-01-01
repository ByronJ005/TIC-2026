from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql://postgres:basepg123@localhost:5432/boletoya_db"
    JWT_SECRET_KEY: str = "secret-boletoya-super-secure-key-change-in-prod-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    FRONTEND_URL: str = "http://localhost:5173"

    SEED_USER_PASSWORD: SecretStr | None = None

    # Password recovery
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # SMTP (Mailtrap Email Sandbox during testing). No real credentials as defaults.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 2525
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    MAIL_FROM_ADDRESS: str = "no-reply@boletoya.local"
    MAIL_FROM_NAME: str = "BoletoYa"

    # Cooperative logos
    LOGO_UPLOAD_DIR: str = "static/logos"
    LOGO_MAX_SIZE_BYTES: int = 2 * 1024 * 1024  # 2 MB

    # Periodic expiration of overdue pending trips (Submodule 08)
    TRIP_EXPIRATION_ENABLED: bool = False

    # Reservations: rate limiting & automatic expiration (Submodule 10)
    RESERVATION_RATE_LIMIT_MAX_ATTEMPTS: int = 5
    RESERVATION_RATE_LIMIT_WINDOW_SECONDS: int = 60
    RESERVATION_EXPIRATION_ENABLED: bool = False
    RESERVATION_EXPIRATION_INTERVAL_SECONDS: int = 60


settings = Settings()

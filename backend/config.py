from functools import lru_cache
import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Royal Haven PG Management System"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    SERVE_STATIC_FRONTEND: bool = True

    DATABASE_URL: str = "sqlite:///./pgms_local.db"

    JWT_SECRET_KEY: str = "dev-insecure-secret-change-in-production-64-chars-minimum-recommended"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    CORS_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:8000"

    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15

    ADMIN_AUTO_BOOTSTRAP: bool = True
    INITIAL_ADMIN_USERNAME: str = "admin"
    INITIAL_ADMIN_PASSWORD: str = "admin123"

    CRON_SECRET: str = ""

    STORAGE_BACKEND: str = "local"
    LOCAL_UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 5

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "pgms-documents"

    S3_BUCKET: str = ""
    S3_ENDPOINT: str = ""
    S3_REGION: str = "auto"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@example.com"
    SMTP_USE_TLS: bool = True

    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_TEMPLATE_NAMESPACE: str = ""

    SMS_PROVIDER_URL: str = ""
    SMS_API_KEY: str = ""
    SMS_SENDER_ID: str = ""

    PG_NAME: str = "Royal Haven Luxury PG"
    PG_TAGLINE: str = "Refined Paying Guest Living"
    PG_ADDRESS: str = "42 Residency Road, Indiranagar, Bengaluru - 560038"
    PG_PHONE: str = "+91 98765 43210"
    PG_EMAIL: str = "concierge@royalhavenpg.example"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production" or bool(os.getenv("VERCEL"))

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def effective_cookie_secure(self) -> bool:
        return self.COOKIE_SECURE or self.is_production

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache()
def get_settings() -> Settings:
    return Settings()

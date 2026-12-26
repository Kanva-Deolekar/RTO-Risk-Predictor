"""Centralized backend configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from .env if present (does not fail if missing)
load_dotenv(BASE_DIR / ".env")


class BaseConfig:
    """Shared configuration defaults across all environments."""

    APP_NAME = "AI-Based RTO Risk Predictor"
    APP_VERSION = "0.1.0"
    API_PREFIX = os.getenv("API_PREFIX", "/api/v1")

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-in-production")
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))

    # Secure session cookie configuration
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in (
        "true",
        "1",
        "yes",
    )
    SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "rto_session")
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_LIFETIME_SECONDS", str(60 * 60 * 24 * 7)))

    # CORS origins for decoupled API consumption
    CORS_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "*").split(",")
        if origin.strip()
    ]

    # MongoDB Atlas configuration (read from environment only; never expose in APIs)
    MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
    DB_NAME = (
        os.getenv("DB_NAME")
        or os.getenv("MONGODB_DB_NAME")
        or "rto_predictor"
    ).strip()
    MONGODB_SERVER_SELECTION_TIMEOUT_MS = int(
        os.getenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "5000")
    )
    MONGODB_CONNECT_TIMEOUT_MS = int(
        os.getenv("MONGODB_CONNECT_TIMEOUT_MS", "5000")
    )
    MONGODB_SOCKET_TIMEOUT_MS = int(
        os.getenv("MONGODB_SOCKET_TIMEOUT_MS", "10000")
    )
    MONGODB_AUTO_INIT = os.getenv("MONGODB_AUTO_INIT", "true").lower() in (
        "true",
        "1",
        "yes",
    )

    # Placeholder settings for future ML phase (not loaded yet)
    ML_ARTIFACTS_DIR = str(BASE_DIR / os.getenv("ML_ARTIFACTS_DIR", "ml/artifacts"))
    ML_MODEL_FILENAME = os.getenv("ML_MODEL_FILENAME", "rto_model.joblib")

    # Placeholder settings for future WhatsApp Cloud API phase
    WHATSAPP_API_BASE_URL = os.getenv(
        "WHATSAPP_API_BASE_URL", "https://graph.facebook.com/v21.0"
    )
    WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")

    JSON_SORT_KEYS = False


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"
    DEBUG = os.getenv("FLASK_DEBUG", "true").lower() in ("true", "1", "yes")
    TESTING = False


class TestingConfig(BaseConfig):
    ENV_NAME = "testing"
    DEBUG = False
    TESTING = True
    MONGODB_AUTO_INIT = False


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"
    DEBUG = False
    TESTING = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> type[BaseConfig]:
    """Return the configuration class matching the requested or active environment."""
    env = (config_name or os.getenv("FLASK_ENV", "development")).strip().lower()
    return CONFIG_MAP.get(env, DevelopmentConfig)

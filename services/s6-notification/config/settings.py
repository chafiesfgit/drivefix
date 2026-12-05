import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


SERVICE_NAME = "s6-notification"
DEBUG = env_bool("DEBUG", True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "change-me-in-production")
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "corsheaders",
    "notifications",
]

MIDDLEWARE = [
    "common.metrics.metrics_middleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"


def build_database():
    """One database per service. Empty DATABASE_URL = a local SQLite file."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}
    parsed = urlparse(url)
    if parsed.scheme in ("postgres", "postgresql"):
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
        }
    raise ValueError("DATABASE_URL must start with postgres:// (or be empty for SQLite)")


DATABASES = {"default": build_database()}

# --- Shared contract values ---------------------------------------------------
JWT_SECRET = os.getenv("JWT_SECRET", "drivefix-demo-secret-change-me")
SERVICE_KEY = os.getenv("SERVICE_KEY", "drivefix-internal-key")
CORS_ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ORIGIN", "http://localhost:5173").split(",") if o.strip()
]
CORS_ALLOW_HEADERS = ["authorization", "content-type", "x-service-key", "accept", "origin"]
CORS_ALLOW_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]

# --- Asynchronous messaging (RabbitMQ). Empty = HTTP only. ----------------------
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "").strip()

# --- S6 only --------------------------------------------------------------------
# Language used when the caller does not say which one (events carry no language).
DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "fr")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}

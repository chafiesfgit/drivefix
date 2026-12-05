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


SERVICE_NAME = "s3-mechanic"
DEBUG = env_bool("DEBUG", True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "change-me-in-production")
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "corsheaders",
    "mechanics",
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

# --- Other services (best effort, never block a booking) ------------------------
S1_URL = os.getenv("S1_URL", "http://localhost:4001/api/v1").rstrip("/")
S6_URL = os.getenv("S6_URL", "http://localhost:4006/api/v1").rstrip("/")
S6_NOTIFY = env_bool("S6_NOTIFY", True)

# --- S3 only -------------------------------------------------------------------
# Algeria is UTC+1 all year (no daylight saving). Used for "today", "now" and the 2 h cancel rule.
LOCAL_UTC_OFFSET_HOURS = int(os.getenv("LOCAL_UTC_OFFSET_HOURS", "1"))
CANCEL_MIN_HOURS = int(os.getenv("CANCEL_MIN_HOURS", "2"))
DEFAULT_OPEN = os.getenv("DEFAULT_OPEN", "08:00")
DEFAULT_CLOSE = os.getenv("DEFAULT_CLOSE", "17:00")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}

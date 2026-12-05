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


SERVICE_NAME = "s2-parts"
DEBUG = env_bool("DEBUG", True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "change-me-in-production")
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "corsheaders",
    "parts",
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

# --- Cache. REDIS_URL set = shared Redis (Docker); empty = in-process memory (local run, tests). -----
REDIS_URL = os.getenv("REDIS_URL", "").strip()
CATALOGUE_CACHE_SECONDS = int(os.getenv("CATALOGUE_CACHE_SECONDS", "60"))
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL,
                          "KEY_PREFIX": "s2"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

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

# --- Other services (best effort, except S5 for online payments) -----------------
S1_URL = os.getenv("S1_URL", "http://localhost:4001/api/v1").rstrip("/")
S5_URL = os.getenv("S5_URL", "http://localhost:4005/api/v1").rstrip("/")
S6_URL = os.getenv("S6_URL", "http://localhost:4006/api/v1").rstrip("/")
S6_NOTIFY = env_bool("S6_NOTIFY", True)

# --- S2 only -------------------------------------------------------------------
# Delivery fee used when a wilaya has no row in the delivery_fees table.
DEFAULT_DELIVERY_FEE = int(os.getenv("DEFAULT_DELIVERY_FEE", "1200"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}

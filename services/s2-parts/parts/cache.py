"""Catalogue cache (Redis in Docker, memory otherwise).

The part search and the part page are public and read far more than they change, so their JSON answer is kept
for CATALOGUE_CACHE_SECONDS. Every key carries a version number; any change to a part, an offer or a review
raises the version (see signals.py), which makes all older answers unreachable at once. A stale price can
therefore never outlive the change that caused it.

If Redis is down the cache is skipped: the request is answered from PostgreSQL and the header says BYPASS.
"""
import logging

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from prometheus_client import Counter

log = logging.getLogger("s2.cache")
CACHE_REQUESTS = Counter("drivefix_cache_requests_total", "Catalogue cache lookups", ["result"])
VERSION_KEY = "catalogue:version"


def current_version():
    version = cache.get(VERSION_KEY)
    if version is None:
        cache.add(VERSION_KEY, 1, None)
        version = cache.get(VERSION_KEY) or 1
    return version


def invalidate_catalogue():
    try:
        current_version()
        cache.incr(VERSION_KEY)
    except Exception:  # noqa: BLE001 - never break a write because the cache is down
        log.warning("could not invalidate the catalogue cache", exc_info=True)


def cached_json(request, build):
    """Return the cached answer for this URL, or run build() (a JsonResponse), keep it and return it."""
    try:
        key = f"catalogue:v{current_version()}:{request.get_full_path()}"
        body = cache.get(key)
    except Exception:  # noqa: BLE001
        log.warning("cache unavailable, answering from the database", exc_info=True)
        CACHE_REQUESTS.labels("bypass").inc()
        response = build()
        response["X-Cache"] = "BYPASS"
        return response
    if body is not None:
        CACHE_REQUESTS.labels("hit").inc()
        response = HttpResponse(body, content_type="application/json")
        response["X-Cache"] = "HIT"
        return response
    CACHE_REQUESTS.labels("miss").inc()
    response = build()
    if response.status_code == 200:
        try:
            cache.set(key, response.content, settings.CATALOGUE_CACHE_SECONDS)
        except Exception:  # noqa: BLE001
            log.warning("could not store in the cache", exc_info=True)
    response["X-Cache"] = "MISS"
    return response

"""Prometheus metrics for one service. The same file lives in every service's common/ folder.

What it does:
  * counts every request (method, route, status) and times it (histogram);
  * answers GET /metrics itself, before URL routing, so no urls.py has to change;
  * refuses /metrics when the request came through the gateway (Traefik adds X-Forwarded-For),
    so only Prometheus, which scrapes the service directly, can read it.

gunicorn runs several worker processes. With PROMETHEUS_MULTIPROC_DIR set (the Docker entrypoint does it)
the workers write to shared files and /metrics adds them up. Without it (runserver, tests) one process is enough.
"""
import os
import time

from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest, multiprocess

REQUESTS = Counter("drivefix_http_requests_total", "HTTP requests handled", ["method", "route", "status"])
LATENCY = Histogram(
    "drivefix_http_request_duration_seconds", "Time spent handling a request", ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
SKIPPED = ("/metrics", "/health", "/api/v1/health")


def route_label(request):
    """The URL pattern, never the real URL: /parts/<str:pk> stays one label however many ids exist."""
    match = getattr(request, "resolver_match", None)
    route = (match.route if match else "") or ""
    if not route or route.startswith("^.*"):
        return "unmatched"
    return "/" + route.lstrip("/")


def render_metrics():
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry)
    return generate_latest()


def metrics_middleware(get_response):
    def middleware(request):
        if request.path == "/metrics":
            if request.headers.get("X-Forwarded-For"):
                return HttpResponse('{"error": {"code": "NOT_FOUND", "message": "Route not found"}}', status=404, content_type="application/json")
            return HttpResponse(render_metrics(), content_type=CONTENT_TYPE_LATEST)
        started = time.perf_counter()
        response = get_response(request)
        if request.path not in SKIPPED:
            route = route_label(request)
            REQUESTS.labels(request.method, route, str(response.status_code)).inc()
            LATENCY.labels(request.method, route).observe(time.perf_counter() - started)
        return response

    return middleware

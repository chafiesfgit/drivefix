"""Container entrypoint shared by every service.

What it does, in order:
  1. migrate the service's own database (retries until PostgreSQL accepts connections);
  2. load the demo data once (SEED_ON_START=true; a marker file stops a second load after a restart);
  3. register the service in Consul with a health check and the tags Traefik reads to route traffic;
  4. start the server (gunicorn) or, with ROLE=worker, the RabbitMQ consumer;
  5. on SIGTERM, deregister from Consul first, so the gateway stops sending requests before the process exits.

Settings (environment): SERVICE_NAME, SERVICE_PORT, TRAEFIK_PREFIX, CONSUL_HTTP_ADDR, ADVERTISE_ADDRESS,
SEED_ON_START, SEED_ARGS, ROLE (web | worker), GUNICORN_WORKERS.
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

MARKER = "/tmp/.drivefix-seeded"
METRICS_DIR = "/tmp/prometheus-multiproc"


def service_definition(name, port, address, prefix, interval="10s"):
    """The Consul registration for one instance. Traefik turns the tags into a route:
    requests starting with `prefix` go to this service with the prefix removed."""
    router = name
    return {
        "ID": f"{name}-{address}-{port}",
        "Name": name,
        "Address": address,
        "Port": port,
        "Tags": [
            "traefik.enable=true",
            f"traefik.http.routers.{router}.rule=PathPrefix(`{prefix}`)",
            f"traefik.http.routers.{router}.entrypoints=web",
            f"traefik.http.routers.{router}.middlewares={router}-strip",
            f"traefik.http.middlewares.{router}-strip.stripprefix.prefixes={prefix}",
        ],
        "Check": {
            "HTTP": f"http://{address}:{port}/health",
            "Interval": interval,
            "Timeout": "2s",
            "DeregisterCriticalServiceAfter": "1m",
        },
    }


def consul_call(consul, path, payload=None, attempts=30):
    """PUT to the local Consul agent, retrying while it starts. Returns True on success."""
    for _ in range(attempts):
        request = urllib.request.Request(
            f"{consul}{path}", data=json.dumps(payload).encode() if payload is not None else b"", method="PUT"
        )
        try:
            with urllib.request.urlopen(request, timeout=3):
                return True
        except Exception:  # noqa: BLE001 - Consul may still be starting
            time.sleep(1)
    return False


def run_manage(*args):
    return subprocess.call([sys.executable, "manage.py", *args])


def prepare_database():
    for attempt in range(1, 31):
        if run_manage("migrate", "--noinput") == 0:
            break
        print(f"database not ready (attempt {attempt}/30), retrying...", flush=True)
        time.sleep(2)
    else:
        sys.exit("database never became ready")
    if os.getenv("SEED_ON_START", "false").lower() == "true" and not os.path.exists(MARKER):
        run_manage("seed", *os.getenv("SEED_ARGS", "").split())
        open(MARKER, "w").close()


def prepare_metrics_dir(path=METRICS_DIR):
    """gunicorn runs several workers; they share their metrics through files in this folder (see common/metrics.py).
    The folder is emptied at every start so numbers from a previous run never leak in."""
    os.makedirs(path, exist_ok=True)
    for entry in os.listdir(path):
        os.remove(os.path.join(path, entry))
    os.environ["PROMETHEUS_MULTIPROC_DIR"] = path


def main():
    name = os.environ["SERVICE_NAME"]
    port = int(os.getenv("SERVICE_PORT", "8000"))
    role = os.getenv("ROLE", "web")
    prepare_database()

    if role == "worker":
        os.execvp(sys.executable, [sys.executable, "manage.py", "consume_events"])

    consul = os.getenv("CONSUL_HTTP_ADDR", "").rstrip("/")
    definition = service_definition(
        name, port, os.getenv("ADVERTISE_ADDRESS", socket.gethostname()), os.getenv("TRAEFIK_PREFIX", f"/{name}")
    )
    registered = False
    if consul:
        registered = consul_call(consul, "/v1/agent/service/register", definition)
        print(("registered in Consul as " + definition["ID"]) if registered else "Consul not reachable, continuing without it", flush=True)

    prepare_metrics_dir()
    server = subprocess.Popen([
        sys.executable, "-m", "gunicorn", "config.wsgi:application",
        "--bind", f"0.0.0.0:{port}", "--workers", os.getenv("GUNICORN_WORKERS", "2"),
        "--access-logfile", "-", "--timeout", "30",
    ])

    def stop(signum, _frame):
        if registered:
            consul_call(consul, f"/v1/agent/service/deregister/{definition['ID']}", attempts=2)
        server.send_signal(signal.SIGTERM)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    sys.exit(server.wait())


if __name__ == "__main__":
    main()

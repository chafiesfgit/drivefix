# infra - the platform around the services

Everything that is not business code: the gateway, the service registry, the message broker, the
databases and the recipe to run all six services together.

```
                 browser / frontend (5173)
                          |
                          v
                +-------------------+        asks which services are alive
                |  Traefik  :8080   |<------------------------------------+
                |   (gateway)       |                                     |
                +---------+---------+                              +------+------+
        /s1  /s2  /s3  /s4  /s5  /s6                               |  Consul     |
            |    |    |    |    |    |                              |  :8500      |
            v    v    v    v    v    v      register + health check|  (registry) |
          S1   S2   S3   S4   S5   S6 ----------------------------->+-------------+
          |    |    |    |    |    |
          v    v    v    v    v    v            events (async)
       identity parts mechanic towing payment notification ----> RabbitMQ :5672 ----> S6 worker
         _db    _db    _db     _db    _db      _db              (topic exchange drivefix.events)
                      one PostgreSQL server, one database per service
```

| Part | Product | Role | Where |
|---|---|---|---|
| API gateway | Traefik 3 | Single entry point. Routes `/sN/...` to service N and removes the prefix. Does not know the services: it reads them from Consul. | `traefik/traefik.yml` |
| Service registry | Consul | Every service registers itself with a health check (`GET /health`). A dead instance disappears from the routes. | started in `docker-compose.yml`, registration in `docker/entrypoint.py` |
| Message broker | RabbitMQ 3 | Carries events between services. Exchange `drivefix.events`. | `docker-compose.yml`, events in [`contract/EVENTS.md`](../contract/EVENTS.md) |
| Databases | PostgreSQL 16 | One server, **one database per service**; no service reads another's database. | `postgres/init-databases.sql` |
| Service image | Python 3.12 + gunicorn | One recipe for all six services. | `docker/Dockerfile`, `docker/entrypoint.py` |
| Distributed cache | Redis 7 | S2 keeps the answers of the public part search and part page for 60 s. Any change to a part, offer or review empties them, so a price is never stale. If Redis is down S2 answers from PostgreSQL (`X-Cache: BYPASS`). | `docker-compose.yml`, `services/s2-parts/parts/cache.py` |
| Metrics | Prometheus 2 | Every service answers `GET /metrics` (requests, errors, response time). Prometheus finds the services through Consul and reads them every 10 s. It also reads Traefik and RabbitMQ. | `prometheus/prometheus.yml`, `services/*/common/metrics.py` |
| Dashboards | Grafana 11 | One ready dashboard, `DriveFix - services overview`: instances up, requests, errors, response time, cache hits, queue size. | `grafana/` |

## Run everything with Docker

```powershell
docker compose -f infra/docker-compose.yml up --build
```

| URL | What |
|---|---|
| `http://localhost:8080/s1/api/v1/health` | S1 through the gateway (same for `/s2` to `/s6`) |
| `http://localhost:8081` | Traefik dashboard: the routes Consul gave it |
| `http://localhost:8500` | Consul: registered services and their health |
| `http://localhost:15672` | RabbitMQ management (user `drivefix`, password `drivefix`) |
| `http://localhost:3000` | Grafana, dashboard opens without login (admin password: `drivefix`) |
| `http://localhost:9090` | Prometheus: Status > Targets shows every service it reads |

**See the cache work:** `curl -i "http://localhost:8080/s2/api/v1/parts?q=brake"` twice. The first answer has `X-Cache: MISS`, the second `X-Cache: HIT`.
`/metrics` is refused when the request comes through the gateway (it carries `X-Forwarded-For`); only Prometheus reads it, directly.

Point the frontend at the gateway: copy `frontend-gateway.env.example` to `frontend/.env.local` and restart `npm run dev`.

Demo credentials in this folder (`drivefix` / `drivefix`) are for a local machine only. Change them before any shared deployment.

## Mix Docker and native services

Run only the infrastructure in Docker, and some services natively as before:

```powershell
docker compose -f infra/docker-compose.yml up consul traefik rabbitmq
cd services\s1-identity ; .\run.ps1                      # in another window
.\infra\register-native.ps1 -Services s1                 # tells Consul about it
```

A native service reads `RABBITMQ_URL` from its own `.env` (`amqp://drivefix:drivefix@localhost:5672/%2F`).

## One service per server

For the multi-server requirement see [`multi-server/README.md`](multi-server/README.md) (platform on one machine, each service on its own).

## What happens in a request

1. The frontend calls `http://localhost:8080/s3/api/v1/bookings`.
2. Traefik matches the rule `PathPrefix(/s3)` (created from the tags of the Consul entry `s3-mechanic`),
   strips `/s3`, and forwards `/api/v1/bookings` to a healthy S3 instance.
3. S3 checks the JWT itself (shared secret, no call to S1), saves the booking in `mechanic_db`, and after the
   commit publishes `booking.requested`.
4. RabbitMQ routes it to queue `s6.notifications`; the S6 worker creates the notification for the mechanic.

## What this does not do

* No TLS, no authentication on the dashboards, no secrets manager: this is a development and demo platform.
* Consul runs in `-dev` mode (single node, data lost on restart).
* The compose file was written and syntax-checked, but it needs Docker to be started; run the steps above on a machine with Docker.

# DriveFix - Technical Report (WAMS)

Dec 5, 2026 · Team: Ahmed Chafie Sifi, Mohamed Abdelhak, Abderzzak Lamari, Soumia Guerd, Aicha Loubar, Kenza Bentarzi

This report describes how DriveFix, a platform for spare parts, mechanic booking and SOS towing, is built as six microservices with a gateway, a service registry and a message broker.

## 1. Introduction

DriveFix lets a driver in Algeria buy spare parts, book a mechanic and call a tow truck from one account. This report covers the technical side for the WAMS course project, "Pipeline Microservices Complet" (UMBB, ING4, Semester 7).

What was built:

- **Six services**, one per business capability, on ports 4001 to 4006: identity (S1), parts and orders (S2), mechanic bookings (S3), towing (S4), payments (S5) and notifications (S6).
- **A React frontend** (port 5173) that talks to all six through one shared API contract.
- **Platform components**: Traefik as reverse proxy and load balancer, Consul as service registry, RabbitMQ as message broker, and one PostgreSQL database per service.
- **Packaging**: one Docker image for all services, a Compose file for a single machine, and a second set of Compose files for one service per machine.
- **Checks**: 188 automated tests across the services, a contract checker that validates each running service against its OpenAPI file, an end-to-end smoke test, and a proof collector for the multi-server deployment.

Section 9 lists what is not done or not yet verified, so the reader can tell the difference between what was run and what was only written.

## 2. Architecture

The browser never talks to a service directly: every request goes through the gateway, and each service keeps its own data.

```mermaid
flowchart TB
  FE[React frontend :5173] --> GW[Traefik gateway :8080]
  GW --> S1[S1 Identity 4001]
  GW --> S2[S2 Parts 4002]
  GW --> S3[S3 Mechanic 4003]
  GW --> S4[S4 Towing 4004]
  GW --> S5[S5 Payment 4005]
  GW --> S6[S6 Notify 4006]
  S1 & S2 & S3 & S4 & S5 & S6 --> PF[(Consul · RabbitMQ · PostgreSQL)]
```

- **Gateway (Traefik).** It listens on port 80 inside Docker, published on 8080, and routes by path prefix: `/s1` to S1, up to `/s6` to S6. The prefix is stripped before the request reaches the service. Routes are built from Consul tags, so adding a service, or a second copy of one, needs no change to Traefik. Its dashboard is on port 8081.
- **Registry (Consul).** At start-up each service registers with a health check on `GET /health` and deregisters on shutdown. An instance that stays unhealthy for one minute is removed, and Traefik stops sending traffic to it.
- **Broker (RabbitMQ).** One topic exchange, `drivefix.events`, carries the events of section 5. It is optional: with no broker address configured, services call each other over HTTP only.
- **Databases (PostgreSQL).** `identity_db`, `parts_db`, `mechanic_db`, `towing_db`, `payment_db` and `notification_db`. No service reads another service's tables; they call each other's APIs, authenticated with a shared service key.

## 3. Services

All six are Django services built from one Dockerfile; the same image starts any of them, and a second mode (`ROLE=worker`) runs the S6 event consumer.

| Service | Responsibility | Rules worth knowing |
| --- | --- | --- |
| S1 Identity (4001) | Accounts, one-time codes, login, roles, approvals | Sign-up with a random OTP, JWT login, password reset. Suppliers, mechanics and tow drivers stay pending until an admin approves them. |
| S2 Parts (4002) | Catalogue, supplier offers, orders, reviews | Stock is checked at checkout and reserved when the supplier confirms; a cancelled confirmed order returns its stock. |
| S3 Mechanic (4003) | Services, opening hours, slots, bookings | A slot is as long as the service. A row lock stops two drivers taking the same slot. Cancellation needs 2 hours of notice. |
| S4 Towing (4004) | Tow requests and dispatch | Status goes SEARCHING, ASSIGNED, EN_ROUTE, ARRIVED, COMPLETED. An offer lasts 30 seconds; after 3 failed offers the request becomes NO_DRIVER. |
| S5 Payment (4005) | Sandbox online payment and cash payment | One payment per order or tow (`refType`, `refId`), so a retry cannot charge twice. PENDING moves to PAID or FAILED; PAID can become REFUNDED. |
| S6 Notification (4006) | In-app notifications and a mock SMS log | Templates in Arabic, French and English. Reads events from the broker; the SMS log is at `/admin/sms-log`. |

Each service exposes `GET /health`, which Consul uses, and publishes its OpenAPI file under `contract/openapi/`.

## 4. API contract

The six services and the frontend agree on one contract, kept in the `contract/` folder:

- **One OpenAPI file per service**, plus shared seed data. This folder is the source of truth: code follows it, not the other way round.
- **Additive changes only.** A field or endpoint can be added; an existing one is never renamed or removed. Every change is written in `contract/CHANGELOG.md` (the latest entry is v1.2, which added the event description).
- **Typed frontend.** After a contract change, `npm run gen:api` in `frontend/` regenerates the TypeScript types, so a mismatch fails at build time.
- **Events are part of the contract.** `contract/EVENTS.md` lists the envelope and the 18 event types with the payload each producer really sends.
- **Contract checker.** `tools/contract-check` is a Node tool that calls a running service and compares its answers with the OpenAPI file. It passes for all six services; the same engine runs inside the frontend self-test.

This is what lets six people build six services separately and still have them fit together on demonstration day.

## 5. Asynchronous flow

When a booking is confirmed or a tow is assigned, the driver must be told, but the booking must not wait for the message to be sent. DriveFix uses RabbitMQ for this: the service publishes an event and moves on, and S6 turns it into a notification.

```mermaid
flowchart LR
  P[Producers S1 to S5] --> X[Exchange drivefix.events]
  X --> Q[Queue s6.notifications]
  Q --> W[S6 worker, manual ack]
  W --> N[Notification + mock SMS]
  Q -. failed .-> D[s6.notifications.dlq]
```

- **Envelope.** Every event is `{eventId, type, occurredAt, source, data}`. There are 18 types: `account.approved` and `account.rejected`; `order.placed`, `confirmed`, `shipped`, `delivered` and `cancelled`; `booking.requested`, `confirmed`, `rejected`, `cancelled` and `done`; `tow.assigned`, `arrived`, `completed` and `no_driver`; `payment.paid` and `failed`.
- **Producers.** S1, S2, S3, S4 and S5 publish to the topic exchange `drivefix.events`. S4 only publishes.
- **Consumer.** The S6 worker reads the durable queue `s6.notifications` and acknowledges each message by hand, after the notification is stored. A message it cannot process goes to the dead-letter queue `s6.notifications.dlq`, where it stays visible instead of being lost.
- **Idempotence.** The worker records each `eventId` in a `ProcessedEvent` table. A redelivered event is acknowledged and skipped, so a user never gets the same notification twice.
- **Fallback.** The broker is optional. If it is not configured or a publish fails, the producing service calls S6 over HTTP instead.
- **Why it matters.** If S6 is down, the booking, order or tow still succeeds, and the events wait in the queue until the worker returns.

## 6. Security

- **Tokens.** S1 issues a signed JWT (HS256) at login. Every other service checks the signature itself with the shared secret, so no request to S1 is needed per call and the other services keep working if S1 is slow.
- **Roles.** The token carries the user's role: driver, supplier, mechanic, tow driver, dispatcher or admin. Each endpoint states which roles may call it, and a service rejects any other role.
- **Approval.** Suppliers, mechanics and tow drivers cannot act until an admin approves the account; S1 then publishes `account.approved` or `account.rejected`.
- **One-time codes.** Every sign-up and reset code is random and is printed in the S1 console. A fixed test code is never set, so a code cannot be guessed from the repository.
- **Service to service.** Calls between services carry an `X-Service-Key` header. Services have no direct access to each other's databases.
- **Payments.** The amount is fixed by the server from the order or tow, never taken from the client. The payment is unique per (`refType`, `refId`), so a retry cannot charge twice.
- **Secrets.** The JWT secret, service key and database passwords come from environment variables. `.env` files and database files are never committed; only `.env.example` files are.

Not covered: HTTPS between the browser and the gateway, and rate limiting. Both would be added at Traefik in production (section 9).

## 7. Deployment

**One image, many roles.** `infra/docker/Dockerfile` builds a single image for all six services. Its entry script waits for the database and migrates (with retries), loads the seed data once, registers the service in Consul, then starts gunicorn, or the event consumer when `ROLE=worker`. On shutdown it deregisters from Consul.

**On one machine** (development and first demo). From the repository root:

```
docker compose -f infra/docker-compose.yml up --build
```

This starts 14 containers: Traefik, Consul, RabbitMQ, PostgreSQL, Redis, Prometheus, Grafana, S1 to S6 and the S6 worker. Services publish no host ports; only Traefik (8080, dashboard 8081), Consul (8500), RabbitMQ (5672, management 15672), Prometheus (9090) and Grafana (3000) are reachable. The frontend runs separately with `npm run dev` after copying `infra/frontend-gateway.env.example` to `frontend/.env.local`, which points every service URL at the gateway (`http://localhost:8080/sN/api/v1`).

**On several machines** (the WAMS requirement). The files in `infra/multi-server/` split the stack in two:

| Machine | Runs | Compose file |
| --- | --- | --- |
| Platform machine (the leader's PC, which also runs S1) | Consul, Traefik, RabbitMQ, PostgreSQL, Redis, Prometheus, Grafana | `platform.yml` |
| One machine per service | That service (S6 also runs its worker) | `services.yml` |

Each machine has a `.env` copied from `.env.example` with `HOST_IP` (its own address), `PLATFORM_IP` and the `S1_HOST` to `S6_HOST` addresses, plus the shared secrets. A service registers in Consul with `ADVERTISE_ADDRESS` set to its own address, so Traefik reaches it across the network. Load balancing is shown by starting a second copy of any service on another machine: Consul lists both and Traefik alternates between them.

S2 reaches Redis through `REDIS_URL` (the platform machine, port 6379). Prometheus asks Consul where each service runs, so it finds services on any machine without extra configuration.

`infra/multi-server/README.md` gives the exact commands per machine.

### 7.1 Redis catalogue cache (S2)

**Why.** `GET /api/v1/parts` (search) and `GET /api/v1/parts/<id>` (part page) are public and read far more often than they change, and each one runs several database queries. They are the natural place for a distributed cache: every copy of S2, on any machine, shares the same Redis.

**How.** The JSON answer is kept for 60 seconds under a key that includes a version number and the full URL. Any save or delete of a part, offer or review raises the version, so older answers become unreachable at once and a stale price is never served. If Redis is down, S2 answers from PostgreSQL. Code: `services/s2-parts/parts/cache.py` and `signals.py`; tests: `CatalogueCacheTests`.

**How to see it.** Call the search twice and read the response header:

```
curl -i "http://localhost:8080/s2/api/v1/parts?q=brake"   # X-Cache: MISS
curl -i "http://localhost:8080/s2/api/v1/parts?q=brake"   # X-Cache: HIT
```

`BYPASS` means Redis could not be reached.

### 7.2 Metrics with Prometheus and Grafana

**Why.** Without metrics, "the system works" is a claim. With them, the team can show how many requests each service handles, how many fail and how long they take, across all machines.

**How.** Every service answers `GET /metrics` (request count, errors and response time per route; safe across gunicorn workers: `services/*/common/metrics.py`). The route is refused when the request comes through the gateway (it carries `X-Forwarded-For`). Prometheus reads each service every 10 seconds, plus Traefik and RabbitMQ (`infra/prometheus/prometheus.yml`). Grafana opens a provisioned dashboard, `DriveFix - services overview`: instances up, requests, errors, response time, cache hits and queue size (`infra/grafana/`).

**How to see it.** Prometheus at `http://localhost:9090` (Status, then Targets: every service should be UP) and Grafana at `http://localhost:3000` (admin password `drivefix`; the dashboard is the home page). Click around the frontend first so the graphs have data. Screenshots taken on the real run go in `docs/wams/evidence/`.

## 8. Tests and verification

| Check | What it proves | Result |
| --- | --- | --- |
| Service unit and API tests | Business rules inside each service: stock, slot overlap, cancel window, dispatch, payment states, event publishing | 188 tests across the six services, all passing (including metrics and cache tests) |
| Entry script tests (`infra/docker/test_entrypoint.py`) | Migrate with retry, register in Consul, deregister on stop | 4 tests passing |
| Contract checker (`tools/contract-check`) | A running service answers as its OpenAPI file says | Passes for all six services |
| Smoke test (`tools/smoke/smoke.py`, option `--gateway`) | A real journey across services, directly or through Traefik | ALL CHECKS PASSED on a local run of S1, S2, S3 and S6 |
| Proof collector (`tools/proof/multi_server_proof.py`) | Asks Consul and the gateway which machine each service runs on and counts the distinct machines | 2 tests passing; the real result needs the multi-machine run |

**Verified on the team's own machine with Docker (before Redis, Prometheus and Grafana were added).** All 11 containers started, S1, S2, S3, S5 and S6 showed healthy in Consul, and S4 was fixed after the first run (its image lacked a PostgreSQL driver). A booking then produced a notification through RabbitMQ, and the queue was visible in the management page.

**Not yet verified.** The three containers added later (Redis, Prometheus, Grafana) have passed unit tests and a native check (two gunicorn workers with a real Redis: MISS then HIT, metrics aggregated, gateway request refused) but have not yet run as containers. The multi-machine files have not been run on several computers. That run, with the proof collector's output saved, is the evidence for the multi-server part of the marking scheme.

## 9. Limits and future work

Known limits, stated as they are:

- **Multi-machine run pending.** The stack has run on one machine only. The multi-server files and the proof collector are written and unit tested but have not yet run across several computers.
- **No circuit breaker.** If a service a caller depends on is down, the call fails or times out; there is no automatic back-off or cached answer.
- **Failed payment does not cancel the order.** A payment that ends FAILED is recorded, but the order is not cancelled automatically.
- **No HTTPS and no rate limiting.** Traffic between the browser and Traefik is plain HTTP. TLS and rate limits would be added at the gateway.
- **Single instances of the platform.** One RabbitMQ, one Consul and one PostgreSQL server, with no replication or failover.
- **Simulated parts of the demo.** Tow trucks are simulated, SMS messages go to a log instead of an operator, and online payment is a sandbox.
- **Optional extras not built.** Database replication and ELK logging, which the project sheet lists only as examples. Redis cache, Prometheus and Grafana are built.

Next steps, in order: run on the real machines and keep the proof output; add the payment-failed rule; add TLS at Traefik; run the Redis, Prometheus and Grafana containers once and keep screenshots of the dashboard.

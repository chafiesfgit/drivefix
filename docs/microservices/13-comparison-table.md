# Part 13 - Course versus DriveFix

Honest status of every course topic. **Done** = implemented and tested. **Partial** = works with a stated limit. **Not done** = left out on purpose.

| Topic | Status | What exists | Limit or next step |
|---|---|---|---|
| Services split by business capability | Done | S1 to S6, one folder, one port, one owner each | - |
| Database per service | Done | Six databases (PostgreSQL) or one SQLite file each; no cross-reads | Needs `DATABASE_URL` per service in production |
| Shared API contract | Done | `contract/openapi`, additive-only rule, changelog, checker passes for all six | - |
| Synchronous calls with timeout | Done | S3->S1, S2->S1/S5, S5->S2/S4, S1->S6, 2-3 s timeouts | No circuit breaker |
| Asynchronous events | Done | Exchange `drivefix.events`, 18 event types, `contract/EVENTS.md` | Only S6 consumes today |
| Message broker (RabbitMQ) | Done | Durable queue, manual ack, dead-letter queue, reconnect | Tested with the publish layer mocked; a live broker run needs RabbitMQ |
| Idempotent consumer | Done | `ProcessedEvent` unique `eventId` | - |
| Publish after commit | Done | S2, S3 use `transaction.on_commit` | S1, S4, S5 publish from their existing hooks |
| Fallback when the broker is off | Done | `RABBITMQ_URL` empty = HTTP as before; publish failure = HTTP fallback | S4 has none (it never called S6) |
| API gateway (Traefik) | Partial | Config and Consul provider, route tags generated and unit-tested | Not started here (no Docker daemon); first run needs `docker compose up` |
| Service registry (Consul) | Partial | Entrypoint registers/deregisters with health check and tags | Same; no client-side discovery (peer URLs are settings) |
| Containers and Compose | Partial | One Dockerfile, 14-container compose file, YAML validated | Images not built here |
| Several servers | Partial | Documented: same images, different addresses via environment | Not exercised on two machines |
| Local JWT verification | Done | Shared secret, no call to S1 per request | HS256; RS256 would be safer |
| Service-to-service key | Done | `X-Service-Key` on internal endpoints | Same key everywhere |
| Saga | Partial | Order+payment (orchestration), booking (local transaction + events), towing (choreography) | No automatic compensation for a `FAILED` payment |
| Resilience | Partial | Timeouts, best effort, fallbacks, DLQ, health checks | No retry job, no circuit breaker |
| Testing | Done | 188 service tests, contract checker on all six, end-to-end smoke test | Smoke test needs services running |
| Observability | Partial | Logs, health, Traefik/Consul/RabbitMQ dashboards, `/metrics` on every service, Prometheus + Grafana dashboard | No central logging (ELK), no tracing |
| Security hardening | Not done | - | No TLS, no rate limit, open dashboards (local use only) |

Where the course asks for more than the project needs (Kubernetes, service mesh, distributed tracing), the answer is: not at this size.

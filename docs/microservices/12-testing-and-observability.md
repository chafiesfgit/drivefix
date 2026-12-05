# Part 12 - Testing and observability

## Testing levels

| Level | What | In DriveFix |
|---|---|---|
| Unit / service tests | One service with its own database, other services mocked | `manage.py test` in each service: S1 63, S2 29, S3 29, S4 18, S5 26, S6 23 (188 in all) |
| Contract tests | Does a running service match the OpenAPI file? | `tools/contract-check` (`.\check.ps1 -Service s3`) |
| End-to-end | Real services together | `tools/smoke` (needs all services running) |

Events are tested by capturing what `publish` receives, and by feeding S6 an envelope twice to prove idempotency.

## Observability

* **Logs**: each service prints what happens; in Docker `docker compose logs -f s3-mechanic`. Access logs from gunicorn and Traefik show every request.
* **Health**: `GET /health` and the Consul UI.
* **Dashboards**: Traefik (`:8081`) shows routes and errors; RabbitMQ (`:15672`) shows queue depth: a growing `s6.notifications` means the worker is down or slow, a non-empty `.dlq` means bad messages.
* **Metrics**: every service answers `/metrics`; Prometheus (`:9090`) collects them and Grafana (`:3000`) shows the `DriveFix - services overview` dashboard. See [part 15](15-cache-and-monitoring.md).
* **Correlation**: an event carries `eventId` and `source`, which you can search for across logs. A request-id header across services is a good next step.

## A short debugging routine

1. Does `GET /health` answer? (Consul UI)
2. Does the route exist? (Traefik dashboard)
3. Did the event leave? (RabbitMQ exchange rates)
4. Is the queue draining? (queue length)
5. Is it in the DLQ? (read the message and fix the cause)

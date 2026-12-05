# Part 15 - Cache and monitoring

Two tools that the project sheet draws in its architecture figure: a **distributed cache** (Redis) and **monitoring** (Prometheus and Grafana).

## Cache

A **cache** keeps the answer to a question so the next identical question is answered without repeating the work. It is **distributed** when several copies of a service share one cache (here Redis), so a copy on another machine benefits from what the first one stored.

Two rules decide whether something belongs in a cache: it is read far more than it changes, and a slightly old answer is acceptable. The hard part is the second one: **invalidation**, emptying the cache when the data changes.

### In DriveFix

S2 caches the public part search and part page for 60 seconds. Each key carries a version number. Saving or deleting a part, offer or review raises the number, so older keys are never read again. If Redis is down, S2 answers from PostgreSQL. The answer header `X-Cache` says what happened: `MISS`, `HIT` or `BYPASS`.

Files: `services/s2-parts/parts/cache.py`, `signals.py`, `services/s2-parts/config/settings.py` (`CACHES`).

## Monitoring

**Logs** tell you what happened. **Metrics** are numbers sampled over time (requests per second, errors, response time) that tell you how the system is doing. **Prometheus** pulls metrics from every service at a fixed interval and stores them; **Grafana** draws them as dashboards.

Pull means each service only has to answer `GET /metrics` with plain text. Prometheus asks the **registry** (Consul) which services exist, so a new service or a copy on another machine is found without editing a config file.

### In DriveFix

- Every service has `common/metrics.py`: a small middleware counting requests, errors and response time per route. It uses one shared folder so the numbers add up across gunicorn workers.
- `/metrics` is refused when the request comes through Traefik (it carries `X-Forwarded-For`), so it is not public.
- `infra/prometheus/prometheus.yml` reads the six services (through Consul), Traefik and RabbitMQ every 10 seconds.
- `infra/grafana/` provisions the data source and the dashboard `DriveFix - services overview`.

## Try it

```powershell
docker compose -f infra/docker-compose.yml up --build
```

| Open | You see |
|---|---|
| `http://localhost:9090` then Status, Targets | Every service UP |
| `http://localhost:3000` | The dashboard (admin password `drivefix`) |
| `curl -i "http://localhost:8080/s2/api/v1/parts?q=brake"` twice | `X-Cache: MISS`, then `HIT` |

## In DriveFix: honest limits

Unit tests and a native check (two gunicorn workers, a real Redis) pass. The three containers had not run in Docker when this was written. Distributed tracing, central logging (ELK) and alert rules are not built.

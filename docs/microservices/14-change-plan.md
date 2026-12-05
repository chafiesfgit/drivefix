# Part 14 - What changed in the repository

Branch: `feature/microservices-architecture`, started from `main`. Twenty-four commits, each one a reviewable step.

| # | Commit | What it adds |
|---|---|---|
| 1 | `chore(infra): add Docker ignore rules and the per-service database script` | `.dockerignore`, `infra/postgres/` |
| 2 | `feat(infra): add the Traefik gateway configuration` | `infra/traefik/` |
| 3 | `feat(infra): add the service image and the Consul registration entrypoint` | `infra/docker/` with its unit test |
| 4 | `feat(infra): add the Docker Compose stack` | `infra/docker-compose.yml` |
| 5 | `docs(infra): document the platform and add gateway helpers` | `infra/README.md`, native registration script, frontend gateway env example |
| 6 | `docs(contract): add the event catalogue and contract v1.2` | `contract/EVENTS.md`, changelog, `RABBITMQ_URL` |
| 7 | `refactor(s2-parts): remove the placeholder implementation` | Old stub that did not follow the contract |
| 8 | `feat(s2-parts): add configuration, shared helpers, models and seed` | `config/`, `common/`, models, migration, seed |
| 9 | `feat(s2-parts): add catalogue, orders, payments and reviews` | endpoints, order rules, tests, README |
| 10 | `feat(s3-mechanic): add configuration, models, slot rules and seed` | `config/`, `common/`, models, `slots.py`, migration |
| 11 | `feat(s3-mechanic): add garage, booking and review endpoints` | views, events, tests, README |
| 12 | `feat(s6-notification): add configuration, models, templates and seed` | `config/`, `common/`, models, default templates, migration |
| 13 | `feat(s6-notification): add the notification and SMS endpoints` | views, services, tests |
| 14 | `feat(s6-notification): consume domain events from RabbitMQ` | `events.py`, `consume_events`, README |
| 15 | `feat(s1-identity): publish account events` | `common/events.py`, `accounts/notify.py`, tests |
| 16 | `feat(s4-towing): publish tow events` | `common/events.py`, `towing/services.py`, tests |
| 17 | `feat(s5-payment): publish payment events` | `common/events.py`, `common/notify.py`, tests |
| 18 | `docs(microservices): add the course foundation, parts 0 to 6 and glossary` | this folder, first half |
| 19 | `docs(microservices): add the broker, consistency, security, resilience and deployment parts` | this folder, second half |
| 20 | `docs: add folder READMEs, smoke test and run-all script` | `tools/smoke`, `services/start-all.ps1`, READMEs, root README |
| 21 | `feat: Prometheus /metrics on all six services` | `services/*/common/metrics.py` and its test |
| 22 | `feat(s2): Redis catalogue cache` | `services/s2-parts/parts/cache.py`, `signals.py`, tests |
| 23 | `feat(infra): Redis, Prometheus and Grafana` | `infra/prometheus/`, `infra/grafana/`, compose files |
| 24 | `docs: reorganise the documentation and add the WAMS deliverables` | `docs/wams/`, course part 15, indexes |

## Behaviour that did not change

* The frontend: no source file changed, mocks still work, direct ports still work.
* HTTP contract: no endpoint was renamed or removed (v1.1 calls all still work).
* OTP codes stay random and are printed in the S1 window.
* With `RABBITMQ_URL` empty every service behaves as before.

## How to verify

```powershell
# unit tests, in each service folder
.\.venv\Scripts\python.exe manage.py test
# contract
cd tools\contract-check ; .\check.ps1 -Service s3
# whole system, services running
.\tools\smoke\smoke.ps1
# containers
docker compose -f infra/docker-compose.yml up --build
```

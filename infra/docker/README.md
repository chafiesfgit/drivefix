# infra/docker

| File | Purpose |
|---|---|
| `Dockerfile` | Builds any service: `docker build -f infra/docker/Dockerfile --build-arg SERVICE=s2-parts .` (context = repository root, because the seed data lives in `contract/seed`). |
| `entrypoint.py` | Container start-up: migrate, seed once, register in Consul, run gunicorn (or the S6 worker), deregister on stop. |
| `test_entrypoint.py` | Checks the Consul registration (id, health check, Traefik tags). `python -m unittest infra/docker/test_entrypoint.py` |

Environment read by `entrypoint.py`: `SERVICE_NAME`, `SERVICE_PORT`, `TRAEFIK_PREFIX`, `CONSUL_HTTP_ADDR`,
`ADVERTISE_ADDRESS`, `SEED_ON_START`, `SEED_ARGS`, `ROLE` (`web` or `worker`), `GUNICORN_WORKERS`.

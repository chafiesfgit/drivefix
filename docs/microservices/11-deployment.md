# Part 11 - Deployment: containers and several servers

## Container

A **container** packages a program with everything it needs (Python, libraries) so it runs the same on any machine. An **image** is the recipe's result;
a container is a running copy. **Docker** builds and runs them. **Docker Compose** describes several containers in one file and starts them together.

## The DriveFix stack

`infra/docker-compose.yml` defines 14 containers:

| Group | Containers |
|---|---|
| Platform | `traefik`, `consul`, `rabbitmq`, `postgres`, `redis` |
| Monitoring | `prometheus`, `grafana` |
| Services | `s1-identity` ... `s6-notification` |
| Worker | `s6-worker` (same image as S6, runs the event consumer) |

One `Dockerfile` builds all six services; `SERVICE` picks the folder. `entrypoint.py` then migrates the database, seeds it once, registers in Consul and starts gunicorn.

**gunicorn** is a production-grade Python web server; `runserver` is only for development.

## Start-up order

`depends_on` with health checks makes services wait for PostgreSQL and RabbitMQ. The entrypoint also retries `migrate` for up to a minute.

## Several servers

The same images can run on different machines. What changes is configuration only:

1. Run Consul, Traefik, RabbitMQ and PostgreSQL on one machine (or use managed ones).
2. On each other machine run the service containers with `CONSUL_HTTP_ADDR`, `RABBITMQ_URL`, `DATABASE_URL` pointing to that machine and `ADVERTISE_ADDRESS` set to the machine's own address.
3. Services register with that address; Traefik routes to them wherever they are.

To scale S3 you start a second S3 container: both register under the same name and Traefik balances between them.

## Configuration from the environment

Nothing is hard-coded: ports, secrets, database URLs and peer URLs are environment variables (the 12-factor idea). `.env` files stay out of git; `.env.example` shows the names.

## Honest limits

The compose file and Dockerfile were validated for syntax (`yaml` parsing, entrypoint unit test), but the images were not built in the environment where this was written (no Docker daemon). First run: `docker compose -f infra/docker-compose.yml up --build` and watch the logs.

## In DriveFix

`infra/` (see [`infra/README.md`](../../infra/README.md)). Local development without Docker still works: `run.ps1` in each service, `frontend/start-demo.ps1`.

# Part 5 - API gateway

## The problem

Six services mean six addresses (`:4001` ... `:4006`). Giving all of them to the frontend means: six URLs to configure, CORS to set in six places,
no single place to add rate limiting or logging, and every service port exposed to the internet.

## The gateway

A **gateway** is one server in front of all services. The client only knows the gateway; the gateway forwards each request to the right service.
Also called a **reverse proxy** (a proxy sits on the server side, as opposed to a normal proxy on the client side).

What a gateway can do:

| Job | Meaning |
|---|---|
| Routing | `/s3/...` goes to S3 |
| Load balancing | Several instances of S3? Spread the requests |
| Single entry point | One host, one port, one TLS certificate |
| Cross-cutting rules | Logging, rate limit, CORS, authentication checks |

What it must **not** do: business logic. The gateway does not know what a booking is.

## Traefik

Traefik is a gateway that **builds its routes automatically** from a source of truth (a *provider*). In DriveFix the provider is Consul (Part 6):
a service registers itself with tags such as

```
traefik.http.routers.s3-mechanic.rule=PathPrefix(`/s3`)
traefik.http.middlewares.s3-mechanic-strip.stripprefix.prefixes=/s3
```

* **Router**: a rule that matches a request (here: path starts with `/s3`).
* **Middleware**: a step applied before forwarding (here: remove `/s3`).
* **Entry point**: the port Traefik listens on (`:80` inside the container, `:8080` on your machine).

Result: the frontend calls `http://localhost:8080/s3/api/v1/bookings`, S3 receives `/api/v1/bookings`.

## Gateway and authentication

Traefik forwards the `Authorization` header untouched. Each service verifies the JWT itself (Part 9), so a request that bypasses the gateway is still checked.

## In DriveFix

* `infra/traefik/traefik.yml` (static config), tags built in `infra/docker/entrypoint.py` (`service_definition`).
* Frontend: copy `infra/frontend-gateway.env.example` to `frontend/.env.local`. Without it the frontend keeps calling ports 4001 to 4006 directly; nothing breaks.
* Dashboard: `http://localhost:8081` shows the live routes.

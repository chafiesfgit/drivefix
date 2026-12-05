# infra/multi-server - one service per server

The project requirement: **each microservice runs on a distinct server**. A "server" can be a separate PC on the same
network, a virtual machine, or a cloud machine. Docker is the only thing each one needs.

```
 Server 1  PLATFORM        Server 2   Server 3   Server 4   Server 5   Server 6   Server 7
 Consul  Traefik           S1         S2         S3         S4         S5         S6 (+ worker)
 RabbitMQ  PostgreSQL      :4001      :4002      :4003      :4004      :4005      :4006
      ^        ^              |          |          |          |          |          |
      |        +--- databases-+----------+----------+----------+----------+----------+
      +---- register + health check, events --------------------------------------------+
 Browser/frontend ---> Traefik :8080 on server 1 ---> routes /s1 ... /s6 to the right server
```

Seven machines is the full picture; you can group (for example S1+S2 on one) when you have fewer. The rule that matters
for the proof: **no machine runs everything**, and the gateway still reaches every service.

## Steps

1. **Every machine:** install Docker, clone the repository, copy `infra/multi-server/.env.example` to `infra/multi-server/.env`.
   Fill it in: the same values everywhere, except `HOST_IP` (that machine's own address). Open the ports in the firewall
   (4001-4006, and on server 1: 8080, 8081, 8500, 5672, 15672, 5432, 6379, 9090, 3000).
2. **Server 1, platform:**
   ```
   docker compose -f infra/multi-server/platform.yml --env-file infra/multi-server/.env up -d
   ```
3. **Each other server, its service** (name it; the image is built from the clone):
   ```
   docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env up -d --build s3-mechanic
   ```
   On the S6 server also start the worker: `... up -d --build s6-notification s6-worker`.
4. **Check from any machine:**
   ```
   python tools/proof/multi_server_proof.py --consul http://PLATFORM_IP:8500 --gateway http://PLATFORM_IP:8080 --out proof.md
   ```
   It prints each service, the machine it runs on, its health, and the number of distinct machines.
5. **Frontend:** `infra/frontend-gateway.env.example` with `localhost` replaced by `PLATFORM_IP`.

## Load balancing proof

Start a second copy of one service on another machine (same command, another `HOST_IP`). Consul then lists two instances
and Traefik alternates between them. Stop one: the checker shows `1/2` healthy and the service keeps answering.

## Redis, Prometheus and Grafana

They run on the platform machine. S2 reads `REDIS_URL` (`PLATFORM_IP:6379`). Prometheus asks Consul where every service runs, so
each machine only needs its service port open: Prometheus reads `HOST_IP:400N/metrics`. Grafana: `http://PLATFORM_IP:3000`.

## What you must have

Docker on each machine, machines that can reach each other, and the ports open. Without real extra machines the
single-machine stack (`infra/docker-compose.yml`) shows the same architecture, but it is not proof of multi-server.

## Limits

Written and syntax-checked, not run on several machines yet. Consul runs in development mode (one node, no TLS).

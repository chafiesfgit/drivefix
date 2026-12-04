# Part 6 - Service registry and discovery

## The problem

The gateway must know where S3 is. Writing `http://10.0.0.7:4003` in a file works until S3 moves, restarts on another machine, or you run
three copies. Addresses change; names do not.

## Registry

A **service registry** is a small database of "which services exist, where, and are they healthy". Services **register** when they start and
**deregister** when they stop. Others **discover** them by asking the registry for a name.

## Consul

Consul is the registry used here. A registration says:

```
Name: s3-mechanic      Address: 10.0.0.7     Port: 4003
Tags: traefik.http.routers....                   <- route description for the gateway
Check: GET http://10.0.0.7:4003/health every 10 s
```

### Health check

Consul calls `/health` regularly. If the answer is not `200`, the instance is marked *critical* and Traefik stops sending traffic to it.
`DeregisterCriticalServiceAfter: 1m` removes an instance that stays dead. This is what makes a crash invisible to users when a second instance exists.

### Client-side vs server-side discovery

* **Server-side** (what DriveFix does for browser traffic): the client calls the gateway, the gateway asks Consul.
* **Client-side**: the calling service asks Consul itself and picks an instance. DriveFix keeps service-to-service URLs as settings (`S1_URL`, ...); inside Docker they are the service names (`http://s1-identity:4001/api/v1`), which Docker's own DNS resolves. Moving them to Consul DNS is a possible next step.

## In DriveFix

* `infra/docker/entrypoint.py`: registers on start, deregisters on SIGTERM (so the gateway stops routing before the process dies).
* `infra/register-native.ps1`: registers a service you run on your PC with `run.ps1`.
* UI: `http://localhost:8500` lists registered services and their checks.
* Every service exposes `GET /health` (and S1/S4 also `/api/v1/health`).

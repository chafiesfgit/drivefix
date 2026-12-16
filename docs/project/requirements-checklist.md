# WAMS project requirements checklist

Source: the course project sheet "Pipeline Microservices Complet" (UMBB, ING4, WAMS). Status: **Done**, **Partial**, **To do**.
"Evidence" says where to look and what to show.

## 1. Context and objectives

| Requirement | Status | Evidence / what is left |
|---|---|---|
| Project descriptor document: context, business needs, target users, functional and technical constraints, justification | Done | `docs/wams/01-project-descriptor.md` |
| A specific problem, different from other groups, validated by the teacher | To do | DriveFix: ask the teacher to confirm before the demo |
| Group of 4 to 5 students | Team | - |

## 2. Minimum technical constraints

| # | Requirement | Status | Evidence | Left |
|---|---|---|---|---|
| 2.1 | REST business application with CRUD and business endpoints | Done | S2 `/orders`, S3 `/bookings`, S4 `/tow-requests`; OpenAPI in `contract/openapi/` | - |
| 2.2 | Dedicated auth service, tokens, roles and permissions | Done | S1 (JWT, roles, admin approval), `docs/microservices/09-security.md` | - |
| 2.3 | Web UI that consumes the API and handles authentication | Done | `frontend/` | - |
| 2.4 | Message queue (RabbitMQ) for at least one flow | Done in code | 18 event types, S6 consumer, `contract/EVENTS.md` | Live run on RabbitMQ |
| 2.5 | Service registry (Consul) | Done in config | `infra/docker/entrypoint.py`, compose | Live run, screenshot of the Consul UI |
| 2.6 | Reverse proxy and load balancer (Traefik) | Done in config | `infra/traefik/`, route tags | Live run; load balancing needs 2 copies of a service (`--scale`) |
| 2.7 | Each microservice on a distinct server | Prepared | `infra/multi-server/`, `tools/proof/` | Run on real machines |

## 3. Main flows

| Flow in the sheet | Status | Where |
|---|---|---|
| User signs in on the UI, gets a token from the auth service | Done | S1 `POST /auth/login` |
| The API validates the token locally or via the auth service | Done (locally) | Shared `JWT_SECRET`, `common/auth.py` in each service |
| Heavy or slow tasks go through RabbitMQ | Done | Notifications as events |
| Registry plus reverse proxy give dynamic routing | Done in config | Consul tags to Traefik routes |

## 4. Deliverables

| Deliverable | Status | Note |
|---|---|---|
| Complete Git repository | Done | https://github.com/chafiesfgit/drivefix |
| Technical report (PDF) | Partial | Written: `docs/wams/02-technical-report.md`. Left: export it to PDF |
| Presentation and live demo | Partial | Slides ready (PDF and PowerPoint): `docs/wams/03-presentation/`. Left: the live demo |
| Proof of multi-server deployment | Prepared | Steps, collector and interactive proof page (`docs/wams/04-multi-server-proof/`) ready. Left: the real run on several machines |

## 5. Deployment guide in the sheet

| Step | Where |
|---|---|
| Prepare the servers | `infra/multi-server/README.md` step 1 |
| Start broker and registry | `platform.yml` (step 2) |
| Deploy the microservices | `services.yml` (step 3) |
| Configure the reverse proxy | `infra/traefik/traefik.yml`, route tags in `infra/docker/entrypoint.py` |
| Test asynchronous communication | Publish an event, watch queue `s6.notifications` in RabbitMQ and the notification in S6; `tools/smoke` |

## 6. Marks and where the work shows

| Criterion | Weight | Main evidence |
|---|---|---|
| Design | 25% | Descriptor, `docs/microservices/` (architecture, boundaries, events), diagrams |
| Implementation | 30% | `services/`, 188 tests, contract check on all six |
| Multi-server deployment | 20% | `infra/multi-server/`, proof report and screenshots |
| Asynchronous and security | 15% | `contract/EVENTS.md`, consumer with dead letters and idempotency, JWT, service key |
| Presentation and documentation | 10% | READMEs, report, slides |

## Figure 1 extras (not in the minimum list)

API gateway, registry, service layer, queue and its management UI: **covered**. Authorization server: covered by S1.
Load balancer: Traefik. Distributed cache: **covered** (Redis, S2 catalogue). Metrics: **covered** (Prometheus scrapes every
service through Consul; Grafana dashboard `DriveFix - services overview`). Not covered and optional: database replication,
Logstash, Elasticsearch and Kibana. They are drawn as an example architecture, the minimum list above does not ask for them.

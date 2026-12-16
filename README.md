# DriveFix

> **Teammate? Read [`START_HERE.md`](START_HERE.md) first.** It says who does what, what to install, the exact
> commands to run your service on your own PC on project day, the rules and what to do when something fails.

Spare-parts marketplace, mechanic booking and SOS towing for Algeria, in one web platform.
Graduation project. The web app supports six roles (driver, parts supplier,
mechanic, tow driver, dispatcher, admin) in Arabic (RTL), French and English.

| Part | Status |
| --- | --- |
| Web frontend (`frontend/`) | Done. Each service can be the real one or a browser mock, switched in `frontend/.env` |
| Backend services S1 to S6 (`services/`) | Done: 188 tests, each checked against the contract |
| Platform (`infra/`) | Gateway (Traefik), registry (Consul), broker (RabbitMQ), one PostgreSQL database per service, Redis cache, Prometheus and Grafana, Docker Compose |
| API contract (`contract/`) | v1.2 (HTTP in `openapi/`, events in `EVENTS.md`), the single source of truth |
| WAMS deliverables (`docs/wams/`) | Descriptor, technical report, presentation and multi-server proof page for the WAMS course project |
| Course (`docs/microservices/`) | Microservices explained from zero, with DriveFix examples |

---

## How it fits together

```
                       Browser: frontend (React, port 5173)
                                     |
        +------------+------------+--+---------+------------+------------+
        |            |            |            |            |            |
   S1 Identity   S2 Parts    S3 Mechanic   S4 Towing   S5 Payment   S6 Notification
      :4001        :4002        :4003        :4004        :4005        :4006
        |
        +-- issues the JWT; every other service checks it with the shared JWT_SECRET
```

The browser can call each port directly (default) or one gateway (Traefik, `:8080`, routes `/s1` ... `/s6`).
Services announce facts (a booking was confirmed, a payment succeeded) as events on RabbitMQ; S6 turns them into
notifications. The broker is optional: with `RABBITMQ_URL` empty everything works over HTTP as before.
Details: [`infra/README.md`](infra/README.md), [`contract/EVENTS.md`](contract/EVENTS.md).

- Each service is independent: it has its own database, its own port and its own folder in `services/`.
- All services follow **one contract** (`contract/openapi/*.yaml`): same URLs, JSON shapes, error format,
  roles and demo data. If your service follows the contract, the frontend works with it.
- Until a service is ready, the frontend uses a **mock** of it (fake data in the browser), switched per
  service in `frontend/.env`.

## Repository layout

```
.
├── contract/              API contract v1.2: OpenAPI per service, EVENTS.md, shared seed data, .env.example, CHANGELOG
├── frontend/              React + Vite + TypeScript web app (all six roles, ar/fr/en)
├── services/              Backend microservices, one folder per service (Django)
│   ├── s1-identity/       S1 Identity: accounts, OTP, login (JWT), admin approvals
│   ├── s2-parts/          S2 Parts: catalogue, supplier offers, orders, reviews
│   ├── s3-mechanic/       S3 Mechanic: garages, services, slots, bookings, reviews
│   ├── s4-towing/         S4 Towing: tow requests, offers, tracking, dispatch
│   ├── s5-payment/        S5 Payment: payments and refunds (sandbox)
│   └── s6-notification/   S6 Notification: notifications, SMS log, templates, event consumer
├── infra/                 Traefik gateway, Consul registry, RabbitMQ, PostgreSQL, Redis, Prometheus, Grafana, Docker Compose
├── tools/
│   ├── contract-check/    Tells you whether your service matches the contract (run it before a PR)
│   ├── smoke/             End-to-end check of the running services (and of the gateway)
│   └── proof/             Collects the proof of which machine runs each service
├── docs/
│   ├── wams/              WAMS project: descriptor, report, presentation, multi-server proof, evidence
│   ├── microservices/     Course: microservices from zero, applied to DriveFix (parts 0 to 15 + glossary)
│   ├── INTEGRATION.md     How to connect your service to the frontend (start here, teammates)
│   └── specs/             Business rules: backend spec per service (.docx)
├── START_HERE.md          Team guide: roles, install, project-day steps, rules (read first)
├── CONTRIBUTING.md        Git workflow for the team (branches, commits, pull requests)
└── README.md              This file
```

## Quick start (Windows, PowerShell)

Prerequisites: [Git](https://git-scm.com/download/win), [Node.js 22+](https://nodejs.org) and
[Python 3.12](https://www.python.org/downloads/release/python-3129/) (not 3.14).

```powershell
git clone <repository URL> drivefix
cd drivefix

# once: S1 Identity (virtual env, packages, database, demo data, tests)
cd services\s1-identity ; powershell -ExecutionPolicy Bypass -File .\setup.ps1 ; cd ..\..

# once: frontend and checker packages
cd frontend ; npm install ; cd ..
cd tools\contract-check ; npm install ; cd ..\..

# every time: starts S1 (port 4001) and the frontend (port 5173), each in its own window
powershell -ExecutionPolicy Bypass -File .\frontend\start-demo.ps1
```

Open **http://localhost:5173** (use `localhost`, not `127.0.0.1`).
Every OTP code is random: it is printed in the S1 window.

### Demo accounts (password `Password123`)

| Phone | Role |
| --- | --- |
| 0555000001 | Admin |
| 0555000002, 0555000003 | Driver |
| 0555000004, 0555000005 | Supplier (approved) |
| 0555000006, 0555000007 | Mechanic |
| 0555000008, 0555000009 | Tow driver |
| 0555000010 | Dispatcher |
| 0555000011 | Supplier waiting for approval |

## Run the whole platform with Docker

```powershell
docker compose -f infra/docker-compose.yml up --build
```

Starts 14 containers: the platform (Traefik, Consul, RabbitMQ, PostgreSQL, Redis), monitoring (Prometheus, Grafana), the six services and the S6 event worker.

| Open | What |
|---|---|
| http://localhost:8080 | Gateway: `/s1` ... `/s6` |
| http://localhost:8081 | Traefik dashboard |
| http://localhost:8500 | Consul: registered services and their health |
| http://localhost:15672 | RabbitMQ management (`drivefix` / `drivefix`) |
| http://localhost:9090 | Prometheus: Status, Targets |
| http://localhost:3000 | Grafana: the `DriveFix - services overview` dashboard (`admin` / `drivefix`) |

Several machines: [`infra/multi-server/README.md`](infra/multi-server/README.md).

## Put it online from one PC

With Docker Desktop running and Node.js installed, one command starts everything and prints a free public https link
(Cloudflare quick tunnel, no account needed):

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\go-public.ps1
```

The link works while the PC, Docker and the two windows it opens stay on, and it changes at every restart. Anyone with the
link can sign in with the demo accounts above, so share it only with people you trust.

Stop and keep the data: `docker compose -f infra/docker-compose.yml stop`. Never use `down -v`: it erases all data.

## Team

Ahmed Chafie Sifi, Mohamed Abdelhak, Abderzzak Lamari, Soumia Guerd, Aicha Loubar, Kenza Bentarzi.

## Services

| Service | Port | Folder | Owner | Contract file |
| --- | --- | --- | --- | --- |
| S1 Identity | 4001 | `services/s1-identity/` | Ahmed Chafie Sifi | `contract/openapi/s1-identity.yaml` |
| S2 Parts | 4002 | `services/s2-parts/` | Soumia Guerd | `contract/openapi/s2-parts.yaml` |
| S3 Mechanic | 4003 | `services/s3-mechanic/` | Abderzzak Lamari | `contract/openapi/s3-mechanic.yaml` |
| S4 Towing | 4004 | `services/s4-towing/` | Mohamed Abdelhak | `contract/openapi/s4-towing.yaml` |
| S5 Payment | 4005 | `services/s5-payment/` | Kenza Bentarzi | `contract/openapi/s5-payment.yaml` |
| S6 Notification | 4006 | `services/s6-notification/` | Aicha Loubar | `contract/openapi/s6-notification.yaml` |

Building one of S2 to S6? Read [`services/README.md`](services/README.md), then [`docs/INTEGRATION.md`](docs/INTEGRATION.md).

## Documentation

| Document | For |
| --- | --- |
| [`START_HERE.md`](START_HERE.md) | Teammates: **read first**. Roles, install, project-day commands, rules, troubleshooting |
| [`docs/INTEGRATION.md`](docs/INTEGRATION.md) | Teammates: connect your service to the frontend, common mistakes, definition of done |
| [`contract/README.md`](contract/README.md) | Rules every service follows (auth, errors, pagination, error codes) |
| [`contract/CHANGELOG.md`](contract/CHANGELOG.md) | What changed in the contract since v1.0 |
| [`tools/contract-check/README.md`](tools/contract-check/README.md) | Checking your service against the contract |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Git and GitHub, step by step, and the team rules |
| [`frontend/README.md`](frontend/README.md) | Running the frontend, real vs mock services, scripts |
| [`services/README.md`](services/README.md) | The six services, how they cooperate, how to run them all |
| [`services/s1-identity/README.md`](services/s1-identity/README.md) | S1 Identity: setup, endpoints, PostgreSQL |
| [`contract/EVENTS.md`](contract/EVENTS.md) | Events: exchange, message format, list of event types |
| [`infra/README.md`](infra/README.md) | Gateway, registry, broker, databases, cache, monitoring, Docker Compose |
| [`docs/wams/README.md`](docs/wams/README.md) | WAMS deliverables: descriptor, report, presentation, multi-server proof |
| [`docs/microservices/README.md`](docs/microservices/README.md) | The microservices course and glossary |
| [`tools/smoke/README.md`](tools/smoke/README.md) | End-to-end check of the running system |
| [`docs/specs/backend-spec-per-service.docx`](docs/specs/backend-spec-per-service.docx) | Business rules and the "Done when" of each service |

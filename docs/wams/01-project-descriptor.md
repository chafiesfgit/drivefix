# DriveFix - Project Descriptor (WAMS)

Dec 5, 2026 · Team: Ahmed Chafie Sifi, Mohamed Abdelhak, Abderzzak Lamari, Soumia Guerd, Aicha Loubar, Kenza Bentarzi

DriveFix is one web platform where a driver in Algeria buys spare parts, books a mechanic and calls a tow truck, built as six cooperating microservices for the WAMS course project (UMBB, ING4, Semester 7).

## Context

A driver in Algeria who needs a spare part, a garage or a tow truck today has to phone around, compare prices by hand and trust unverified sellers. Parts, mechanics and tow trucks are sold through three separate informal channels, with no shared account, no price comparison and no proof of what was agreed.

DriveFix puts the three services on one platform. The driver signs in once, compares offers for the same part from several suppliers, books a free time slot at a garage, or requests a tow in an emergency. Suppliers, mechanics and tow drivers manage their side from the same web application, in Arabic (right to left), French and English.

The project is also the WAMS course project, "Pipeline Microservices Complet": the platform is split into six independent services, each with its own database, behind a gateway, a service registry and a message broker.

## Business needs

| Who | Need | How DriveFix answers it |
| --- | --- | --- |
| Driver | Find a part at a fair price, a garage with a free slot, a tow fast | Part comparison across suppliers, bookable time slots, SOS tow request with live tracking |
| Parts supplier | Reach buyers and manage stock and orders | Offers with price and stock, order confirmation, shipping, reviews |
| Mechanic | Fill the agenda and avoid double bookings | Services with price and duration, opening hours, confirm or reject bookings |
| Tow driver and dispatcher | Receive nearby jobs and assign the closest truck | Nearest-driver offers with a 30 second timeout, fleet map, job status |
| Everyone | Be told what happened, in their language | Notifications in Arabic, French and English |
| Administrator | Keep the platform trustworthy | Approval of suppliers, mechanics and tow drivers before they can work |

Payments are free to run: cash on delivery, and a sandbox online payment with no paid API.

## Target users

Six roles, each with its own screens. The demo accounts all use the password `Password123`.

| Role | Demo phone | Main actions |
| --- | --- | --- |
| Driver | 0555000002, 0555000003 | Compare parts, order, book a mechanic, request a tow, pay, review |
| Supplier | 0555000004, 0555000005 | Publish offers, manage stock, confirm and ship orders |
| Mechanic | 0555000006, 0555000007 | Define services and hours, confirm, reject or finish bookings |
| Tow driver | 0555000008, 0555000009 | Accept offers, update job status, share position |
| Dispatcher | 0555000010 | Watch the fleet map and assign jobs |
| Administrator | 0555000001 | Approve or reject supplier, mechanic and tow driver accounts |

Suppliers, mechanics and tow drivers stay in a pending state until an administrator approves them.

## Functional constraints

- **Orders (S2):** stock is checked at checkout, reserved when the supplier confirms and returned if a confirmed order is cancelled. A driver can cancel only while the order is pending.
- **Bookings (S3):** a slot is as long as the booked service and never overlaps another booking. Two drivers cannot take the same slot. A driver cancels at least 2 hours before the start. One review per finished booking.
- **Towing (S4):** the nearest free tow driver gets an offer that lasts 30 seconds. After 3 refused or expired offers the request becomes NO_DRIVER and the hotline is shown.
- **Payment (S5):** one payment per order or tow, amount fixed by the server, sandbox session valid 15 minutes, cash confirmed by the supplier or tow driver.
- **Accounts (S1):** sign-up with a random one-time code, JWT login, password reset, admin approval for professional roles.
- **History stays true:** prices, service names and driver contact details are copied into the order or booking when it is created.
- **Languages:** Arabic (right to left), French and English; notifications are rendered in the user's language.

## Technical constraints

Each line of the WAMS minimum list and how DriveFix meets it.

| WAMS requirement | DriveFix |
| --- | --- |
| 2.1 REST business application with CRUD | S2 parts and orders, S3 garages and bookings, S4 tow requests, S5 payments. One OpenAPI file per service. |
| 2.2 Authentication service with tokens, roles, permissions | S1 Identity: JWT, six roles, admin approval. Other services verify the token locally with a shared secret. |
| 2.3 Web application that consumes the API | React and TypeScript frontend, the same screens for all six roles. |
| 2.4 Message queue for at least one flow | RabbitMQ topic exchange `drivefix.events`: 18 event types, consumed by S6 to create notifications, with dead-letter queue and idempotent handling. |
| 2.5 Service registry | Consul: each service registers with a health check on `/health`. |
| 2.6 Reverse proxy and load balancer | Traefik reads routes from Consul and sends `/s1` to `/s6` to the right service, balancing between instances. |
| 2.7 Each microservice on a distinct server | One service per PC; the platform (Consul, Traefik, RabbitMQ, PostgreSQL, Redis, Prometheus, Grafana) runs on the leader's PC together with S1 (a seventh PC can host it alone). Compose files and a proof collector are provided. |

Beyond the minimum list, the architecture figure of the project sheet also shows a distributed cache and monitoring. DriveFix includes both: a Redis cache for the public S2 catalogue, and Prometheus plus a Grafana dashboard fed by a `/metrics` route in every service. Database replication and ELK logging are not built.

Other choices: Python 3.12 and Django 5 for every service, one PostgreSQL database per service, Docker for deployment, and an additive-only API contract checked by an automated tool.

## Justification

The subject has three clearly separate business capabilities, which is where microservices pay off:

- **Independent rules and data.** Orders, bookings, tows and payments change for different reasons and have different people behind them, so each owns its database and its API.
- **Independent teams.** Six students each own one service and work against a shared contract, which is the situation the architecture is designed for.
- **Different load and failure profiles.** A tow request is urgent and must not wait for a notification to be sent. Notifications are therefore asynchronous: the producing service publishes an event and moves on, and S6 catches up even after downtime.
- **Real local need.** Parts, garages and tow trucks in Algeria are found by phone and word of mouth. A free platform (cash on delivery, sandbox payment, no paid APIs) can be adopted without a payment provider contract.

The subject was chosen by the group; the project sheet requires the teacher to validate it.

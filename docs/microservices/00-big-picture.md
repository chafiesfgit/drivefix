# Part 0 - Big picture and the life of one request

## The problem DriveFix solves

A driver in Algeria needs three different things: **buy a spare part**, **book a mechanic**, **call a tow truck**.
Each has its own rules, its own people (suppliers, mechanics, tow drivers) and its own data.
DriveFix is one product made of six small programs, called **services**, that cooperate.

| Service | Port | Owns | Example question it answers |
|---|---|---|---|
| S1 Identity | 4001 | users, passwords, roles, approvals | Who is this person and what can they do? |
| S2 Parts | 4002 | catalogue, offers, orders | Which suppliers sell this brake pad? |
| S3 Mechanic | 4003 | garages, services, slots, bookings | Is Tuesday 10:00 free at this garage? |
| S4 Towing | 4004 | tow requests, offers, tracking | Which tow driver is closest? |
| S5 Payment | 4005 | payments, refunds | Was this order paid? |
| S6 Notification | 4006 | notifications, SMS log, templates | What do we tell the user, in which language? |

## Vocabulary you need right now

* **Client**: the program that asks. Here, the React website in the browser (port 5173).
* **Server**: the program that answers. Here, each service.
* **Request / response**: one question and its answer. A request has a *method* (GET = read, POST = create, PATCH = change, DELETE = remove), a *path* (`/bookings`) and sometimes a *body* (JSON data). A response has a *status code* (200 ok, 201 created, 400 bad input, 401 not signed in, 403 not allowed, 404 not found, 409 conflict) and a body.
* **API**: the list of requests a server understands. DriveFix's API is written down in `contract/openapi/*.yaml`.

## The life of one request: "book a mechanic"

```
 1  Driver taps "Book" in the browser
 2  Frontend: POST /s3/api/v1/bookings  (with header  Authorization: Bearer <token>)
 3  Gateway (Traefik): sees prefix /s3, removes it, forwards to a healthy S3
 4  S3: checks the token locally (signature + role DRIVER), validates the slot
 5  S3: saves the booking in its own database (mechanic_db), status PENDING
 6  S3: asks S1 for the driver's name and phone  (GET /users/{id}/public)   <- synchronous call
 7  S3: answers the browser "201 Created"                                   <- the user is done waiting
 8  S3: publishes event booking.requested to RabbitMQ                       <- announcement, nobody waits
 9  RabbitMQ: puts a copy in queue s6.notifications
10  S6 worker: reads it, creates a notification for the mechanic
11  Mechanic's screen shows "new booking" next time it polls
```

Steps 1 to 7 are **synchronous**: the caller waits. Steps 8 to 11 are **asynchronous**: S3 does not wait,
and if S6 is down for ten minutes the message simply waits in the queue.
That difference is the heart of the course (Part 4).

## What must be true in a microservice system

1. Each service owns its data. Nobody reads another service's database.
2. Services talk through APIs or events, never through shared tables.
3. A service can fail without taking the others down.
4. The outside world sees one address (the gateway), not six ports.
5. Services find each other by name (the registry), not by hard-coded addresses.

In DriveFix: rule 1 is `infra/postgres/init-databases.sql` (six databases); rule 2 is `contract/` and `contract/EVENTS.md`;
rule 3 is the fallbacks in Part 10; rule 4 is Traefik; rule 5 is Consul.

## In DriveFix

* The request above is implemented by `services/s3-mechanic/mechanics/views.py` (`_create_booking`, `announce`).
* The whole stack starts with `docker compose -f infra/docker-compose.yml up --build` (Part 11), or service by service with `run.ps1`.

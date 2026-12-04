# DriveFix events (contract v1.2)

Services announce facts to each other through a message broker (RabbitMQ) in addition to the HTTP API.
This file is the source of truth for event names and payloads, like the OpenAPI files are for HTTP.
Adding an event or an optional field is allowed. Renaming or removing one is not.

## Why events

A service that finishes something (a booking is confirmed) should not have to know who cares about it
(S6 sends a notification, tomorrow another service may also react). It states the fact once, the broker
delivers it to every interested queue, and the producer does not wait for any consumer.

* HTTP stays the way to **ask** something and get an answer (`GET /mechanics/{id}`).
* Events are the way to **announce** something that already happened (`booking.confirmed`).

## Broker setup

| Item | Value |
|---|---|
| Broker | RabbitMQ (AMQP 0-9-1) |
| Setting | `RABBITMQ_URL`, for example `amqp://drivefix:drivefix@localhost:5672/%2F`. **Empty = broker off.** |
| Exchange | `drivefix.events`, type `topic`, durable |
| Routing key | the event type, for example `booking.confirmed` |
| Messages | JSON, `content_type: application/json`, `delivery_mode: 2` (persistent) |
| Consumer queues | one per consuming service, durable, named `<service>.<purpose>`, for example `s6.notifications` |
| Dead letters | rejected or malformed messages go to `<queue>.dlq` |

With `RABBITMQ_URL` empty the platform behaves exactly as in v1.1: no broker is needed and the demo runs
with S1 alone or any mix of services. When a broker is configured and a publish fails, the producer
falls back to the HTTP call it made in v1.1 (S1, S2, S3, S5), so a notification is never sent twice and never lost
silently. S4 had no HTTP call to S6, so it only publishes.

## Envelope

Every message has the same outer shape:

```json
{
  "eventId": "0f5c6b0e-8c52-4b6e-9d8e-1d3f6a7c2b10",
  "type": "booking.confirmed",
  "occurredAt": "2026-12-05T09:30:00Z",
  "source": "s3-mechanic",
  "data": { "bookingId": "…", "driverId": "…" }
}
```

| Field | Meaning |
|---|---|
| `eventId` | UUID, unique per event. Consumers store it to ignore a duplicate delivery (idempotency). |
| `type` | Dotted lower-case name, `<thing>.<what happened, past tense>`. Also the routing key. |
| `occurredAt` | UTC time when the fact happened (ISO 8601). |
| `source` | Name of the producing service. |
| `data` | Flat object of ids and display values. Never contains passwords, tokens or OTP codes. |

Delivery is **at least once**: a consumer can receive the same event twice, so it must be idempotent.

## Catalogue

User ids in `data` are S1 user UUIDs. Consumers ignore fields they do not know.

### S1 Identity

| Type | When | `data` |
|---|---|---|
| `account.approved` | An admin approves a supplier, mechanic or tow driver | `userId`, `language` |
| `account.rejected` | An admin rejects an application | `userId`, `language`, `reason` |

Sign-up and password-reset codes are **not** events: a code must never travel through a broker or a log.
They keep using `POST /notifications` and `POST /sms` on S6.

### S2 Parts

| Type | When | `data` |
|---|---|---|
| `order.placed` | A driver places an order | `orderId`, `driverId`, `supplierIds[]`, `status`, `total` |
| `order.confirmed` | A supplier confirms | same fields |
| `order.shipped` | The order is shipped | same fields |
| `order.delivered` | The order is delivered | same fields |
| `order.cancelled` | The order is cancelled | same fields |

Who is told: the driver always; the suppliers too for `order.placed` and `order.cancelled`.

### S3 Mechanic

| Type | When | `data` |
|---|---|---|
| `booking.requested` | A driver books a slot | `bookingId`, `driverId`, `mechanicId`, `status`, `serviceName`, `date`, `startTime` |
| `booking.confirmed` | The mechanic confirms | same fields |
| `booking.rejected` | The mechanic rejects | same fields |
| `booking.cancelled` | The driver cancels | same fields |
| `booking.done` | The job is finished | same fields |

Who is told: the mechanic for `requested` and `cancelled`; the driver for `confirmed`, `rejected` and `done`.
Moving a booking to `IN_PROGRESS` notifies nobody, so it has no event.

### S4 Towing

| Type | When | `data` |
|---|---|---|
| `tow.assigned` | A tow driver accepted the request | `towId`, `driverId`, `towDriverId`, `trackingCode`, `status`, `etaMinutes` |
| `tow.arrived` | The tow truck arrived | same fields |
| `tow.completed` | The job is finished | same fields |
| `tow.no_driver` | Nobody accepted in time | same fields |

`driverId` is `null` for a guest request (nobody to notify); S6 skips it.

### S5 Payment

| Type | When | `data` |
|---|---|---|
| `payment.paid` | A payment succeeded | `paymentId`, `payerId`, `refType`, `refId`, `amount`, `method` |
| `payment.failed` | A payment failed | same fields |

## Consumers

| Queue | Service | Binds to | Result |
|---|---|---|---|
| `s6.notifications` | S6 Notification | every type above | One in-app notification per recipient, rendered from the template of the user's language. |

Other services may add their own queue and bind to the types they need. Unknown fields must be ignored.

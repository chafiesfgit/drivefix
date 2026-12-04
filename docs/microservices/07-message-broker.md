# Part 7 - Microservices in depth: the message broker (RabbitMQ)

## Words first

* **Message**: a packet of data (here JSON) one program sends to another.
* **Broker**: a server that receives messages and delivers them. The post office.
* **Producer** (publisher): sends. **Consumer** (subscriber): receives.
* **Queue**: a line of messages waiting for a consumer. Messages stay until acknowledged, even if the consumer is off.
* **Exchange**: the sorting desk. Producers never write to a queue directly; they give the message to an exchange, which copies it to queues by **binding rules**.
* **Routing key**: a label on the message (`booking.confirmed`) used by the exchange.
* **AMQP**: the protocol RabbitMQ speaks. **pika** is the Python library.

## The topology in DriveFix

```
S1 ─┐                                                  ┌─> queue s6.notifications ──> S6 worker
S2 ─┤                    exchange drivefix.events      │        (bindings: every event type)
S3 ─┼── publish ──────>  type: topic, durable  ────────┤
S4 ─┤    key=booking.confirmed                          └─> (future) queue stats.events ──> another service
S5 ─┘
                                        failed message ─> s6.notifications.dlq  (dead-letter queue)
```

A **topic** exchange matches patterns (`booking.*`, `*.cancelled`), so a new consumer can subscribe to just what it needs.

## Reliability features (and why each exists)

| Feature | What it is | Why |
|---|---|---|
| Durable queue + persistent message | Survive a broker restart | Do not lose notifications |
| Manual acknowledgement (ack) | Consumer confirms after finishing; otherwise the broker redelivers | A crash mid-work does not lose the message |
| Dead-letter queue (DLQ) | Rejected messages go to `<queue>.dlq` | A poison message cannot block the line or vanish |
| Prefetch | A consumer takes at most N unacked messages | One slow consumer is not flooded |
| Idempotent consumer | Handling the same event twice has the same effect as once | Delivery is **at least once**, so duplicates happen |

### Idempotency, concretely

Each event has a unique `eventId`. S6 stores it in `processed_events` (unique column) in the **same database transaction** as the notification.
If the same event comes again, the insert is refused and nothing new is created.

### Publishing after the commit

S3 publishes **after** the booking is committed (`transaction.on_commit`). If it published before and the commit then failed, the world would be told about a booking that does not exist.

### Events must not carry secrets

OTP codes never travel through the broker. They use a direct, synchronous `POST /sms` (Part 4).

## The envelope

```json
{ "eventId": "uuid", "type": "booking.confirmed", "occurredAt": "2026-12-05T09:30:00Z", "source": "s3-mechanic", "data": { ... } }
```

The full catalogue is in [`contract/EVENTS.md`](../../contract/EVENTS.md). Rules: add, never rename; consumers ignore unknown fields.

## In DriveFix

* Producer helper (copied into each service): `services/*/common/events.py` (`publish`, `publish_async`; it never raises into the request).
* Consumer: `services/s6-notification/notifications/management/commands/consume_events.py`; mapping and idempotency in `notifications/events.py`.
* Docker: the `s6-worker` container runs the consumer. UI: `http://localhost:15672` (user/password `drivefix`).

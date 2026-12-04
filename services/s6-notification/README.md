# S6 - Notification service (port 4006)

In-app notifications, the SMS log and the message templates (Arabic, French, English).
Contract: [`contract/openapi/s6-notification.yaml`](../../contract/openapi/s6-notification.yaml).

## What it does

| Area | Endpoints | Notes |
|---|---|---|
| Create a notification | `POST /notifications` | Other services only (header `X-Service-Key`). Renders the template of the user's language. |
| Read my notifications | `GET /notifications`, `GET /notifications/unread-count` | Newest first. Filter `unread=true`. A user only ever sees their own. |
| Mark as read | `PATCH /notifications/{id}/read`, `POST /notifications/read-all` | Another user's notification answers 403. |
| SMS | `POST /sms` (service key), `GET /admin/sms-log` (ADMIN) | Mock gateway: the full text is printed in the window and stored. |
| Events | queue `s6.notifications` | The same notifications created from RabbitMQ events (see below). |

## What it does not do

* It does not create accounts or decide who is allowed to do what: S1 does, S6 only verifies the JWT locally.
* It does not know the business rules of orders, bookings or tows. It maps an event type to a template and a recipient.
* It does not send real SMS. `POST /sms` writes the message to the log and prints it.
* It never reads another service's database.

## Two ways in, one result

```
HTTP   S1/S2/S3/S5 --POST /notifications--> S6 -----------+
                                                          +--> notifications table
Broker S1..S5 --event--> RabbitMQ --queue s6.notifications--> consume_events -+
```

* **HTTP** is synchronous: the caller waits for the answer (2 s timeout, best effort).
* **Events** are asynchronous: the producer publishes and moves on; S6 consumes when it is ready,
  even if it was down for a while. The list of events is in [`contract/EVENTS.md`](../../contract/EVENTS.md) and the
  mapping (event type, recipient field, notification type) is `notifications/events.py` (`EVENT_MAP`).
* The consumer is idempotent: every handled `eventId` is stored in `ProcessedEvent`, so a second delivery creates nothing.
* A message that cannot be handled (not valid JSON, no `eventId`, any error while saving) is rejected without
  re-queue and lands in the dead-letter queue `s6.notifications.dlq`, so one bad message never blocks the others
  and is never lost silently. A lost broker connection is retried every 5 s.

## Run it

```powershell
cd services\s6-notification
powershell -ExecutionPolicy Bypass -File .\setup.ps1     # venv, packages, .env, migrate, seed
.\run.ps1                                               # web server on http://localhost:4006
.\run.ps1 -Worker                                       # only with RABBITMQ_URL set: the event consumer
```

| Setting | Default | Meaning |
|---|---|---|
| `PORT` | 4006 | |
| `DATABASE_URL` | empty = SQLite file | `postgres://user:pass@host:5432/notification_db` for PostgreSQL |
| `JWT_SECRET`, `SERVICE_KEY` | demo values | Same values in every service |
| `RABBITMQ_URL` | empty = events off | `amqp://drivefix:drivefix@localhost:5672/%2F` |
| `DEFAULT_LANGUAGE` | `fr` | Used when the user has no language |

## Data

| Table | Holds |
|---|---|
| `notifications` | `user_id`, `type`, `title`, `body`, `language`, `read`, `created_at` (the text is stored as sent, so editing a template never rewrites history) |
| `templates` | one row per (type, language); rows win over the built-in texts in `default_templates.py` |
| `sms_log` | phone, text, status, time |
| `processed_events` | handled `eventId`s (unique), so a duplicate delivery is ignored |

## Tests

```powershell
.\.venv\Scripts\python.exe manage.py test      # 21 tests: API, templates, events, idempotency, dead letters
```

## Folder map

| Path | Purpose |
|---|---|
| `config/` | Django settings, URL routes, WSGI entry |
| `common/` | JSON error format, local JWT check, service-key check, HTTP helpers (same in every service) |
| `notifications/` | models, views, template rendering (`services.py`), event handling (`events.py`), tests |
| `notifications/management/commands/` | `seed` (demo data) and `consume_events` (the worker) |

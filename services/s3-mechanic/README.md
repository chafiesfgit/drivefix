# S3 - Mechanic service (port 4003)

Garage profiles, the services a garage offers (with price and duration), free time slots,
bookings and reviews. Contract: [`contract/openapi/s3-mechanic.yaml`](../../contract/openapi/s3-mechanic.yaml).

## What it does

| Area | Endpoints | Notes |
|---|---|---|
| Catalogue (public) | `GET /mechanics`, `GET /mechanics/{id}`, `GET /mechanics/{id}/slots` | Filters `wilaya`, `specialty`, `atClient`, `minRating`. Best rated first. |
| Garage (MECHANIC, approved) | `PUT /mechanics/me`, `GET/POST /mechanics/me/services`, `PATCH/DELETE /mechanics/me/services/{id}` | Opening hours such as `{"sat-thu": "08:30-16:30"}`. |
| Booking (DRIVER) | `POST /bookings`, `GET /bookings`, `PATCH /bookings/{id}/status`, `POST /bookings/{id}/review` | See the status diagram below. |

### Booking status flow

```
PENDING -> CONFIRMED -> IN_PROGRESS -> DONE
   |           |
   +-> REJECTED (mechanic)      PENDING / CONFIRMED -> CANCELLED (driver, at least 2 h before)
```

### Business rules (the same ones the frontend mock follows)

* A slot is as long as the booked service, ends before closing time and never overlaps a
  PENDING / CONFIRMED / IN_PROGRESS booking. Friday is closed unless the profile lists it.
* Two drivers cannot take the same slot: the mechanic row is locked while a booking is created (`409 SLOT_TAKEN`).
* A driver cancels up to 2 hours before the start (`422 TOO_LATE`). A mechanic rejects instead of cancelling.
* One review per DONE booking (`409 ALREADY_REVIEWED`), rating 1 to 5. The shown rating is the average of
  real reviews; the seed rating is only used until the first review arrives.
* A booking keeps a copy of the service name, price, duration and the driver's name and phone, so
  editing or deleting a service later never changes history.

## What it does not do

* It does not create accounts or check passwords: S1 does. S3 only verifies the JWT locally.
* It does not take payment (S5) and does not send SMS or notifications itself (S6).
* The "approved mechanic" check uses the `approved` flag inside the JWT.

## How it talks to the other services

| Direction | Call | When | If it fails |
|---|---|---|---|
| S3 -> S1 | `GET /users/{id}/public` (service key) | A booking is created | The booking is created without the driver's name |
| S3 -> RabbitMQ | event `booking.requested / confirmed / rejected / cancelled / done` | After each status change is saved | Falls back to the next line |
| S3 -> S6 | `POST /notifications` (service key) | Only when RabbitMQ is not configured or is down | Ignored, logged |

Exactly one of the two notification paths runs, so nobody is notified twice.

## Run it

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1   # once: venv, packages, .env, database, demo data
powershell -ExecutionPolicy Bypass -File .\run.ps1     # start on port 4003
.\.venv\Scripts\python.exe manage.py test              # 27 tests
```

## Folders

```
config/      settings, URL routes, WSGI entry
common/      shared helpers: JSON errors, JWT and service key checks, HTTP decorator, events, calls to other services
mechanics/   models, slot logic (slots.py), views, tests, seed command, migrations
```

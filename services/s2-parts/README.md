# S2 - Parts service (port 4002)

The spare-parts catalogue, supplier offers (price and stock), orders and supplier reviews.
Contract: [`contract/openapi/s2-parts.yaml`](../../contract/openapi/s2-parts.yaml).

This service was rebuilt from the contract. The earlier version used hard-coded data and did not follow the
contract; the current one stores everything in its own database.

## What it does

| Area | Endpoints | Who |
|---|---|---|
| Catalogue | `GET /parts`, `GET /parts/{id}`, `GET /parts/compare?ids=` | anyone |
| Offers | `GET/POST /offers`, `PATCH/DELETE /offers/{id}` | approved SUPPLIER |
| Orders | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `PATCH /orders/{id}/status` | DRIVER, SUPPLIER, ADMIN |
| Reviews | `POST /orders/{id}/review`, `GET /suppliers/{id}/reviews` | DRIVER / anyone |
| Payment result | `POST /internal/payments/{orderId}/result` | S5 only (service key) |

### Order status flow

```
PENDING -> CONFIRMED -> SHIPPED -> DELIVERED
   |           |
   +-----------+--> CANCELLED      (a driver may cancel only while PENDING)
```

### Business rules

* **Stock** is checked when the order is placed (`422 OUT_OF_STOCK`), **reserved** when the supplier confirms it and
  **given back** if a CONFIRMED order is cancelled. If the stock was sold meanwhile, confirming fails with `422`.
* **Total** = sum of `unitPrice x qty` + the delivery fee of the wilaya (table `delivery_fees`, row `default` otherwise).
  Prices are copied into the order lines, so a later price change never alters an existing order.
* **Online payment (SANDBOX)**: S2 asks S5 for the payment page and returns it as `payUrl` while the order is PENDING
  and unpaid. If S5 cannot be reached no order is created (`503 PAYMENT_UNAVAILABLE`), so nobody gets an order that cannot be paid.
  **Cash** orders are created even if S5 is down; S5 only keeps the record.
* An offer that sits in an open order cannot be deleted (`409`): deactivate it instead.
* One review per DELIVERED order, rating 1 to 5. The supplier rating is the average of real reviews.

## What it does not do

* It has no endpoint to create parts: the catalogue comes from the seed (an admin catalogue screen is not part of the contract).
* It does not enforce `deliveryWilayas` when ordering; the list is information for the driver.
* An order that mixes several suppliers stays one order: any of its suppliers can move it, and a review is recorded for the first supplier.
* It never sends the "payment received" notification: S5 does, so the driver is notified once.

## How it talks to the other services

| Direction | Call | When | If it fails |
|---|---|---|---|
| S2 -> S1 | `GET /users/{id}/public` | An offer or an order is created | The name is left empty |
| S2 -> S5 | `POST /payments` | An order is placed | SANDBOX: order refused with 503. CASH: ignored |
| S5 -> S2 | `POST /internal/payments/{orderId}/result` | The payment becomes PAID or FAILED | S5 ignores it, the order keeps its state |
| S2 -> RabbitMQ | `order.placed / confirmed / shipped / delivered / cancelled` | After each change is saved | Falls back to the next line |
| S2 -> S6 | `POST /notifications` | Only when RabbitMQ is not configured or is down | Ignored, logged |

## Run it

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1   # once: venv, packages, .env, database, demo data
powershell -ExecutionPolicy Bypass -File .\run.ps1     # start on port 4002
.\.venv\Scripts\python.exe manage.py test              # 22 tests
```

## Folders

```
config/    settings, URL routes, WSGI entry
common/    shared helpers: JSON errors, JWT and service key checks, HTTP decorator, events, calls to other services
parts/     models, serializers (JSON shape), orders.py (business rules), views (HTTP), tests, seed command, migrations
```

## Cache and metrics (added)

- **Catalogue cache.** `GET /api/v1/parts` and `GET /api/v1/parts/<id>` are public and read far more than written, so the JSON answer is kept for `CATALOGUE_CACHE_SECONDS` (60). With `REDIS_URL` set the cache is Redis (shared by every copy of S2); empty means in-process memory. Each key carries a version number that `parts/signals.py` raises on any save or delete of a part, offer or review, so older answers become unreachable at once. The response header `X-Cache` is `HIT`, `MISS` or `BYPASS` (Redis unreachable: answered from the database).
- **Metrics.** `GET /metrics` (see `common/metrics.py`, identical in every service) is read by Prometheus. It is refused when the request carries `X-Forwarded-For`, i.e. when it came through the gateway.

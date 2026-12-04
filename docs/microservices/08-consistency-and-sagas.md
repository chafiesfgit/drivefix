# Part 8 - Data consistency and sagas

## The problem

In a monolith one database transaction makes several changes **all or nothing**. With a database per service no single transaction spans services.
Placing an order touches S2 (the order), S5 (the payment) and S6 (the notification). What if S2 saved the order but S5 is down?

## Eventual consistency

The system accepts that for a short time services disagree, and guarantees they **converge**. The order exists as `PENDING` with `paymentStatus: PENDING`
until S5 reports. Users see a correct *state* ("waiting for payment"), never a wrong one.

## Saga

A **saga** is a business process made of local steps, each in one service. If a step fails, earlier steps are undone by **compensating actions**
(not by a rollback, because the earlier step is already committed).

Two styles:

* **Orchestration**: one service directs the steps (S2 asks S5, waits, then decides).
* **Choreography**: nobody directs; each service reacts to events (S5 publishes `payment.paid`, S2 reacts).

### Saga 1 - order and payment (orchestration, in S2)

| Step | Service | Success | Failure and compensation |
|---|---|---|---|
| 1 | S2 | Order and items saved in one local transaction, status `PENDING` | - |
| 2 | S2 -> S5 | `SANDBOX`: S5 creates the payment and returns `payUrl`; S2 stores it | S5 unreachable: the transaction is **rolled back**, no order exists, the user gets `503 PAYMENT_UNAVAILABLE` and can retry. Nothing to compensate because nothing was committed. |
| 2 | S2 -> S5 | `CASH`: S5 only records the payment, in the background | Failure is logged and ignored: cash on delivery must not block the order |
| 3 | S5 -> S2 | `POST /internal/payments/{orderId}/result` sets `paymentStatus` to `PAID` or `FAILED` | S2 only records the state; the order stays `PENDING` and the supplier or driver decides (cancel or wait) |
| 4 | S2 -> events | `order.*` announced after commit | Notification path falls back to HTTP |

Design choice: for online payment S2 asks S5 **inside** the transaction, so "order saved but no payment page" cannot exist. The price is that S2 depends on S5 for that one flow.

### Saga 2 - booking (local transaction, then events)

The slot check and the booking insert happen in **one** local transaction with a **row lock** on the mechanic, so two drivers cannot take the same slot (`409 SLOT_TAKEN`).
Only after the commit is `booking.requested` published. No distributed transaction is needed because the critical rule lives inside one service.

### Saga 3 - towing (choreography)

S4 decides who gets the job and publishes `tow.assigned`, `tow.arrived`, `tow.completed`. S6 reacts. S4 knows nothing about S6.

## Rules of thumb

1. Keep each business rule inside one service so it can be one local transaction.
2. Publish only **after** commit.
3. Make every step **idempotent** (safe to repeat) and every message **at least once**.
4. Model the in-between states honestly (`PENDING`, `paymentStatus`).

## In DriveFix

* `services/s2-parts/parts/orders.py`, `parts/views.py` (payment creation and result callback).
* `services/s3-mechanic/mechanics/views.py` (`select_for_update`, `transaction.on_commit`).
* Not implemented: automatic cancellation when a payment ends `FAILED`, and a retry job for cash payment records. Both are left to the people involved and logged.

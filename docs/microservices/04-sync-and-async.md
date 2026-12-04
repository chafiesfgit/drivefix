# Part 4 - Synchronous and asynchronous communication

## Synchronous (ask and wait)

Service A calls service B over HTTP and **waits for the answer** before continuing. Like a phone call: both must be available at the same time.

Use it when A **needs the answer to continue**: S3 needs the driver's name before saving the booking snapshot; S2 needs S5 to create the payment before it can return `payUrl`.

Risk: if B is slow or down, A is slow or fails. Delays add up along a chain (A calls B calls C).

## Asynchronous (announce and move on)

A publishes a **message** to a broker and continues immediately. B reads it later. Like a letter: the sender does not wait and the receiver does not have to be there.

Use it when A only **reports a fact** and does not need an answer: "booking confirmed". Who reacts (notification, statistics, ...) is not A's business.

Gain: A is not slowed or broken by B; B can be down and catch up; you can add a new reader without touching A.
Price: the result is **eventually** visible, not instantly; messages can arrive twice (so readers must be idempotent, Part 7); debugging a flow across services is harder.

## The decision rule used in DriveFix

| Situation | Choice | Example |
|---|---|---|
| I need data to answer my own caller | Synchronous HTTP | S3 asks S1 for driver name/phone |
| I must be sure it happened before replying | Synchronous HTTP | S2 asks S5 to create the payment |
| Something happened and others may care | Event | `booking.confirmed`, `payment.paid`, `tow.assigned` |
| A secret must be delivered | Synchronous HTTP, never an event | OTP code to S6 (`POST /sms`) |

## Both paths in one service

The broker is **optional**. With `RABBITMQ_URL` empty, services behave as before and call S6 over HTTP.
With a broker configured they publish; **if publishing fails they fall back to the old HTTP call**. Exactly one path runs per notification,
so a user never gets two and never gets none. S4 never called S6 directly, so it only publishes.

## In DriveFix

* `services/s3-mechanic/common/notify.py` (`emit`: publish, else HTTP).
* `services/s5-payment/common/notify.py` (`notify_user`, with `over_http` as the fallback).
* `services/s4-towing/towing/services.py` (`announce`, publish only).

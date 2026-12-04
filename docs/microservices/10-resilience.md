# Part 10 - Resilience

The network fails. A resilient service keeps working, in a reduced way, when something it depends on does not.

| Pattern | Meaning | In DriveFix |
|---|---|---|
| **Timeout** | Never wait forever for another service | 2 s (S3) to 3 s (S2) on calls to other services |
| **Best effort** | A secondary action may fail without failing the main one | A failed notification never fails a booking |
| **Fallback** | A plan B when plan A fails | Publish fails -> use the HTTP call to S6 |
| **Retry** | Try again after a short delay | The S6 consumer reconnects to RabbitMQ every 5 s |
| **Dead-letter queue** | Park a message that cannot be processed | `s6.notifications.dlq` |
| **Idempotency** | Repeating is harmless | `ProcessedEvent` table |
| **Health check** | Let the platform see you are sick | `GET /health`, Consul removes the instance |
| **Graceful degradation** | Offer less instead of nothing | S3 asks S1 for the driver's name and phone best effort; if S1 does not answer the booking is still created without them |

## Circuit breaker (not implemented)

After several failures the caller **stops calling** the sick service for a while ("opens the circuit") and fails fast, then tries again later. Useful when many requests would otherwise wait for timeouts.
DriveFix does not need it at its size; it is the next step if S1 slowness started to hurt.

## What "S6 is down" looks like

| With | Effect |
|---|---|
| HTTP only | The notification is lost (logged); the booking still succeeds |
| Broker | The event waits in the queue; S6 catches up when it returns |

## In DriveFix

* `services/s3-mechanic/common/notify.py`, `common/http.py` (timeouts, errors swallowed and logged).
* `services/*/common/events.py` (`publish` never raises).

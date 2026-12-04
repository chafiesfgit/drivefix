"""Domain events: publish a fact to RabbitMQ so other services can react later (asynchronous).

How it works
------------
* The service finishes its own work first (it saves to its own database).
* Then it calls publish(...) with a fact such as "booking.confirmed". The call is best effort:
  it never raises and never makes the user wait (publish_async uses a background thread).
* RabbitMQ keeps the message until a consumer (for example S6 Notification) reads it.
* If RABBITMQ_URL is empty, or the broker is down, publish() returns False and the caller can
  use its old direct HTTP call as a fallback. So the broker is an improvement, never a single point
  of failure.

Message envelope (see contract/EVENTS.md):
    { "eventId": uuid, "type": "booking.confirmed", "occurredAt": ISO-8601 UTC,
      "source": "s3-mechanic", "data": { ... facts ... } }
The routing key is the event type. The exchange is a durable "topic" exchange named drivefix.events.
"""
import json
import logging
import threading
import uuid
from datetime import datetime, timezone

from django.conf import settings

log = logging.getLogger("events")

EXCHANGE = "drivefix.events"


def enabled():
    return bool(getattr(settings, "RABBITMQ_URL", "").strip())


def build_envelope(event_type, data):
    return {
        "eventId": str(uuid.uuid4()),
        "type": event_type,
        "occurredAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": getattr(settings, "SERVICE_NAME", "unknown"),
        "data": data,
    }


def publish(event_type, data):
    """Send one event. True only if the broker accepted it. Never raises."""
    if not enabled():
        return False
    try:
        import pika  # imported here so a service without the broker never needs the package

        params = pika.URLParameters(settings.RABBITMQ_URL)
        params.socket_timeout = 2
        params.blocked_connection_timeout = 2
        params.connection_attempts = 1
        envelope = build_envelope(event_type, data)
        connection = pika.BlockingConnection(params)
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=EXCHANGE,
                routing_key=event_type,
                body=json.dumps(envelope),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,  # persistent: survives a broker restart
                    message_id=envelope["eventId"],
                ),
            )
        finally:
            connection.close()
        log.info("event published: %s", event_type)
        return True
    except Exception as exc:  # noqa: BLE001 - the broker must never break a business flow
        log.warning("event %s not published (ignored): %s", event_type, exc)
        return False


def publish_async(event_type, data, fallback=None):
    """Publish in a background thread. If it fails, call fallback() (the old HTTP path)."""
    if not enabled():
        if fallback:
            fallback()
        return

    def run():
        if not publish(event_type, data) and fallback:
            fallback()

    threading.Thread(target=run, name="event-publisher", daemon=True).start()

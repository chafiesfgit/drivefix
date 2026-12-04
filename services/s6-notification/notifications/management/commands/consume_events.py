"""Worker: read domain events from RabbitMQ and create notifications.

Run it next to the web server, as its own process:
    python manage.py consume_events

Producer -> exchange "drivefix.events" (topic) -> queue "s6.notifications" -> this worker.
A message that cannot be handled goes to the dead-letter queue "s6.notifications.dlq" so a bad
message never blocks the others and is never lost silently.
"""
import json
import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from common.events import EXCHANGE
from notifications.events import handle_event, routing_keys

log = logging.getLogger("s6.consumer")

QUEUE = "s6.notifications"
DEAD_LETTER_QUEUE = "s6.notifications.dlq"


class Command(BaseCommand):
    help = "Consume domain events from RabbitMQ and create in-app notifications (blocking worker)."

    def handle(self, *args, **options):
        if not settings.RABBITMQ_URL:
            raise CommandError("RABBITMQ_URL is empty: set it in .env to run the consumer.")
        import pika

        while True:
            try:
                self._consume(pika)
            except KeyboardInterrupt:
                self.stdout.write("Consumer stopped.")
                return
            except Exception as exc:  # noqa: BLE001 - broker restarts must not kill the worker
                log.warning("Broker connection lost (%s). Retrying in 5 s.", exc)
                time.sleep(5)

    def _consume(self, pika):
        connection = pika.BlockingConnection(pika.URLParameters(settings.RABBITMQ_URL))
        channel = connection.channel()
        channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(queue=DEAD_LETTER_QUEUE, durable=True)
        channel.queue_declare(
            queue=QUEUE,
            durable=True,
            arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": DEAD_LETTER_QUEUE},
        )
        for key in routing_keys():
            channel.queue_bind(queue=QUEUE, exchange=EXCHANGE, routing_key=key)
        channel.basic_qos(prefetch_count=10)

        def on_message(ch, method, properties, body):
            close_old_connections()
            try:
                created = handle_event(json.loads(body.decode("utf-8")))
                log.info("event %s -> %d notification(s)", method.routing_key, len(created))
                ch.basic_ack(delivery_tag=method.delivery_tag)
            except Exception as exc:  # noqa: BLE001
                log.error("event %s rejected -> dead-letter queue (%s)", method.routing_key, exc)
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

        channel.basic_consume(queue=QUEUE, on_message_callback=on_message)
        self.stdout.write(f"Waiting for events on queue {QUEUE} ...")
        channel.start_consuming()

"""Event path of S6: turn a domain event (see contract/EVENTS.md) into in-app notifications.

EVENT_MAP says, for each event type, WHO is notified (which field of the event data holds the
user id, or a list of ids) and WHICH notification type is created. The producing service never
needs to know about notifications: it only states a fact ("booking.confirmed").
"""
import uuid

from django.db import transaction
from django.utils import timezone

from .models import ProcessedEvent
from .services import create_notification

EVENT_MAP = {
    # S1 Identity
    "account.approved": [("userId", "ACCOUNT_APPROVED")],
    "account.rejected": [("userId", "ACCOUNT_REJECTED")],
    # S2 Parts
    "order.placed": [("driverId", "ORDER_PLACED"), ("supplierIds", "ORDER_PLACED")],
    "order.confirmed": [("driverId", "ORDER_CONFIRMED")],
    "order.shipped": [("driverId", "ORDER_SHIPPED")],
    "order.delivered": [("driverId", "ORDER_DELIVERED")],
    "order.cancelled": [("driverId", "ORDER_CANCELLED"), ("supplierIds", "ORDER_CANCELLED")],
    # S3 Mechanic
    "booking.requested": [("mechanicId", "BOOKING_REQUESTED")],
    "booking.confirmed": [("driverId", "BOOKING_CONFIRMED")],
    "booking.rejected": [("driverId", "BOOKING_REJECTED")],
    "booking.cancelled": [("mechanicId", "BOOKING_CANCELLED")],
    "booking.done": [("driverId", "BOOKING_DONE")],
    # S4 Towing
    "tow.assigned": [("driverId", "TOW_ASSIGNED")],
    "tow.arrived": [("driverId", "TOW_ARRIVED")],
    "tow.completed": [("driverId", "TOW_COMPLETED")],
    "tow.no_driver": [("driverId", "TOW_NO_DRIVER")],
    # S5 Payment
    "payment.paid": [("payerId", "PAYMENT_PAID")],
    "payment.failed": [("payerId", "PAYMENT_FAILED")],
}


def routing_keys():
    return sorted(EVENT_MAP)


def _recipients(value):
    items = value if isinstance(value, list) else [value]
    result = []
    for item in items:
        try:
            result.append(uuid.UUID(str(item)))
        except (ValueError, TypeError):
            continue  # not a user id: skip it
    return result


def handle_event(envelope):
    """Handle one event. Returns the list of created notifications.

    Safe to call twice with the same event: the second call creates nothing.
    Raises ValueError for a message that is not a valid envelope (the consumer then sends it to
    the dead-letter queue instead of retrying it forever).
    """
    if not isinstance(envelope, dict):
        raise ValueError("event must be a JSON object")
    try:
        event_id = uuid.UUID(str(envelope["eventId"]))
        event_type = str(envelope["type"])
    except (KeyError, ValueError):
        raise ValueError("event needs a valid eventId and a type")
    data = envelope.get("data") or {}
    if not isinstance(data, dict):
        raise ValueError("event data must be an object")

    rules = EVENT_MAP.get(event_type)
    if not rules:
        return []  # an event S6 does not care about

    variables = {k: v for k, v in data.items() if not isinstance(v, (list, dict))}
    created = []
    with transaction.atomic():
        _, is_new = ProcessedEvent.objects.get_or_create(
            event_id=event_id, defaults={"type": event_type, "processed_at": timezone.now()}
        )
        if not is_new:
            return []
        for field, notification_type in rules:
            for user_id in _recipients(data.get(field)):
                created.append(
                    create_notification(user_id, notification_type, variables, data.get("language"), strict=False)
                )
    return created

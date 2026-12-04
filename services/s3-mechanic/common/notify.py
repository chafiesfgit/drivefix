"""Calls from S3 to the other services. Everything here is best effort: a slow or stopped
service must never break a booking.

* public_user()  asks S1 for a user's name and phone (synchronous, 2 s timeout).
* emit()         announces a fact on RabbitMQ (asynchronous). If the broker is off or down,
                 the old direct HTTP call to S6 is used instead, so a notification is sent exactly once.
"""
import json
import logging
import threading
import urllib.request

from django.conf import settings

from . import events

log = logging.getLogger("s3")


def _request(url, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json", "X-Service-Key": settings.SERVICE_KEY},
    )
    with urllib.request.urlopen(request, timeout=2) as response:
        return response.status, response.read()


def public_user(user_id):
    """{'fullName': ..., 'phone': ...} from S1, or None when S1 cannot be reached."""
    try:
        status, body = _request(f"{settings.S1_URL}/users/{user_id}/public")
        return json.loads(body) if status == 200 else None
    except Exception as exc:  # noqa: BLE001 - ignore on purpose
        log.warning("S1 public profile of %s not available (ignored): %s", user_id, exc)
        return None


def _post_notification(user_id, type_, variables):
    try:
        status, _ = _request(
            f"{settings.S6_URL}/notifications",
            {"userId": str(user_id), "type": type_, "variables": variables},
        )
        log.info("POST S6 /notifications %s -> %s", type_, status)
    except Exception as exc:  # noqa: BLE001
        log.warning("S6 notification %s failed (ignored): %s", type_, exc)


def emit(event_type, data, recipient_id, notification_type, variables):
    """Publish `event_type`. Fallback when the broker cannot be used: tell S6 directly over HTTP."""
    if not settings.S6_NOTIFY and not events.enabled():
        log.info("S6_NOTIFY=false and no broker: would send %s to %s", notification_type, recipient_id)
        return

    def fallback():
        if settings.S6_NOTIFY:
            threading.Thread(
                target=_post_notification,
                args=(recipient_id, notification_type, variables),
                daemon=True,
            ).start()

    events.publish_async(event_type, data, fallback=fallback)

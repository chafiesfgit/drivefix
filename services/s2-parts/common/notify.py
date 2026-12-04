"""Calls from S2 to the other services.

* public_user()     S1: name of a user (best effort, 2 s timeout).
* create_payment()  S5: open the payment of an order (the caller decides what a failure means).
* emit()            announce an order event on RabbitMQ; without a broker, tell S6 directly over HTTP.
"""
import json
import logging
import threading
import urllib.error
import urllib.request

from django.conf import settings

from . import events

log = logging.getLogger("s2")


class UpstreamError(Exception):
    """Another service could not be reached or refused the call."""


def _request(url, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json", "X-Service-Key": settings.SERVICE_KEY},
    )
    with urllib.request.urlopen(request, timeout=3) as response:
        return response.status, response.read()


def public_user(user_id):
    """{'fullName': ..., 'phone': ...} from S1, or None."""
    try:
        status, body = _request(f"{settings.S1_URL}/users/{user_id}/public")
        return json.loads(body) if status == 200 else None
    except Exception as exc:  # noqa: BLE001 - ignore on purpose
        log.warning("S1 public profile of %s not available (ignored): %s", user_id, exc)
        return None


def create_payment(order):
    """POST S5 /payments. Returns S5's answer (it holds payUrl for SANDBOX). Raises UpstreamError."""
    payload = {
        "refType": "ORDER",
        "refId": str(order.id),
        "payerId": str(order.driver_id),
        "amount": order.total,
        "method": order.payment_method,
        "label": f"DriveFix order #{str(order.id)[:8]}",
    }
    try:
        _status, body = _request(f"{settings.S5_URL}/payments", payload)
        return json.loads(body)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise UpstreamError(f"S5 payment service: {exc}") from exc


def _post_notification(user_id, type_, variables):
    try:
        status, _ = _request(f"{settings.S6_URL}/notifications", {"userId": str(user_id), "type": type_, "variables": variables})
        log.info("POST S6 /notifications %s -> %s", type_, status)
    except Exception as exc:  # noqa: BLE001
        log.warning("S6 notification %s failed (ignored): %s", type_, exc)


def emit(event_type, data, recipients, notification_type, variables):
    """Publish `event_type`; if the broker cannot be used, notify every recipient through S6 over HTTP."""
    if not settings.S6_NOTIFY and not events.enabled():
        log.info("S6_NOTIFY=false and no broker: would send %s to %s", notification_type, recipients)
        return

    def fallback():
        if not settings.S6_NOTIFY:
            return
        for user_id in recipients:
            threading.Thread(target=_post_notification, args=(user_id, notification_type, variables), daemon=True).start()

    events.publish_async(event_type, data, fallback=fallback)

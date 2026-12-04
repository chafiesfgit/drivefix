"""Calls to other services: best effort, 2 s timeout, never block or break a payment."""
import json
import logging
import threading
import urllib.request

from django.conf import settings

from . import events

log = logging.getLogger("s5")


def _post_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "X-Service-Key": settings.SERVICE_KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            log.info("POST %s -> %s", url, response.status)
    except Exception as exc:  # ignore on purpose
        log.warning("POST %s failed (ignored): %s", url, exc)


def fire(url, payload):
    if not url:
        return
    threading.Thread(target=_post_json, args=(url, payload), daemon=True).start()


def notify_user(payment):
    """Tell the payer: payment.paid / payment.failed on RabbitMQ, or S6 notification PAYMENT_PAID / PAYMENT_FAILED
    over HTTP when there is no broker or it is down (variable: amount). Exactly one of the two paths runs."""
    kind = {"PAID": "PAYMENT_PAID", "FAILED": "PAYMENT_FAILED"}.get(payment.status)
    if not kind:
        return
    if not settings.S6_NOTIFY and not events.enabled():
        log.info("S6_NOTIFY=false and no broker: would send %s to %s", kind, payment.payer_id)
        return

    def over_http():
        if settings.S6_NOTIFY:
            fire(
                f"{settings.S6_URL}/notifications",
                {"userId": str(payment.payer_id), "type": kind, "variables": {"amount": payment.amount}},
            )

    events.publish_async(
        {"PAID": "payment.paid", "FAILED": "payment.failed"}[payment.status],
        {
            "paymentId": str(payment.id),
            "payerId": str(payment.payer_id),
            "refType": payment.ref_type,
            "refId": str(payment.ref_id),
            "amount": payment.amount,
            "method": payment.method,
        },
        fallback=over_http,
    )


def callback_owner(payment):
    """Tell S2 (order) or S4 (tow) that the payment changed (PAID or FAILED).
    S2 contract: POST /internal/payments/{orderId}/result  body {status}
    S4: same shape for now (to confirm with its owner)."""
    if payment.status not in ("PAID", "FAILED"):
        return
    base = settings.S2_URL if payment.ref_type == "ORDER" else settings.S4_URL
    if not base:
        return
    fire(
        f"{base}/internal/payments/{payment.ref_id}/result",
        {"status": payment.status},
    )

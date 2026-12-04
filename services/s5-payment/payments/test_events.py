"""payment.paid / payment.failed: published when a broker is configured, otherwise S6 is called over HTTP."""
import uuid
from unittest import mock

from django.test import TestCase, override_settings

from common.notify import notify_user
from payments.models import Payment


def run_now(target, args=(), name=None, daemon=None):
    return mock.Mock(start=lambda: target(*args))


@override_settings(S6_NOTIFY=True, S6_URL="http://s6/api/v1", RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
class PaymentEventTests(TestCase):
    def payment(self, status="PAID"):
        return Payment.objects.create(ref_type="ORDER", ref_id=uuid.uuid4(), payer_id=uuid.uuid4(), amount=5000, method="SANDBOX", status=status)

    def call(self, payment, published=True):
        with mock.patch("common.events.publish", return_value=published) as publish, \
                mock.patch("threading.Thread", side_effect=run_now), \
                mock.patch("common.notify._post_json") as http:
            notify_user(payment)
        return publish, http

    def test_paid_is_published_once_and_http_is_not_used(self):
        payment = self.payment("PAID")
        publish, http = self.call(payment)
        publish.assert_called_once()
        event_type, data = publish.call_args.args
        self.assertEqual(event_type, "payment.paid")
        self.assertEqual((data["payerId"], data["amount"], data["refType"]), (str(payment.payer_id), 5000, "ORDER"))
        http.assert_not_called()

    def test_failed_uses_its_own_event(self):
        publish, _ = self.call(self.payment("FAILED"))
        self.assertEqual(publish.call_args.args[0], "payment.failed")

    def test_broker_down_falls_back_to_one_http_call(self):
        payment = self.payment("PAID")
        publish, http = self.call(payment, published=False)
        publish.assert_called_once()
        http.assert_called_once()
        url, body = http.call_args.args
        self.assertEqual(url, "http://s6/api/v1/notifications")
        self.assertEqual((body["type"], body["userId"], body["variables"]), ("PAYMENT_PAID", str(payment.payer_id), {"amount": 5000}))

    @override_settings(RABBITMQ_URL="")
    def test_without_a_broker_http_is_used_as_before(self):
        publish, http = self.call(self.payment("PAID"))
        publish.assert_not_called()
        http.assert_called_once()

    def test_pending_and_refunded_notify_nobody(self):
        for status in ("PENDING", "REFUNDED"):
            publish, http = self.call(self.payment(status))
            publish.assert_not_called()
            http.assert_not_called()

    @override_settings(S6_NOTIFY=False, RABBITMQ_URL="")
    def test_everything_off_does_nothing(self):
        publish, http = self.call(self.payment("PAID"))
        publish.assert_not_called()
        http.assert_not_called()

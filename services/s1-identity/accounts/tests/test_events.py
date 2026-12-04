"""Account events on RabbitMQ: published when a broker is configured, HTTP to S6 otherwise or when the broker is down."""
import contextlib
import io
from unittest import mock

from django.test import TestCase, override_settings

from accounts.models import User
from accounts.notify import notify


def run_now(target, args=(), name=None, daemon=None):
    return mock.Mock(start=lambda: target(*args))


@override_settings(S6_NOTIFY=True, S6_ASYNC=False, RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
class AccountEventTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(phone="0771112299", password="Password123", full_name="X", role="MECHANIC", language="ar")

    def call(self, type_, variables=None, published=True):
        with mock.patch("common.events.publish", return_value=published) as publish, \
                mock.patch("threading.Thread", side_effect=run_now), \
                mock.patch("accounts.notify._post", return_value=True) as http, \
                contextlib.redirect_stdout(io.StringIO()):
            notify(self.user, type_, variables or {})
        return publish, http

    def test_approval_is_published_and_http_is_not_used(self):
        publish, http = self.call("ACCOUNT_APPROVED")
        publish.assert_called_once()
        event_type, data = publish.call_args.args
        self.assertEqual(event_type, "account.approved")
        self.assertEqual((data["userId"], data["language"]), (str(self.user.id), "ar"))
        http.assert_not_called()

    def test_rejection_carries_the_reason(self):
        publish, _ = self.call("ACCOUNT_REJECTED", {"reason": "Documents unreadable"})
        self.assertEqual(publish.call_args.args[0], "account.rejected")
        self.assertEqual(publish.call_args.args[1]["reason"], "Documents unreadable")

    def test_broker_down_falls_back_to_http_once(self):
        publish, http = self.call("ACCOUNT_APPROVED", published=False)
        publish.assert_called_once()
        self.assertEqual(http.call_count, 1)
        self.assertEqual(http.call_args.args[1]["type"], "ACCOUNT_APPROVED")

    def test_otp_never_waits_for_the_broker(self):
        publish, http = self.call("OTP_SIGNUP", {"code": "123456", "minutes": 5})
        publish.assert_not_called()
        self.assertEqual([c.args[0] for c in http.call_args_list], ["/notifications", "/sms"])

    @override_settings(RABBITMQ_URL="")
    def test_without_a_broker_nothing_is_published(self):
        publish, http = self.call("ACCOUNT_APPROVED")
        publish.assert_not_called()
        self.assertEqual(http.call_count, 1)

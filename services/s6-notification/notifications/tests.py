import json
import time
import uuid

import jwt
from django.test import Client, TestCase, override_settings

from notifications.events import EVENT_MAP, handle_event
from notifications.models import Notification, ProcessedEvent, SmsLog, Template

SECRET = "test-secret"
KEY = "test-key"


def make_token(role, sub=None, approved=True, secret=SECRET, expires_in=3600):
    claims = {"sub": sub or str(uuid.uuid4()), "role": role, "approved": approved, "exp": int(time.time()) + expires_in}
    return jwt.encode(claims, secret, algorithm="HS256")


@override_settings(JWT_SECRET=SECRET, SERVICE_KEY=KEY, RABBITMQ_URL="")
class NotificationApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = str(uuid.uuid4())

    def auth(self, role="DRIVER", sub=None, **kw):
        return {"HTTP_AUTHORIZATION": "Bearer " + make_token(role, sub or self.user, **kw)}

    def create(self, body, key=KEY):
        headers = {"HTTP_X_SERVICE_KEY": key} if key else {}
        return self.client.post("/api/v1/notifications", data=json.dumps(body), content_type="application/json", **headers)

    # ---- health
    def test_health_without_token(self):
        for url in ("/health", "/api/v1/health"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json(), {"status": "ok"})

    def test_unknown_route_is_json_404(self):
        r = self.client.get("/api/v1/nope")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "NOT_FOUND")

    # ---- POST /notifications (service key)
    def test_create_requires_service_key(self):
        self.assertEqual(self.create({"userId": self.user, "type": "OTP_CODE"}, key=None).status_code, 401)
        self.assertEqual(self.create({"userId": self.user, "type": "OTP_CODE"}, key="wrong").status_code, 401)

    def test_create_from_template_in_each_language(self):
        expected = {"en": "Your DriveFix code is 123456", "fr": "Votre code DriveFix est 123456", "ar": "123456"}
        for lang, text in expected.items():
            r = self.create({"userId": self.user, "type": "OTP_CODE", "variables": {"code": "123456"}, "language": lang})
            self.assertEqual(r.status_code, 201, r.content)
            self.assertIn(text, r.json()["body"])
            self.assertFalse(r.json()["read"])

    def test_missing_variable_is_400(self):
        r = self.create({"userId": self.user, "type": "OTP_CODE", "variables": {}})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(r.json()["error"]["field"], "variables")

    def test_validation_errors(self):
        self.assertEqual(self.create({"type": "OTP_CODE"}).status_code, 400)
        self.assertEqual(self.create({"userId": "nope", "type": "OTP_CODE"}).status_code, 400)
        self.assertEqual(self.create({"userId": self.user}).status_code, 400)
        self.assertEqual(self.create({"userId": self.user, "type": "X", "language": "de"}).status_code, 400)
        self.assertEqual(self.create({"userId": self.user, "type": "X", "variables": []}).status_code, 400)

    def test_database_template_wins_over_built_in(self):
        Template.objects.create(type="OTP_CODE", language="en", title="Custom", body="Code {{code}}!")
        r = self.create({"userId": self.user, "type": "OTP_CODE", "variables": {"code": "9"}, "language": "en"})
        self.assertEqual((r.json()["title"], r.json()["body"]), ("Custom", "Code 9!"))

    def test_language_falls_back_to_english_then_unknown_type_is_kept(self):
        Template.objects.create(type="ONLY_EN", language="en", title="T", body="B")
        r = self.create({"userId": self.user, "type": "ONLY_EN", "language": "ar"})
        self.assertEqual(r.json()["title"], "T")
        r = self.create({"userId": self.user, "type": "BRAND_NEW", "variables": {"a": 1}})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["title"], "BRAND_NEW")

    # ---- reading
    def test_list_is_own_only_newest_first_and_paged(self):
        other = str(uuid.uuid4())
        for i in range(3):
            self.create({"userId": self.user, "type": "PAYMENT_PAID", "variables": {"amount": i}})
        self.create({"userId": other, "type": "PAYMENT_PAID", "variables": {"amount": 99}})
        r = self.client.get("/api/v1/notifications?pageSize=2", **self.auth())
        body = r.json()
        self.assertEqual((body["total"], body["page"], body["pageSize"], len(body["items"])), (3, 1, 2, 2))
        self.assertIn("de 2 DA", body["items"][0]["body"])  # newest first (default language fr)
        self.assertTrue(all(i["userId"] == self.user for i in body["items"]))

    def test_unread_filter_count_and_read(self):
        ids = [self.create({"userId": self.user, "type": "PAYMENT_PAID", "variables": {"amount": 1}}).json()["id"] for _ in range(2)]
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count", **self.auth()).json(), {"count": 2})
        r = self.client.patch(f"/api/v1/notifications/{ids[0]}/read", **self.auth())
        self.assertEqual((r.status_code, r.json()["read"]), (200, True))
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count", **self.auth()).json(), {"count": 1})
        unread = self.client.get("/api/v1/notifications?unread=true", **self.auth()).json()
        self.assertEqual([i["id"] for i in unread["items"]], [ids[1]])
        self.assertEqual(self.client.get("/api/v1/notifications?unread=maybe", **self.auth()).status_code, 400)

    def test_read_all_returns_204(self):
        for _ in range(2):
            self.create({"userId": self.user, "type": "PAYMENT_PAID", "variables": {"amount": 1}})
        self.assertEqual(self.client.post("/api/v1/notifications/read-all", **self.auth()).status_code, 204)
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count", **self.auth()).json(), {"count": 0})

    def test_other_users_notification_is_403_and_unknown_is_404(self):
        nid = self.create({"userId": self.user, "type": "PAYMENT_PAID", "variables": {"amount": 1}}).json()["id"]
        r = self.client.patch(f"/api/v1/notifications/{nid}/read", **self.auth(sub=str(uuid.uuid4())))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "FORBIDDEN"))
        self.assertEqual(self.client.patch(f"/api/v1/notifications/{uuid.uuid4()}/read", **self.auth()).status_code, 404)
        self.assertEqual(self.client.patch("/api/v1/notifications/not-a-uuid/read", **self.auth()).status_code, 404)

    def test_reading_needs_a_valid_token(self):
        self.assertEqual(self.client.get("/api/v1/notifications").status_code, 401)
        bad = {"HTTP_AUTHORIZATION": "Bearer " + make_token("DRIVER", secret="other")}
        self.assertEqual(self.client.get("/api/v1/notifications", **bad).status_code, 401)
        expired = {"HTTP_AUTHORIZATION": "Bearer " + make_token("DRIVER", expires_in=-10)}
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count", **expired).status_code, 401)

    # ---- sms
    def test_sms_requires_key_validates_and_is_logged(self):
        def sms(body, key=KEY):
            h = {"HTTP_X_SERVICE_KEY": key} if key else {}
            return self.client.post("/api/v1/sms", data=json.dumps(body), content_type="application/json", **h)

        self.assertEqual(sms({"phone": "0555", "text": "hi"}, key=None).status_code, 401)
        self.assertEqual(sms({"phone": "0555"}).status_code, 400)
        r = sms({"phone": "0555000002", "text": "Your code is 123456"})
        self.assertEqual((r.status_code, r.json()["status"]), (200, "SENT"))
        self.assertEqual(SmsLog.objects.get().text, "Your code is 123456")

    def test_sms_log_is_admin_only(self):
        SmsLog.objects.create(phone="0555", text="code 1")
        self.assertEqual(self.client.get("/api/v1/admin/sms-log", **self.auth("DRIVER")).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/sms-log").status_code, 401)
        r = self.client.get("/api/v1/admin/sms-log", **self.auth("ADMIN"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["items"][0]["text"], "code 1")
        self.assertEqual(r.json()["total"], 1)


@override_settings(RABBITMQ_URL="", DEFAULT_LANGUAGE="en")
class EventHandlingTests(TestCase):
    def event(self, type_, data, event_id=None):
        return {"eventId": event_id or str(uuid.uuid4()), "type": type_, "occurredAt": "2026-12-01T10:00:00Z", "source": "test", "data": data}

    def test_booking_confirmed_notifies_the_driver(self):
        driver, mech = str(uuid.uuid4()), str(uuid.uuid4())
        created = handle_event(self.event("booking.confirmed", {"driverId": driver, "mechanicId": mech, "bookingId": "b1", "date": "2026-12-05"}))
        self.assertEqual(len(created), 1)
        self.assertEqual(str(created[0].user_id), driver)
        self.assertEqual(created[0].type, "BOOKING_CONFIRMED")
        self.assertIn("2026-12-05", created[0].body)

    def test_order_placed_notifies_driver_and_every_supplier(self):
        driver, s1, s2 = (str(uuid.uuid4()) for _ in range(3))
        created = handle_event(self.event("order.placed", {"orderId": "o1", "driverId": driver, "supplierIds": [s1, s2]}))
        self.assertEqual({str(n.user_id) for n in created}, {driver, s1, s2})

    def test_same_event_twice_creates_one_notification(self):
        driver = str(uuid.uuid4())
        ev = self.event("payment.paid", {"payerId": driver, "amount": 5000})
        self.assertEqual(len(handle_event(ev)), 1)
        self.assertEqual(handle_event(ev), [])
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(ProcessedEvent.objects.count(), 1)

    def test_unknown_event_is_ignored_and_bad_envelope_raises(self):
        self.assertEqual(handle_event(self.event("something.else", {})), [])
        with self.assertRaises(ValueError):
            handle_event({"type": "payment.paid"})
        with self.assertRaises(ValueError):
            handle_event("not an object")

    def test_missing_variable_does_not_fail_on_the_event_path(self):
        created = handle_event(self.event("account.rejected", {"userId": str(uuid.uuid4())}))
        self.assertEqual(len(created), 1)

    def test_every_mapped_notification_type_has_a_template(self):
        from notifications.services import find_template

        for rules in EVENT_MAP.values():
            for _, notification_type in rules:
                self.assertIsNotNone(find_template(notification_type, "ar"), notification_type)

"""S4 announces tow.* facts on RabbitMQ. It never calls S6 itself, and does nothing without a broker."""
import uuid
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from towing.models import TowDriver
from towing.tests.test_api import API, DRIVER, TOW1, TOW2, token

EXTRA_TOW_DRIVER = "00000000-0000-4000-8000-000000000012"


@override_settings(RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
class TowEventTests(TestCase):
    def setUp(self):
        call_command("seed", "--reset", verbosity=0)
        self.client = APIClient()
        patcher = mock.patch("common.events.publish_async")
        self.publish = patcher.start()
        self.addCleanup(patcher.stop)

    def auth(self, sub, role="DRIVER"):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token(sub, role)}")

    def published(self):
        return [(c.args[0], c.args[1]) for c in self.publish.call_args_list]

    def sos(self, **extra):
        body = {"pickupLat": 36.7372, "pickupLng": 3.0865, "urgency": "URGENT", "pickupAddress": "Alger", **extra}
        return self.client.post(f"{API}/tows", body, format="json")

    def accept_first_offer(self):
        self.auth(TOW1, "TOW_DRIVER")
        offer = self.client.get(f"{API}/tow-drivers/me/offer").json()
        self.client.post(f"{API}/tow-offers/{offer['id']}/accept")

    def test_assignment_and_status_changes_are_announced_for_the_requesting_driver(self):
        self.auth(DRIVER)
        tow = self.sos().json()
        self.accept_first_offer()
        for status in ("EN_ROUTE", "ARRIVED", "COMPLETED"):
            self.client.patch(f"{API}/tows/{tow['id']}/status", {"status": status}, format="json")
        self.assertEqual([n for n, _ in self.published()], ["tow.assigned", "tow.arrived", "tow.completed"])  # EN_ROUTE tells nobody
        data = self.published()[0][1]
        self.assertEqual((data["driverId"], data["towDriverId"], data["towId"]), (DRIVER, TOW1, tow["id"]))

    def test_no_driver_is_announced(self):
        TowDriver.objects.create(user_id=uuid.UUID(EXTRA_TOW_DRIVER), plate="003", truck_type="Hook",
                                 available=True, lat=36.74, lng=3.07)
        self.auth(DRIVER)
        tow = self.sos().json()
        for _ in range(3):  # every tow driver declines in turn
            for driver_id in (TOW1, TOW2, EXTRA_TOW_DRIVER):
                self.auth(driver_id, "TOW_DRIVER")
                offer = self.client.get(f"{API}/tow-drivers/me/offer")
                if offer.status_code == 200:
                    self.client.post(f"{API}/tow-offers/{offer.json()['id']}/decline")
                    break
        data = dict(self.published())["tow.no_driver"]
        self.assertEqual((data["driverId"], data["towId"]), (DRIVER, tow["id"]))

    def test_guest_request_has_no_recipient(self):
        guest = self.sos(guestPhone="0555000099")
        self.assertEqual(guest.status_code, 201, guest.content)
        self.accept_first_offer()
        self.assertIsNone(dict(self.published())["tow.assigned"]["driverId"])  # S6 skips it: nobody to notify

import json
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import jwt
from django.test import Client, TestCase, override_settings

from mechanics import slots
from mechanics.models import Booking, MechanicProfile, Review, Service

SECRET = "test-secret"


def token(role, sub, approved=True, secret=SECRET):
    claims = {"sub": str(sub), "role": role, "approved": approved, "exp": int(time.time()) + 3600}
    return jwt.encode(claims, secret, algorithm="HS256")


def next_weekday(weekday, weeks=1):
    """A future date with the given weekday (mon=0 ... sun=6), at least `weeks` weeks away."""
    d = date.today() + timedelta(weeks=weeks)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d


class SlotLogicTests(TestCase):
    def test_default_week_is_open_except_friday(self):
        monday, friday = next_weekday(0), next_weekday(4)
        self.assertEqual(slots.free_slots(monday, {}, 60, [])[:2], ["08:00", "09:00"])
        self.assertEqual(slots.free_slots(friday, {}, 60, []), [])

    def test_profile_hours_are_used(self):
        monday = next_weekday(0)
        result = slots.free_slots(monday, {"sat-thu": "08:30-10:30"}, 60, [])
        self.assertEqual(result, ["08:30", "09:30"])

    def test_day_range_wraps_over_the_weekend_and_unlisted_days_are_closed(self):
        hours = {"sat-thu": "08:00-12:00"}
        self.assertTrue(slots.free_slots(next_weekday(5), hours, 60, []))  # saturday
        self.assertTrue(slots.free_slots(next_weekday(6), hours, 60, []))  # sunday
        self.assertEqual(slots.free_slots(next_weekday(4), hours, 60, []), [])  # friday

    def test_slot_must_end_before_closing_and_never_overlap(self):
        monday = next_weekday(0)
        busy = [(9 * 60, 10 * 60)]
        result = slots.free_slots(monday, {"mon": "08:00-11:00"}, 60, busy)
        self.assertEqual(result, ["08:00", "10:00"])

    def test_past_slots_are_hidden_today(self):
        monday = next_weekday(0)
        self.assertNotIn("08:00", slots.free_slots(monday, {}, 60, [], now_minutes=8 * 60))
        self.assertIn("09:00", slots.free_slots(monday, {}, 60, [], now_minutes=8 * 60))

    def test_validators(self):
        self.assertTrue(slots.valid_time("09:30"))
        self.assertFalse(slots.valid_time("9:30"))
        self.assertFalse(slots.valid_time("24:00"))
        self.assertTrue(slots.valid_working_hours("sat-thu", "08:00-17:00"))
        self.assertFalse(slots.valid_working_hours("sat-thu", "17:00-08:00"))
        self.assertFalse(slots.valid_working_hours("someday", "08:00-17:00"))


@override_settings(JWT_SECRET=SECRET, SERVICE_KEY="k", RABBITMQ_URL="", S6_NOTIFY=False, S1_URL="http://127.0.0.1:9/api/v1")
class MechanicApiTests(TestCase):
    def setUp(self):
        self.c = Client()
        self.driver, self.other_driver, self.mech, self.mech2 = (uuid.uuid4() for _ in range(4))
        self.profile = MechanicProfile.objects.create(
            user_id=self.mech, garage_name="Garage A", wilaya="16", specialties=["Brakes", "Engine"],
            offers_mobile=True, base_rating=4.5,
        )
        MechanicProfile.objects.create(user_id=self.mech2, garage_name="Garage B", wilaya="35", specialties=["AC"], base_rating=3.0)
        self.oil = Service.objects.create(mechanic=self.profile, name="Oil change", price=1800, duration_min=30)
        self.brakes = Service.objects.create(mechanic=self.profile, name="Brakes", price=2500, duration_min=60)
        self.monday = next_weekday(0).isoformat()

    def auth(self, role, sub, **kw):
        return {"HTTP_AUTHORIZATION": "Bearer " + token(role, sub, **kw)}

    def post(self, url, body, who=None):
        who = who or self.auth("DRIVER", self.driver)
        return self.c.post(url, data=json.dumps(body), content_type="application/json", **who)

    def patch(self, url, body, who):
        return self.c.patch(url, data=json.dumps(body), content_type="application/json", **who)

    def book(self, start="09:00", service=None, **extra):
        body = {"mechanicId": str(self.mech), "serviceId": str((service or self.oil).id), "date": self.monday, "startTime": start}
        body.update(extra)
        return self.post("/api/v1/bookings", body)

    # ---- public catalogue
    def test_health_and_unknown_route(self):
        self.assertEqual(self.c.get("/health").json(), {"status": "ok"})
        r = self.c.get("/api/v1/nothing")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "NOT_FOUND"))

    def test_list_filters_and_order(self):
        body = self.c.get("/api/v1/mechanics").json()
        self.assertEqual([m["garageName"] for m in body["items"]], ["Garage A", "Garage B"])  # best rated first
        self.assertEqual(body["total"], 2)
        names = lambda q: [m["garageName"] for m in self.c.get("/api/v1/mechanics" + q).json()["items"]]
        self.assertEqual(names("?wilaya=35"), ["Garage B"])
        self.assertEqual(names("?specialty=Brakes"), ["Garage A"])
        self.assertEqual(names("?atClient=true"), ["Garage A"])
        self.assertEqual(names("?minRating=4"), ["Garage A"])
        self.assertEqual(self.c.get("/api/v1/mechanics?minRating=x").status_code, 400)
        self.assertEqual(self.c.get("/api/v1/mechanics?pageSize=500").status_code, 400)

    def test_detail_shows_only_active_services(self):
        self.brakes.active = False
        self.brakes.save()
        body = self.c.get(f"/api/v1/mechanics/{self.mech}").json()
        self.assertEqual([s["name"] for s in body["services"]], ["Oil change"])
        self.assertEqual(body["profile"]["rating"], 4.5)
        self.assertEqual(self.c.get(f"/api/v1/mechanics/{uuid.uuid4()}").status_code, 404)
        self.assertEqual(self.c.get("/api/v1/mechanics/not-a-uuid").status_code, 404)

    def test_slots_default_duration_and_service_duration(self):
        r = self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date={self.monday}").json()
        self.assertEqual(r["slots"][:3], ["08:00", "08:30", "09:00"])  # shortest service = 30 min
        r = self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date={self.monday}&serviceId={self.brakes.id}").json()
        self.assertEqual(r["slots"][:2], ["08:00", "09:00"])
        self.assertEqual(self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date=bad").status_code, 400)
        self.assertEqual(self.c.get(f"/api/v1/mechanics/{uuid.uuid4()}/slots").status_code, 404)
        past = (date.today() - timedelta(days=3)).isoformat()
        self.assertEqual(self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date={past}").json()["slots"], [])

    # ---- mechanic profile and services
    def test_profile_upsert_and_validation(self):
        who = self.auth("MECHANIC", self.mech2)
        put = lambda body, w=who: self.c.put("/api/v1/mechanics/me", data=json.dumps(body), content_type="application/json", **w)
        self.assertEqual(put({"wilaya": "35"}).status_code, 400)
        self.assertEqual(put({"garageName": "New name", "wilaya": "35", "workingHours": {"sat-thu": "17:00-08:00"}}).status_code, 400)
        r = put({"garageName": "New name", "wilaya": "35", "specialties": ["AC", "Electrical"], "offersMobile": True, "workingHours": {"sat-thu": "08:00-16:00"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["garageName"], r.json()["offersMobile"]), ("New name", True))
        self.assertEqual(MechanicProfile.objects.count(), 2)  # updated, not duplicated
        self.assertEqual(put({"garageName": "x", "wilaya": "16"}, self.auth("DRIVER", self.driver)).status_code, 403)
        pending = self.auth("MECHANIC", uuid.uuid4(), approved=False)
        r = put({"garageName": "x", "wilaya": "16"}, pending)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "NOT_APPROVED"))
        self.assertEqual(self.c.put("/api/v1/mechanics/me", data="{}", content_type="application/json").status_code, 401)

    def test_service_crud_and_ownership(self):
        who = self.auth("MECHANIC", self.mech)
        r = self.post("/api/v1/mechanics/me/services", {"name": "Tyres", "price": 900, "durationMin": 45}, who)
        self.assertEqual(r.status_code, 201)
        sid = r.json()["id"]
        self.assertTrue(r.json()["active"])
        for bad in ({"name": "", "price": 1, "durationMin": 1}, {"name": "x", "price": 0, "durationMin": 1}, {"name": "x", "price": 1.5, "durationMin": 1}, {"name": "x", "price": 1, "durationMin": "a"}):
            self.assertEqual(self.post("/api/v1/mechanics/me/services", bad, who).status_code, 400)
        self.assertEqual(len(self.c.get("/api/v1/mechanics/me/services", **who).json()["items"]), 3)
        r = self.patch(f"/api/v1/mechanics/me/services/{sid}", {"price": 1000, "active": False}, who)
        self.assertEqual((r.json()["price"], r.json()["active"]), (1000, False))
        self.assertEqual(self.patch(f"/api/v1/mechanics/me/services/{sid}", {"active": "no"}, who).status_code, 400)
        other = self.auth("MECHANIC", self.mech2)
        self.assertEqual(self.patch(f"/api/v1/mechanics/me/services/{sid}", {"price": 5}, other).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/mechanics/me/services/{sid}", **other).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/mechanics/me/services/{sid}", **who).status_code, 204)
        self.assertEqual(self.c.get("/api/v1/mechanics/me/services", **self.auth("DRIVER", self.driver)).status_code, 403)

    def test_service_needs_a_profile(self):
        r = self.post("/api/v1/mechanics/me/services", {"name": "x", "price": 1, "durationMin": 1}, self.auth("MECHANIC", uuid.uuid4()))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "BUSINESS_RULE"))

    # ---- booking creation
    def test_booking_created_and_slot_is_then_taken(self):
        r = self.book("09:00")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["status"], body["price"], body["serviceName"], body["garageName"]), ("PENDING", 1800, "Oil change", "Garage A"))
        free = self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date={self.monday}").json()["slots"]
        self.assertNotIn("09:00", free)
        self.assertIn("09:30", free)
        r = self.book("09:00")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "SLOT_TAKEN"))
        # a 60 minute service starting at 08:30 would overlap the 09:00 booking
        self.assertEqual(self.book("08:30", service=self.brakes).status_code, 409)

    def test_booking_validation(self):
        self.assertEqual(self.book("9:00").status_code, 400)
        self.assertEqual(self.book("09:00", date="2026-13-40").status_code, 400)
        self.assertEqual(self.book("09:00", date=(date.today() - timedelta(days=1)).isoformat()).status_code, 400)
        self.assertEqual(self.book("09:00", place="MOON").status_code, 400)
        self.assertEqual(self.book("09:00", mechanicId="nope").status_code, 400)
        self.assertEqual(self.book("09:00", serviceId=str(uuid.uuid4())).status_code, 404)
        self.assertEqual(self.book("20:00").status_code, 409)  # after closing time: not a free slot
        friday = next_weekday(4).isoformat()
        self.assertEqual(self.book("09:00", date=friday).status_code, 409)

    def test_at_client_rules(self):
        r = self.book("09:00", place="AT_CLIENT")
        self.assertEqual((r.status_code, r.json()["error"]["field"]), (400, "clientAddress"))
        r = self.book("09:00", place="AT_CLIENT", clientAddress="Rue 1, Alger")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["clientAddress"], "Rue 1, Alger")
        Service.objects.create(mechanic=MechanicProfile.objects.get(pk=self.mech2), name="AC", price=100, duration_min=30)
        svc = Service.objects.get(name="AC")
        r = self.post("/api/v1/bookings", {"mechanicId": str(self.mech2), "serviceId": str(svc.id), "date": self.monday, "startTime": "09:00", "place": "AT_CLIENT", "clientAddress": "x"})
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "BUSINESS_RULE"))

    def test_only_drivers_can_book_and_a_token_is_needed(self):
        body = {"mechanicId": str(self.mech), "serviceId": str(self.oil.id), "date": self.monday, "startTime": "09:00"}
        self.assertEqual(self.post("/api/v1/bookings", body, self.auth("MECHANIC", self.mech)).status_code, 403)
        self.assertEqual(self.c.post("/api/v1/bookings", data=json.dumps(body), content_type="application/json").status_code, 401)

    def test_driver_contact_is_a_snapshot_taken_from_s1(self):
        with mock.patch("common.notify.public_user", return_value={"fullName": "Karim Benali", "phone": "0555000002"}):
            r = self.book("10:00")
        self.assertEqual((r.json()["driverName"], r.json()["driverPhone"]), ("Karim Benali", "0555000002"))
        # S1 unreachable (S1_URL points to a closed port): the booking is still created, only the name is missing
        r = self.book("11:00")
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("driverName", r.json())

    # ---- listing and status flow
    def test_lists_are_private_to_each_side_and_filter_by_status(self):
        self.book("09:00")
        self.post("/api/v1/bookings", {"mechanicId": str(self.mech), "serviceId": str(self.oil.id), "date": self.monday, "startTime": "10:00"}, self.auth("DRIVER", self.other_driver))
        mine = self.c.get("/api/v1/bookings", **self.auth("DRIVER", self.driver)).json()
        self.assertEqual(mine["total"], 1)
        theirs = self.c.get("/api/v1/bookings", **self.auth("MECHANIC", self.mech)).json()
        self.assertEqual(theirs["total"], 2)
        self.assertEqual(self.c.get("/api/v1/bookings?status=DONE", **self.auth("MECHANIC", self.mech)).json()["total"], 0)
        self.assertEqual(self.c.get("/api/v1/bookings?status=PENDING,DONE", **self.auth("MECHANIC", self.mech)).json()["total"], 2)
        self.assertEqual(self.c.get("/api/v1/bookings?status=NOPE", **self.auth("MECHANIC", self.mech)).status_code, 400)
        self.assertEqual(self.c.get("/api/v1/bookings").status_code, 401)

    def test_full_flow_confirm_start_done_review(self):
        bid = self.book("09:00").json()["id"]
        m, d = self.auth("MECHANIC", self.mech), self.auth("DRIVER", self.driver)
        url = f"/api/v1/bookings/{bid}/status"
        self.assertEqual(self.patch(url, {"status": "DONE"}, m).status_code, 409)
        for step in ("CONFIRMED", "IN_PROGRESS", "DONE"):
            r = self.patch(url, {"status": step}, m)
            self.assertEqual((r.status_code, r.json()["status"]), (200, step))
        self.assertEqual(self.patch(url, {"status": "CONFIRMED"}, m).status_code, 409)  # nothing after DONE
        review = f"/api/v1/bookings/{bid}/review"
        self.assertEqual(self.post(review, {"rating": 6}, d).status_code, 400)
        self.assertEqual(self.post(review, {"rating": 4.5}, d).status_code, 400)
        r = self.post(review, {"rating": 5, "comment": "Great"}, d)
        self.assertEqual((r.status_code, r.json()["rating"]), (201, 5))
        r = self.post(review, {"rating": 1}, d)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "ALREADY_REVIEWED"))
        # the average now comes from the real review, not from the demo rating
        detail = self.c.get(f"/api/v1/mechanics/{self.mech}").json()
        self.assertEqual((detail["profile"]["rating"], detail["profile"]["reviewsCount"]), (5.0, 1))
        self.assertEqual(detail["reviews"][0]["comment"], "Great")

    def test_status_permissions(self):
        bid = self.book("09:00").json()["id"]
        url = f"/api/v1/bookings/{bid}/status"
        d, m = self.auth("DRIVER", self.driver), self.auth("MECHANIC", self.mech)
        self.assertEqual(self.patch(url, {"status": "CONFIRMED"}, d).status_code, 403)  # drivers can only cancel
        self.assertEqual(self.patch(url, {"status": "CANCELLED"}, m).status_code, 403)  # mechanics reject instead
        self.assertEqual(self.patch(url, {"status": "CONFIRMED"}, self.auth("MECHANIC", self.mech2)).status_code, 403)
        self.assertEqual(self.patch(url, {"status": "CONFIRMED"}, self.auth("DRIVER", self.other_driver)).status_code, 403)
        self.assertEqual(self.patch(url, {"status": "FLYING"}, m).status_code, 400)
        self.assertEqual(self.patch(f"/api/v1/bookings/{uuid.uuid4()}/status", {"status": "CONFIRMED"}, m).status_code, 404)
        self.assertEqual(self.patch(url, {"status": "REJECTED"}, m).json()["status"], "REJECTED")
        # a rejected booking frees its slot again
        self.assertIn("09:00", self.c.get(f"/api/v1/mechanics/{self.mech}/slots?date={self.monday}").json()["slots"])

    def test_cancel_rule_two_hours(self):
        bid = self.book("09:00").json()["id"]
        d = self.auth("DRIVER", self.driver)
        url = f"/api/v1/bookings/{bid}/status"
        booking = Booking.objects.get(pk=bid)
        tz = timezone(timedelta(hours=1))
        soon = datetime.now(tz) + timedelta(minutes=90)
        booking.date, booking.start_time = soon.date(), soon.strftime("%H:%M")
        booking.save()
        r = self.patch(url, {"status": "CANCELLED"}, d)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "TOO_LATE"))
        later = datetime.now(tz) + timedelta(hours=3)
        booking.date, booking.start_time = later.date(), later.strftime("%H:%M")
        booking.save()
        self.assertEqual(self.patch(url, {"status": "CANCELLED"}, d).json()["status"], "CANCELLED")

    def test_review_rules(self):
        bid = self.book("09:00").json()["id"]
        d = self.auth("DRIVER", self.driver)
        r = self.post(f"/api/v1/bookings/{bid}/review", {"rating": 5}, d)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "BUSINESS_RULE"))
        Booking.objects.filter(pk=bid).update(status="DONE")
        self.assertEqual(self.post(f"/api/v1/bookings/{bid}/review", {"rating": 5}, self.auth("DRIVER", self.other_driver)).status_code, 404)
        self.assertEqual(self.post(f"/api/v1/bookings/{bid}/review", {"rating": 5}, self.auth("MECHANIC", self.mech)).status_code, 403)
        self.assertEqual(Review.objects.count(), 0)

    def test_deleting_a_service_keeps_past_bookings(self):
        bid = self.book("09:00").json()["id"]
        self.c.delete(f"/api/v1/mechanics/me/services/{self.oil.id}", **self.auth("MECHANIC", self.mech))
        booking = self.c.get("/api/v1/bookings", **self.auth("DRIVER", self.driver)).json()["items"][0]
        self.assertEqual((booking["id"], booking["serviceName"], booking["price"]), (bid, "Oil change", 1800))
        self.assertIsNone(booking["serviceId"])


@override_settings(JWT_SECRET=SECRET, SERVICE_KEY="k", RABBITMQ_URL="", S6_NOTIFY=True, S1_URL="http://127.0.0.1:9/api/v1")
class NotificationFlowTests(TestCase):
    """Booking changes must reach S6 exactly once: over HTTP when no broker is configured."""

    def setUp(self):
        self.c = Client()
        self.driver, self.mech = uuid.uuid4(), uuid.uuid4()
        profile = MechanicProfile.objects.create(user_id=self.mech, garage_name="G", wilaya="16")
        self.svc = Service.objects.create(mechanic=profile, name="Oil", price=100, duration_min=30)
        self.monday = next_weekday(0).isoformat()

    def hdr(self, role, sub):
        return {"HTTP_AUTHORIZATION": "Bearer " + token(role, sub)}

    def test_http_fallback_sends_the_right_notifications(self):
        sent = []
        with mock.patch("threading.Thread") as thread, mock.patch("common.notify.public_user", return_value=None):
            thread.side_effect = lambda target, args=(), name=None, daemon=None: mock.Mock(start=lambda: target(*args))
            with mock.patch("common.notify._request", side_effect=lambda url, payload=None: sent.append((url, payload)) or (201, b"{}")):
                with self.captureOnCommitCallbacks(execute=True):
                    r = self.c.post("/api/v1/bookings", data=json.dumps({"mechanicId": str(self.mech), "serviceId": str(self.svc.id), "date": self.monday, "startTime": "09:00"}), content_type="application/json", **self.hdr("DRIVER", self.driver))
                bid = r.json()["id"]
                with self.captureOnCommitCallbacks(execute=True):
                    self.c.patch(f"/api/v1/bookings/{bid}/status", data=json.dumps({"status": "CONFIRMED"}), content_type="application/json", **self.hdr("MECHANIC", self.mech))
                with self.captureOnCommitCallbacks(execute=True):  # IN_PROGRESS tells nobody
                    self.c.patch(f"/api/v1/bookings/{bid}/status", data=json.dumps({"status": "IN_PROGRESS"}), content_type="application/json", **self.hdr("MECHANIC", self.mech))
        posts = [(p["type"], p["userId"]) for _, p in sent]
        self.assertEqual(posts, [("BOOKING_REQUESTED", str(self.mech)), ("BOOKING_CONFIRMED", str(self.driver))])
        self.assertEqual(sent[0][1]["variables"]["date"], self.monday)

    @override_settings(RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
    def test_with_a_broker_the_event_is_published_and_http_is_not_used(self):
        with mock.patch("common.events.publish", return_value=True) as publish, mock.patch("common.notify._request") as http, mock.patch("common.notify.public_user", return_value=None):
            with mock.patch("threading.Thread") as thread:
                thread.side_effect = lambda target, args=(), name=None, daemon=None: mock.Mock(start=lambda: target(*args))
                with self.captureOnCommitCallbacks(execute=True):
                    self.c.post("/api/v1/bookings", data=json.dumps({"mechanicId": str(self.mech), "serviceId": str(self.svc.id), "date": self.monday, "startTime": "09:00"}), content_type="application/json", **self.hdr("DRIVER", self.driver))
        publish.assert_called_once()
        self.assertEqual(publish.call_args.args[0], "booking.requested")
        self.assertEqual(publish.call_args.args[1]["mechanicId"], str(self.mech))
        http.assert_not_called()

    @override_settings(RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
    def test_broker_down_falls_back_to_http(self):
        sent = []
        run_now = lambda target, args=(), name=None, daemon=None: mock.Mock(start=lambda: target(*args))
        with mock.patch("common.events.publish", return_value=False), mock.patch("common.notify.public_user", return_value=None):
            with mock.patch("threading.Thread", side_effect=run_now):  # one patch: both modules share `threading`
                with mock.patch("common.notify._request", side_effect=lambda url, payload=None: sent.append(payload) or (201, b"{}")):
                    with self.captureOnCommitCallbacks(execute=True):
                        self.c.post("/api/v1/bookings", data=json.dumps({"mechanicId": str(self.mech), "serviceId": str(self.svc.id), "date": self.monday, "startTime": "09:00"}), content_type="application/json", **self.hdr("DRIVER", self.driver))
        self.assertEqual([p["type"] for p in sent], ["BOOKING_REQUESTED"])

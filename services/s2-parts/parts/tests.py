import json
import time
import uuid
from unittest import mock

import jwt
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from common.notify import UpstreamError
from parts.models import DeliveryFee, Offer, Order, Part, Review

SECRET = "test-secret"


def token(role, sub, approved=True):
    return jwt.encode({"sub": str(sub), "role": role, "approved": approved, "exp": int(time.time()) + 3600}, SECRET, algorithm="HS256")


@override_settings(JWT_SECRET=SECRET, SERVICE_KEY="k", RABBITMQ_URL="", S6_NOTIFY=False, S1_URL="http://127.0.0.1:9/api/v1", S5_URL="http://127.0.0.1:9/api/v1")
class PartsApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.c = Client()
        self.driver, self.other_driver, self.sup1, self.sup2, self.admin = (uuid.uuid4() for _ in range(5))
        self.pads = Part.objects.create(name="Front brake pads", brand="Bosch", category="Brakes", reference="0 986", compatible_vehicles=["Golf 7", "Polo 6R"])
        self.battery = Part.objects.create(name="Car battery", brand="Varta", category="Electrical", compatible_vehicles=["Universal"])
        self.o1 = Offer.objects.create(part=self.pads, supplier_id=self.sup1, supplier_name="Sup One", price=4500, stock=10, delivery_wilayas=["16"])
        self.o2 = Offer.objects.create(part=self.pads, supplier_id=self.sup2, supplier_name="Sup Two", price=3900, stock=5)
        self.o3 = Offer.objects.create(part=self.battery, supplier_id=self.sup1, price=9000, stock=2, condition="USED")
        DeliveryFee.objects.create(wilaya="16", fee=500)
        DeliveryFee.objects.create(wilaya="default", fee=1200)

    def auth(self, role, sub=None, **kw):
        return {"HTTP_AUTHORIZATION": "Bearer " + token(role, sub or self.driver, **kw)}

    def send(self, method, url, body=None, who=None):
        extra = who or {}
        return getattr(self.c, method)(url, data=json.dumps(body if body is not None else {}), content_type="application/json", **extra)

    def order(self, lines=None, method="CASH", wilaya="16", who=None):
        lines = lines or [{"offerId": str(self.o1.id), "qty": 2}]
        return self.send("post", "/api/v1/orders", {"items": lines, "deliveryAddress": "Rue 1", "wilaya": wilaya, "paymentMethod": method}, who or self.auth("DRIVER"))

    # ---- catalogue
    def test_health_and_unknown_route(self):
        self.assertEqual(self.c.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.c.get("/api/v1/zzz").json()["error"]["code"], "NOT_FOUND")

    def test_search_filters_and_price_summary(self):
        names = lambda q: sorted(p["name"] for p in self.c.get("/api/v1/parts" + q).json()["items"])
        self.assertEqual(len(names("")), 2)
        self.assertEqual(names("?q=bosch"), ["Front brake pads"])
        self.assertEqual(names("?q=0 986"), ["Front brake pads"])
        self.assertEqual(names("?category=Electrical"), ["Car battery"])
        self.assertEqual(names("?brand=Varta"), ["Car battery"])
        self.assertEqual(names("?vehicle=golf 7 2016"), ["Car battery", "Front brake pads"])  # universal fits everything
        self.assertEqual(names("?vehicle=clio"), ["Car battery"])
        rows = {p["name"]: p for p in self.c.get("/api/v1/parts").json()["items"]}
        self.assertEqual((rows["Front brake pads"]["minPrice"], rows["Front brake pads"]["offersCount"], rows["Front brake pads"]["hasUsed"]), (3900, 2, False))
        self.assertTrue(rows["Car battery"]["hasUsed"])
        self.assertEqual(self.c.get("/api/v1/parts?page=0").status_code, 400)

    def test_part_detail_offers_sorted_by_price_and_inactive_hidden(self):
        self.o1.active = False
        self.o1.save()
        body = self.c.get(f"/api/v1/parts/{self.pads.id}").json()
        self.assertEqual([o["price"] for o in body["offers"]], [3900])
        self.assertEqual(body["offers"][0]["supplierName"], "Sup Two")
        self.assertEqual(self.c.get(f"/api/v1/parts/{uuid.uuid4()}").status_code, 404)
        self.assertEqual(self.c.get("/api/v1/parts/bad").status_code, 404)

    def test_compare(self):
        r = self.c.get(f"/api/v1/parts/compare?ids={self.o1.id},{self.o2.id}").json()
        self.assertEqual([i["price"] for i in r["items"]], [4500, 3900])
        self.assertEqual(r["items"][0]["part"]["name"], "Front brake pads")
        self.assertEqual(self.c.get("/api/v1/parts/compare").status_code, 400)
        self.assertEqual(self.c.get("/api/v1/parts/compare?ids=a,b").status_code, 400)
        many = ",".join(str(uuid.uuid4()) for _ in range(4))
        self.assertEqual(self.c.get(f"/api/v1/parts/compare?ids={many}").status_code, 400)

    # ---- offers
    def test_offer_crud_and_ownership(self):
        who = self.auth("SUPPLIER", self.sup1)
        r = self.send("post", "/api/v1/offers", {"partId": str(self.battery.id), "price": 8000, "stock": 3, "condition": "NEW", "warrantyMonths": 12, "deliveryWilayas": ["16", "35"]}, who)
        self.assertEqual(r.status_code, 201, r.content)
        oid = r.json()["id"]
        for bad in ({"price": 0}, {"price": 1.5}, {"stock": -1}, {"condition": "BROKEN"}, {"partId": "x"}, {"deliveryWilayas": "16"}):
            body = {"partId": str(self.battery.id), "price": 100, "stock": 1, "condition": "NEW", **bad}
            self.assertEqual(self.send("post", "/api/v1/offers", body, who).status_code, 400, bad)
        self.assertEqual(self.send("post", "/api/v1/offers", {"partId": str(uuid.uuid4()), "price": 1, "stock": 1}, who).status_code, 404)
        self.assertEqual(self.c.get("/api/v1/offers", **who).json()["total"], 3)  # o1, o3 and the new one
        r = self.send("patch", f"/api/v1/offers/{oid}", {"price": 7500, "stock": 0, "active": False}, who)
        self.assertEqual((r.json()["price"], r.json()["stock"], r.json()["active"]), (7500, 0, False))
        self.assertEqual(self.send("patch", f"/api/v1/offers/{oid}", {"price": -2}, who).status_code, 400)
        other = self.auth("SUPPLIER", self.sup2)
        self.assertEqual(self.send("patch", f"/api/v1/offers/{oid}", {"price": 1}, other).status_code, 403)
        self.assertEqual(self.c.delete(f"/api/v1/offers/{oid}", **other).status_code, 403)
        self.assertEqual(self.c.delete(f"/api/v1/offers/{oid}", **who).status_code, 204)
        self.assertEqual(self.c.delete(f"/api/v1/offers/{oid}", **who).status_code, 404)

    def test_offer_roles(self):
        self.assertEqual(self.c.get("/api/v1/offers").status_code, 401)
        self.assertEqual(self.c.get("/api/v1/offers", **self.auth("DRIVER")).status_code, 403)
        r = self.c.get("/api/v1/offers", **self.auth("SUPPLIER", self.sup1, approved=False))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "NOT_APPROVED"))

    def test_offer_in_an_open_order_cannot_be_deleted(self):
        self.order()
        r = self.c.delete(f"/api/v1/offers/{self.o1.id}", **self.auth("SUPPLIER", self.sup1))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "STATE_CONFLICT"))

    # ---- placing orders
    def test_order_totals_use_delivery_fee_and_snapshot_prices(self):
        r = self.order([{"offerId": str(self.o1.id), "qty": 2}, {"offerId": str(self.o2.id), "qty": 1}])
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["status"], body["deliveryFee"], body["total"]), ("PENDING", 500, 4500 * 2 + 3900 + 500))
        self.assertEqual(sorted(i["partName"] for i in body["items"]), ["Front brake pads"] * 2)
        self.assertNotIn("payUrl", body)  # cash order
        self.assertEqual(self.order(wilaya="25").json()["deliveryFee"], 1200)  # default fee
        self.o1.price = 99999
        self.o1.save()
        again = self.c.get(f"/api/v1/orders/{body['id']}", **self.auth("DRIVER")).json()
        self.assertEqual(again["total"], 4500 * 2 + 3900 + 500)  # old price kept

    def test_same_offer_twice_is_merged(self):
        r = self.order([{"offerId": str(self.o1.id), "qty": 2}, {"offerId": str(self.o1.id), "qty": 3}])
        self.assertEqual([i["qty"] for i in r.json()["items"]], [5])

    def test_order_validation_and_business_rules(self):
        post = lambda body, who=None: self.send("post", "/api/v1/orders", body, who or self.auth("DRIVER"))
        ok = {"items": [{"offerId": str(self.o1.id), "qty": 1}], "deliveryAddress": "x", "wilaya": "16", "paymentMethod": "CASH"}
        self.assertEqual(post({**ok, "items": []}).status_code, 400)
        self.assertEqual(post({**ok, "items": [{"offerId": str(self.o1.id), "qty": 0}]}).status_code, 400)
        self.assertEqual(post({**ok, "items": [{"offerId": "nope", "qty": 1}]}).status_code, 400)
        self.assertEqual(post({**ok, "deliveryAddress": " "}).status_code, 400)
        self.assertEqual(post({**ok, "wilaya": ""}).status_code, 400)
        self.assertEqual(post({**ok, "paymentMethod": "BITCOIN"}).status_code, 400)
        self.assertEqual(post({**ok, "items": [{"offerId": str(uuid.uuid4()), "qty": 1}]}).status_code, 404)
        r = post({**ok, "items": [{"offerId": str(self.o3.id), "qty": 3}]})
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "OUT_OF_STOCK"))
        self.assertEqual(post(ok, self.auth("SUPPLIER", self.sup1)).status_code, 403)
        self.assertEqual(self.c.post("/api/v1/orders", data="{}", content_type="application/json").status_code, 401)
        self.assertEqual(Order.objects.count(), 0)

    def test_online_order_gets_pay_url_from_s5(self):
        with mock.patch("common.notify.create_payment", return_value={"id": "p1", "payUrl": "http://app/pay/abc"}) as pay:
            r = self.order(method="SANDBOX")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["payUrl"], "http://app/pay/abc")
        self.assertEqual(pay.call_args.args[0].total, 4500 * 2 + 500)

    def test_online_order_is_refused_when_s5_is_down(self):
        with mock.patch("common.notify.create_payment", side_effect=UpstreamError("down")):
            r = self.order(method="SANDBOX")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (503, "PAYMENT_UNAVAILABLE"))
        self.assertEqual(Order.objects.count(), 0)  # nothing half-saved

    def test_cash_order_is_created_even_if_s5_is_down(self):
        self.assertEqual(self.order(method="CASH").status_code, 201)  # S5_URL points to a closed port

    # ---- visibility
    def test_each_role_sees_the_right_orders(self):
        mine = self.order().json()["id"]
        self.order([{"offerId": str(self.o2.id), "qty": 1}], who=self.auth("DRIVER", self.other_driver))
        self.assertEqual(self.c.get("/api/v1/orders", **self.auth("DRIVER")).json()["total"], 1)
        self.assertEqual(self.c.get("/api/v1/orders", **self.auth("SUPPLIER", self.sup1)).json()["total"], 1)
        self.assertEqual(self.c.get("/api/v1/orders", **self.auth("SUPPLIER", self.sup2)).json()["total"], 1)
        self.assertEqual(self.c.get("/api/v1/orders", **self.auth("ADMIN", self.admin)).json()["total"], 2)
        self.assertEqual(self.c.get("/api/v1/orders?status=DELIVERED", **self.auth("ADMIN", self.admin)).json()["total"], 0)
        self.assertEqual(self.c.get("/api/v1/orders?status=NOPE", **self.auth("ADMIN", self.admin)).status_code, 400)
        self.assertEqual(self.c.get(f"/api/v1/orders/{mine}", **self.auth("DRIVER", self.other_driver)).status_code, 403)
        self.assertEqual(self.c.get(f"/api/v1/orders/{mine}", **self.auth("SUPPLIER", self.sup2)).status_code, 403)
        self.assertEqual(self.c.get(f"/api/v1/orders/{uuid.uuid4()}", **self.auth("DRIVER")).status_code, 404)

    # ---- status flow and stock
    def test_flow_reserves_stock_on_confirm_and_returns_it_on_cancel(self):
        oid = self.order([{"offerId": str(self.o1.id), "qty": 4}]).json()["id"]
        sup, url = self.auth("SUPPLIER", self.sup1), f"/api/v1/orders/{oid}/status"
        self.o1.refresh_from_db()
        self.assertEqual(self.o1.stock, 10)  # placing does not reserve
        self.assertEqual(self.send("patch", url, {"status": "SHIPPED"}, sup).status_code, 409)
        self.assertEqual(self.send("patch", url, {"status": "CONFIRMED"}, sup).json()["status"], "CONFIRMED")
        self.o1.refresh_from_db()
        self.assertEqual(self.o1.stock, 6)
        self.assertEqual(self.send("patch", url, {"status": "CANCELLED", "reason": "no driver"}, sup).json()["status"], "CANCELLED")
        self.o1.refresh_from_db()
        self.assertEqual(self.o1.stock, 10)
        self.assertEqual(self.send("patch", url, {"status": "CONFIRMED"}, sup).status_code, 409)  # nothing after CANCELLED

    def test_confirm_fails_when_stock_was_sold_in_the_meantime(self):
        first = self.order([{"offerId": str(self.o3.id), "qty": 2}]).json()["id"]
        second = self.order([{"offerId": str(self.o3.id), "qty": 2}]).json()["id"]
        sup = self.auth("SUPPLIER", self.sup1)
        self.assertEqual(self.send("patch", f"/api/v1/orders/{first}/status", {"status": "CONFIRMED"}, sup).status_code, 200)
        r = self.send("patch", f"/api/v1/orders/{second}/status", {"status": "CONFIRMED"}, sup)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "OUT_OF_STOCK"))

    def test_status_permissions(self):
        oid = self.order().json()["id"]
        url = f"/api/v1/orders/{oid}/status"
        self.assertEqual(self.send("patch", url, {"status": "CONFIRMED"}, self.auth("DRIVER")).status_code, 409)
        self.assertEqual(self.send("patch", url, {"status": "CONFIRMED"}, self.auth("SUPPLIER", self.sup2)).status_code, 403)
        self.assertEqual(self.send("patch", url, {"status": "CANCELLED"}, self.auth("DRIVER", self.other_driver)).status_code, 403)
        self.assertEqual(self.send("patch", url, {"status": "WHATEVER"}, self.auth("SUPPLIER", self.sup1)).status_code, 400)
        self.assertEqual(self.send("patch", f"/api/v1/orders/{uuid.uuid4()}/status", {"status": "CONFIRMED"}, self.auth("SUPPLIER", self.sup1)).status_code, 404)
        self.assertEqual(self.send("patch", url, {"status": "CANCELLED"}, self.auth("DRIVER")).json()["status"], "CANCELLED")

    def test_driver_cannot_cancel_after_confirmation(self):
        oid = self.order().json()["id"]
        self.send("patch", f"/api/v1/orders/{oid}/status", {"status": "CONFIRMED"}, self.auth("SUPPLIER", self.sup1))
        r = self.send("patch", f"/api/v1/orders/{oid}/status", {"status": "CANCELLED"}, self.auth("DRIVER"))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "STATE_CONFLICT"))

    # ---- reviews
    def deliver(self):
        oid = self.order().json()["id"]
        for step in ("CONFIRMED", "SHIPPED", "DELIVERED"):
            self.send("patch", f"/api/v1/orders/{oid}/status", {"status": step}, self.auth("SUPPLIER", self.sup1))
        return oid

    def test_review_flow_and_supplier_average(self):
        oid = self.order().json()["id"]
        url = f"/api/v1/orders/{oid}/review"
        r = self.send("post", url, {"rating": 5}, self.auth("DRIVER"))
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "BUSINESS_RULE"))
        oid = self.deliver()
        url = f"/api/v1/orders/{oid}/review"
        for bad in (0, 6, 3.5, "5"):
            self.assertEqual(self.send("post", url, {"rating": bad}, self.auth("DRIVER")).status_code, 400)
        self.assertEqual(self.send("post", url, {"rating": 4}, self.auth("DRIVER", self.other_driver)).status_code, 404)
        r = self.send("post", url, {"rating": 4, "comment": "ok"}, self.auth("DRIVER"))
        self.assertEqual((r.status_code, r.json()["rating"], r.json()["supplierId"]), (200, 4, str(self.sup1)))
        self.assertEqual(self.send("post", url, {"rating": 1}, self.auth("DRIVER")).json()["error"]["code"], "ALREADY_REVIEWED")
        body = self.c.get(f"/api/v1/suppliers/{self.sup1}/reviews").json()
        self.assertEqual((body["average"], len(body["items"])), (4.0, 1))
        self.assertEqual(self.c.get(f"/api/v1/suppliers/{uuid.uuid4()}/reviews").json(), {"average": 0, "items": []})
        offer = self.c.get(f"/api/v1/parts/{self.pads.id}").json()["offers"]
        self.assertEqual([o.get("supplierRating") for o in offer], [None, 4.0])  # Sup Two has no review; o1 sorted second
        self.assertEqual(Review.objects.count(), 1)

    # ---- S5 callback
    def test_payment_callback_hides_pay_url_and_needs_the_service_key(self):
        with mock.patch("common.notify.create_payment", return_value={"payUrl": "http://app/pay/abc"}):
            oid = self.order(method="SANDBOX").json()["id"]
        url = f"/api/v1/internal/payments/{oid}/result"
        post = lambda body, key="k": self.c.post(url, data=json.dumps(body), content_type="application/json", **({"HTTP_X_SERVICE_KEY": key} if key else {}))
        self.assertEqual(post({"status": "PAID"}, key=None).status_code, 401)
        self.assertEqual(post({"status": "PAID"}, key="bad").status_code, 401)
        self.assertEqual(post({"status": "MAYBE"}).status_code, 400)
        self.assertIn("payUrl", self.c.get(f"/api/v1/orders/{oid}", **self.auth("DRIVER")).json())
        self.assertEqual(post({"status": "PAID"}).status_code, 204)
        self.assertEqual(post({"status": "PAID"}).status_code, 204)  # sending it twice is harmless
        self.assertNotIn("payUrl", self.c.get(f"/api/v1/orders/{oid}", **self.auth("DRIVER")).json())
        r = self.c.post(f"/api/v1/internal/payments/{uuid.uuid4()}/result", data=json.dumps({"status": "PAID"}), content_type="application/json", HTTP_X_SERVICE_KEY="k")
        self.assertEqual(r.status_code, 404)


@override_settings(JWT_SECRET=SECRET, SERVICE_KEY="k", RABBITMQ_URL="", S6_NOTIFY=True, S1_URL="http://127.0.0.1:9/api/v1", S5_URL="http://127.0.0.1:9/api/v1")
class OrderNotificationTests(TestCase):
    def setUp(self):
        self.c = Client()
        self.driver, self.sup1, self.sup2 = (uuid.uuid4() for _ in range(3))
        part = Part.objects.create(name="P", brand="B", category="C")
        self.o1 = Offer.objects.create(part=part, supplier_id=self.sup1, price=100, stock=5)
        self.o2 = Offer.objects.create(part=part, supplier_id=self.sup2, price=120, stock=5)

    def hdr(self, role, sub):
        return {"HTTP_AUTHORIZATION": "Bearer " + token(role, sub)}

    def run_now(self, target, args=(), name=None, daemon=None):
        return mock.Mock(start=lambda: target(*args))

    def test_http_fallback_notifies_driver_and_every_supplier_once(self):
        sent = []
        body = {"items": [{"offerId": str(self.o1.id), "qty": 1}, {"offerId": str(self.o2.id), "qty": 1}], "deliveryAddress": "x", "wilaya": "16", "paymentMethod": "CASH"}
        with mock.patch("threading.Thread", side_effect=self.run_now), mock.patch("common.notify.public_user", return_value=None), \
                mock.patch("common.notify.create_payment", return_value={}), \
                mock.patch("common.notify._request", side_effect=lambda url, payload=None: sent.append(payload) or (201, b"{}")):
            with self.captureOnCommitCallbacks(execute=True):
                r = self.c.post("/api/v1/orders", data=json.dumps(body), content_type="application/json", **self.hdr("DRIVER", self.driver))
            oid = r.json()["id"]
            with self.captureOnCommitCallbacks(execute=True):
                self.c.patch(f"/api/v1/orders/{oid}/status", data=json.dumps({"status": "CONFIRMED"}), content_type="application/json", **self.hdr("SUPPLIER", self.sup1))
        got = [(p["type"], p["userId"]) for p in sent]
        self.assertEqual(
            sorted(got),
            sorted([("ORDER_PLACED", str(self.driver)), ("ORDER_PLACED", str(self.sup1)), ("ORDER_PLACED", str(self.sup2)), ("ORDER_CONFIRMED", str(self.driver))]),
        )

    @override_settings(RABBITMQ_URL="amqp://x:y@localhost:5672/%2F")
    def test_with_a_broker_one_event_is_published_and_http_is_not_used(self):
        body = {"items": [{"offerId": str(self.o1.id), "qty": 1}], "deliveryAddress": "x", "wilaya": "16", "paymentMethod": "CASH"}
        with mock.patch("threading.Thread", side_effect=self.run_now), mock.patch("common.notify.public_user", return_value=None), \
                mock.patch("common.notify.create_payment", return_value={}), mock.patch("common.events.publish", return_value=True) as publish, \
                mock.patch("common.notify._request") as http:
            with self.captureOnCommitCallbacks(execute=True):
                self.c.post("/api/v1/orders", data=json.dumps(body), content_type="application/json", **self.hdr("DRIVER", self.driver))
        publish.assert_called_once()
        event_type, data = publish.call_args.args
        self.assertEqual(event_type, "order.placed")
        self.assertEqual((data["driverId"], data["supplierIds"]), (str(self.driver), [str(self.sup1)]))
        http.assert_not_called()


@override_settings(JWT_SECRET=SECRET, RABBITMQ_URL="", S6_NOTIFY=False)
class CatalogueCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.c = Client()
        self.part = Part.objects.create(name="Oil filter", brand="Mann", category="Engine", compatible_vehicles=["Universal"])
        self.offer = Offer.objects.create(part=self.part, supplier_id=uuid.uuid4(), price=1500, stock=4)

    def test_second_search_is_a_hit_and_has_the_same_body(self):
        first = self.c.get("/api/v1/parts?q=oil")
        second = self.c.get("/api/v1/parts?q=oil")
        self.assertEqual((first["X-Cache"], second["X-Cache"]), ("MISS", "HIT"))
        self.assertEqual(first.json(), second.json())

    def test_each_query_string_has_its_own_entry(self):
        self.c.get("/api/v1/parts?q=oil")
        self.assertEqual(self.c.get("/api/v1/parts?q=mann")["X-Cache"], "MISS")

    def test_changing_an_offer_empties_the_cache(self):
        self.assertEqual(self.c.get("/api/v1/parts")["X-Cache"], "MISS")
        self.assertEqual(self.c.get("/api/v1/parts")["X-Cache"], "HIT")
        self.offer.price = 900
        self.offer.save()
        fresh = self.c.get("/api/v1/parts")
        self.assertEqual(fresh["X-Cache"], "MISS")
        self.assertEqual(fresh.json()["items"][0]["minPrice"], 900)

    def test_part_page_is_cached_and_errors_are_not(self):
        url = f"/api/v1/parts/{self.part.id}"
        self.assertEqual((self.c.get(url)["X-Cache"], self.c.get(url)["X-Cache"]), ("MISS", "HIT"))
        missing = f"/api/v1/parts/{uuid.uuid4()}"
        self.assertEqual(self.c.get(missing).status_code, 404)
        self.assertEqual(self.c.get(missing).status_code, 404)

    def test_a_broken_cache_never_breaks_the_catalogue(self):
        with mock.patch("parts.cache.cache.get", side_effect=ConnectionError("redis down")):
            response = self.c.get("/api/v1/parts")
        self.assertEqual((response.status_code, response["X-Cache"]), (200, "BYPASS"))
        self.assertEqual(len(response.json()["items"]), 1)

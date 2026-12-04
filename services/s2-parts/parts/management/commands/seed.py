import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from parts.models import DeliveryFee, Offer, Order, OrderItem, Part, Review


class Command(BaseCommand):
    help = "Load the shared demo data from contract/seed/s2-parts.json (replaces everything in S2)."

    def handle(self, *args, **options):
        seed_dir = settings.BASE_DIR.parent.parent / "contract" / "seed"
        path = seed_dir / "s2-parts.json"
        if not path.exists():
            self.stderr.write(f"Seed file not found: {path}")
            return
        data = json.loads(path.read_text(encoding="utf-8-sig"))

        people = {}
        identity = seed_dir / "s1-identity.json"
        if identity.exists():
            for user in json.loads(identity.read_text(encoding="utf-8-sig")).get("users", []):
                people[user["id"]] = user.get("fullName", "")

        with transaction.atomic():
            for model in (Review, OrderItem, Order, Offer, Part, DeliveryFee):
                model.objects.all().delete()
            for item in data.get("parts", []):
                Part.objects.create(
                    id=item["id"], name=item["name"], brand=item["brand"], category=item["category"],
                    reference=item.get("reference", ""), compatible_vehicles=item.get("compatibleVehicles", []),
                    image_url=item.get("imageUrl", ""),
                )
            for item in data.get("offers", []):
                Offer.objects.create(
                    id=item["id"], part_id=item["partId"], supplier_id=item["supplierId"],
                    supplier_name=people.get(item["supplierId"], ""), price=item["price"], stock=item["stock"],
                    condition=item["condition"], warranty_months=item.get("warrantyMonths", 0),
                    delivery_wilayas=item.get("deliveryWilayas", []), active=item.get("active", True),
                )
            for item in data.get("delivery_fees", []):
                DeliveryFee.objects.create(wilaya=item["wilaya"], fee=item["fee"])
            offers = {str(o.id): o for o in Offer.objects.select_related("part")}
            for item in data.get("orders", []):
                order = Order.objects.create(
                    id=item["id"], driver_id=item["driverId"], driver_name=people.get(item["driverId"], ""),
                    status=item["status"], payment_method=item["paymentMethod"],
                    delivery_address=item["deliveryAddress"], wilaya=item["wilaya"],
                    delivery_fee=item["deliveryFee"], total=item["total"],
                )
                for line in item["items"]:
                    offer = offers[line["offerId"]]
                    OrderItem.objects.create(
                        order=order, offer=offer, supplier_id=line["supplierId"],
                        supplier_name=offer.supplier_name, part_name=offer.part.name,
                        condition=offer.condition, qty=line["qty"], unit_price=line["unitPrice"],
                    )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed OK: {Part.objects.count()} part(s), {Offer.objects.count()} offer(s), "
                f"{DeliveryFee.objects.count()} delivery fee(s), {Order.objects.count()} order(s)."
            )
        )

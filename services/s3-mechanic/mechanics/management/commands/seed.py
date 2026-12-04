import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from mechanics.models import Booking, MechanicProfile, Review, Service


class Command(BaseCommand):
    help = "Load the shared demo data from contract/seed/s3-mechanic.json (replaces everything in S3)."

    def handle(self, *args, **options):
        seed_dir = settings.BASE_DIR.parent.parent / "contract" / "seed"
        path = seed_dir / "s3-mechanic.json"
        if not path.exists():
            self.stderr.write(f"Seed file not found: {path}")
            return
        data = json.loads(path.read_text(encoding="utf-8-sig"))

        # Driver names and phones come from the S1 seed, so a booking in the mechanic's list shows who booked.
        people = {}
        identity = seed_dir / "s1-identity.json"
        if identity.exists():
            for user in json.loads(identity.read_text(encoding="utf-8-sig")).get("users", []):
                people[user["id"]] = (user.get("fullName", ""), user.get("phone", ""))

        with transaction.atomic():
            for model in (Review, Booking, Service, MechanicProfile):
                model.objects.all().delete()
            for item in data.get("mechanic_profiles", []):
                MechanicProfile.objects.create(
                    user_id=item["userId"],
                    garage_name=item["garageName"],
                    wilaya=item["wilaya"],
                    address=item.get("address", ""),
                    lat=item.get("lat"),
                    lng=item.get("lng"),
                    specialties=item.get("specialties", []),
                    working_hours=item.get("workingHours", {}),
                    offers_mobile=item.get("offersMobile", False),
                    bio=item.get("bio", ""),
                    base_rating=item.get("rating"),
                )
            for item in data.get("services", []):
                Service.objects.create(
                    id=item["id"],
                    mechanic_id=item["mechanicId"],
                    name=item["name"],
                    price=item["price"],
                    duration_min=item["durationMin"],
                    active=item.get("active", True),
                )
            services = {str(s.id): s for s in Service.objects.all()}
            for item in data.get("bookings", []):
                service = services[item["serviceId"]]
                name, phone = people.get(item["driverId"], ("", ""))
                Booking.objects.create(
                    id=item["id"],
                    driver_id=item["driverId"],
                    mechanic_id=item["mechanicId"],
                    service=service,
                    service_name=service.name,
                    duration_min=service.duration_min,
                    price=item["price"],
                    date=item["date"],
                    start_time=item["startTime"],
                    place=item["place"],
                    client_address=item.get("clientAddress", ""),
                    vehicle=item.get("vehicle", ""),
                    note=item.get("note", ""),
                    status=item["status"],
                    driver_name=name,
                    driver_phone=phone,
                )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed OK: {MechanicProfile.objects.count()} mechanic(s), "
                f"{Service.objects.count()} service(s), {Booking.objects.count()} booking(s)."
            )
        )

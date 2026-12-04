import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from notifications.models import Notification, Template


class Command(BaseCommand):
    help = "Load the shared demo data from contract/seed/s6-notification.json (replaces templates and notifications)."

    def handle(self, *args, **options):
        path = settings.BASE_DIR.parent.parent / "contract" / "seed" / "s6-notification.json"
        if not path.exists():
            self.stderr.write(f"Seed file not found: {path}")
            return
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)

        Template.objects.all().delete()
        Notification.objects.all().delete()

        for item in data.get("templates", []):
            Template.objects.create(
                type=item["type"], language=item["language"], title=item["title"], body=item["body"]
            )
        for item in data.get("notifications", []):
            Notification.objects.create(
                id=item["id"],
                user_id=item["userId"],
                type=item["type"],
                title=item["title"],
                body=item["body"],
                read=item.get("read", False),
                created_at=parse_datetime(item["createdAt"]) if item.get("createdAt") else timezone.now(),
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed OK: {len(data.get('templates', []))} template(s), "
                f"{len(data.get('notifications', []))} notification(s) loaded."
            )
        )

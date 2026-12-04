import uuid

from django.db import models
from django.utils import timezone

LANGUAGES = ("ar", "fr", "en")
SMS_STATUSES = ("SENT", "FAILED")


class Template(models.Model):
    """Message text for one notification type in one language. {{name}} marks a variable."""

    type = models.CharField(max_length=40)
    language = models.CharField(max_length=2, choices=[(x, x) for x in LANGUAGES])
    title = models.CharField(max_length=160)
    body = models.TextField()

    class Meta:
        db_table = "templates"
        constraints = [models.UniqueConstraint(fields=["type", "language"], name="uniq_template")]


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    type = models.CharField(max_length=40)
    title = models.CharField(max_length=160)
    body = models.TextField()
    language = models.CharField(max_length=2, default="fr")
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]


class SmsLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=32)
    text = models.TextField()
    status = models.CharField(max_length=10, choices=[(x, x) for x in SMS_STATUSES], default="SENT")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sms_log"
        ordering = ["-created_at"]


class ProcessedEvent(models.Model):
    """One row per event already handled. A broker can deliver a message twice: this makes the
    consumer idempotent (handling the same event twice creates only one notification)."""

    event_id = models.UUIDField(unique=True)
    type = models.CharField(max_length=60)
    processed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "processed_events"

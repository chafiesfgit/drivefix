"""S3 owns these four tables. Other services only know a mechanic or a booking by its id."""
import uuid

from django.db import models

PLACES = ("GARAGE", "AT_CLIENT")
STATUSES = ("PENDING", "CONFIRMED", "IN_PROGRESS", "DONE", "REJECTED", "CANCELLED")
# A booking in one of these states occupies its time slot.
BLOCKING_STATUSES = ("PENDING", "CONFIRMED", "IN_PROGRESS")


class MechanicProfile(models.Model):
    # user_id is the id of the account in S1 (no foreign key: another service owns that table)
    user_id = models.UUIDField(primary_key=True)
    garage_name = models.CharField(max_length=120)
    wilaya = models.CharField(max_length=2)
    address = models.CharField(max_length=255, blank=True, default="")
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    specialties = models.JSONField(default=list, blank=True)
    working_hours = models.JSONField(default=dict, blank=True)
    offers_mobile = models.BooleanField(default=False)
    bio = models.TextField(blank=True, default="")
    # Rating shown while a mechanic has no review yet (demo data). Real reviews replace it.
    base_rating = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "mechanic_profiles"


class Service(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mechanic = models.ForeignKey(MechanicProfile, on_delete=models.CASCADE, related_name="services")
    name = models.CharField(max_length=120)
    price = models.PositiveIntegerField()  # DZD, integer
    duration_min = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "services"
        ordering = ["created_at", "id"]


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    driver_id = models.UUIDField(db_index=True)
    mechanic = models.ForeignKey(MechanicProfile, on_delete=models.CASCADE, related_name="bookings")
    # SET_NULL: deleting a service from the catalogue must not erase past bookings.
    service = models.ForeignKey(Service, null=True, on_delete=models.SET_NULL, related_name="bookings")
    # Snapshot of what was booked: stays true even if the service is edited or deleted later.
    service_name = models.CharField(max_length=120)
    duration_min = models.PositiveIntegerField()
    price = models.PositiveIntegerField()
    date = models.DateField(db_index=True)
    start_time = models.CharField(max_length=5)  # "HH:MM"
    place = models.CharField(max_length=10, default="GARAGE")
    client_address = models.CharField(max_length=255, blank=True, default="")
    vehicle = models.CharField(max_length=120, blank=True, default="")
    note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, default="PENDING")
    # Snapshot of the driver's name and phone (read from S1 once, so S3 never depends on S1 later).
    driver_name = models.CharField(max_length=120, blank=True, default="")
    driver_phone = models.CharField(max_length=32, blank=True, default="")
    reviewed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "bookings"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["mechanic", "date"])]


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # OneToOne = the database itself guarantees "one review per booking"
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="review")
    mechanic = models.ForeignKey(MechanicProfile, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, default="")
    author_name = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at", "-id"]

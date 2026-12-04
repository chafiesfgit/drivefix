"""S2 owns these tables. Suppliers and drivers are only ids from S1 (no foreign key across services)."""
import uuid

from django.db import models

CONDITIONS = ("NEW", "USED")
PAYMENT_METHODS = ("CASH", "SANDBOX")
ORDER_STATUSES = ("PENDING", "CONFIRMED", "SHIPPED", "DELIVERED", "CANCELLED")
OPEN_STATUSES = ("PENDING", "CONFIRMED", "SHIPPED")


class Part(models.Model):
    """A catalogue entry (what the part is). Suppliers sell it through offers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    brand = models.CharField(max_length=80)
    category = models.CharField(max_length=80)
    reference = models.CharField(max_length=80, blank=True, default="")
    compatible_vehicles = models.JSONField(default=list, blank=True)
    image_url = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "parts"
        ordering = ["name", "id"]


class Offer(models.Model):
    """One supplier's price and stock for one part."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="offers")
    supplier_id = models.UUIDField(db_index=True)
    supplier_name = models.CharField(max_length=120, blank=True, default="")  # copy of the S1 name
    price = models.PositiveIntegerField()  # DZD, integer
    stock = models.PositiveIntegerField()
    condition = models.CharField(max_length=4, default="NEW")
    warranty_months = models.PositiveIntegerField(default=0)
    delivery_wilayas = models.JSONField(default=list, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "offers"
        ordering = ["price", "created_at", "id"]


class DeliveryFee(models.Model):
    wilaya = models.CharField(max_length=10, unique=True)  # a wilaya code, or "default"
    fee = models.PositiveIntegerField()

    class Meta:
        db_table = "delivery_fees"


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    driver_id = models.UUIDField(db_index=True)
    driver_name = models.CharField(max_length=120, blank=True, default="")
    status = models.CharField(max_length=10, default="PENDING")
    payment_method = models.CharField(max_length=7, default="CASH")
    # What S5 last told us about the online payment: PENDING, PAID or FAILED
    payment_status = models.CharField(max_length=7, default="PENDING")
    pay_url = models.CharField(max_length=500, blank=True, default="")
    delivery_address = models.CharField(max_length=255)
    wilaya = models.CharField(max_length=10)
    delivery_fee = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    cancel_reason = models.CharField(max_length=255, blank=True, default="")
    reviewed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "orders"
        ordering = ["-created_at", "-id"]


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    # SET_NULL: removing an offer later never erases an old order line
    offer = models.ForeignKey(Offer, null=True, on_delete=models.SET_NULL, related_name="order_items")
    supplier_id = models.UUIDField(db_index=True)
    supplier_name = models.CharField(max_length=120, blank=True, default="")
    part_name = models.CharField(max_length=160, blank=True, default="")
    condition = models.CharField(max_length=4, default="NEW")
    qty = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()  # price when the order was placed

    class Meta:
        db_table = "order_items"
        ordering = ["id"]


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="review")  # one review per order
    supplier_id = models.UUIDField(db_index=True)
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, default="")
    author_name = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at", "-id"]

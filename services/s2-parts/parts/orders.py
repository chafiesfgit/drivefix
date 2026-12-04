"""Order business rules, kept apart from HTTP so they read like the specification.

Stock rule: stock is reserved when the supplier CONFIRMS the order and given back if a CONFIRMED order is
cancelled. Placing an order only checks that the stock is there.
"""
import logging

from django.conf import settings
from django.db import transaction

from common import notify
from common.errors import ApiError
from .models import DeliveryFee, Offer, Order, OrderItem

log = logging.getLogger("s2")

# who may move an order, and where
NEXT_STATUS = {
    "PENDING": ("CONFIRMED", "CANCELLED"),
    "CONFIRMED": ("SHIPPED", "CANCELLED"),
    "SHIPPED": ("DELIVERED",),
    "DELIVERED": (),
    "CANCELLED": (),
}

# status after the change -> (event, notification type)
ORDER_EVENTS = {
    "PENDING": ("order.placed", "ORDER_PLACED"),
    "CONFIRMED": ("order.confirmed", "ORDER_CONFIRMED"),
    "SHIPPED": ("order.shipped", "ORDER_SHIPPED"),
    "DELIVERED": ("order.delivered", "ORDER_DELIVERED"),
    "CANCELLED": ("order.cancelled", "ORDER_CANCELLED"),
}


def supplier_ids(order):
    return sorted({str(i.supplier_id) for i in order.items.all()})


def announce(order):
    """After the database commit: tell the driver (and the suppliers when they must act) what happened."""
    event, notification_type = ORDER_EVENTS[order.status]
    suppliers = supplier_ids(order)
    data = {
        "orderId": str(order.id),
        "driverId": str(order.driver_id),
        "supplierIds": suppliers,
        "status": order.status,
        "total": order.total,
    }
    # S6 rules: placed -> driver + suppliers; cancelled -> driver + suppliers; the rest -> driver only
    recipients = [str(order.driver_id)]
    if order.status in ("PENDING", "CANCELLED"):
        recipients += suppliers
    notify.emit(event, data, recipients, notification_type, {"orderId": str(order.id)[:8]})


def delivery_fee_for(wilaya):
    rows = {r.wilaya: r.fee for r in DeliveryFee.objects.filter(wilaya__in=[wilaya, "default"])}
    return rows.get(wilaya, rows.get("default", settings.DEFAULT_DELIVERY_FEE))


def place_order(driver_id, driver_name, lines, address, wilaya, method):
    """lines = [(offer_id, qty)]. Returns the saved Order. Raises ApiError for any rule that fails."""
    merged = {}
    for offer_id, qty in lines:
        merged[offer_id] = merged.get(offer_id, 0) + qty

    with transaction.atomic():
        offers = {o.id: o for o in Offer.objects.select_for_update().select_related("part").filter(id__in=merged, active=True)}
        items = []
        for offer_id, qty in merged.items():
            offer = offers.get(offer_id)
            if offer is None:
                raise ApiError(404, "NOT_FOUND", "Offer not found", "items")
            if qty > offer.stock:
                raise ApiError(422, "OUT_OF_STOCK", "Not enough stock for one of the parts", "items")
            items.append((offer, qty))

        fee = delivery_fee_for(wilaya)
        subtotal = sum(o.price * q for o, q in items)
        order = Order.objects.create(
            driver_id=driver_id,
            driver_name=driver_name,
            payment_method=method,
            delivery_address=address,
            wilaya=wilaya,
            delivery_fee=fee,
            total=subtotal + fee,
        )
        for offer, qty in items:
            OrderItem.objects.create(
                order=order,
                offer=offer,
                supplier_id=offer.supplier_id,
                supplier_name=offer.supplier_name,
                part_name=offer.part.name,
                condition=offer.condition,
                qty=qty,
                unit_price=offer.price,
            )

        if method == "SANDBOX":
            # Online payment: the driver needs the payment page, so S5 must answer. If it does not, no order.
            try:
                payment = notify.create_payment(order)
            except notify.UpstreamError as exc:
                log.error("order not created: %s", exc)
                raise ApiError(503, "PAYMENT_UNAVAILABLE", "The payment service is not available, try again in a moment")
            order.pay_url = payment.get("payUrl", "")
            order.save(update_fields=["pay_url"])
        transaction.on_commit(lambda: announce(order))

    if method == "CASH":
        # Cash on delivery: S5 only keeps the record, so a failure must not block the order.
        import threading

        def record():
            try:
                notify.create_payment(order)
            except notify.UpstreamError as exc:
                log.warning("cash payment record not created (ignored): %s", exc)

        threading.Thread(target=record, daemon=True).start()
    return order


def change_status(order_id, claims_role, user_id, target, reason=""):
    """Move an order to `target`. Checks who you are, then the transition, then the stock."""
    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=order_id)
        except Order.DoesNotExist:
            raise ApiError(404, "NOT_FOUND", "Order not found")
        items = list(order.items.select_related("offer"))
        if claims_role == "DRIVER" and order.driver_id != user_id:
            raise ApiError(403, "FORBIDDEN", "Not your order")
        if claims_role == "SUPPLIER" and not any(i.supplier_id == user_id for i in items):
            raise ApiError(403, "FORBIDDEN", "Not your order")
        if target not in NEXT_STATUS[order.status]:
            raise ApiError(409, "STATE_CONFLICT", f"Cannot go from {order.status} to {target}")
        if claims_role == "DRIVER" and not (target == "CANCELLED" and order.status == "PENDING"):
            raise ApiError(409, "STATE_CONFLICT", "You can only cancel a pending order")

        if target == "CONFIRMED":
            offers = {o.id: o for o in Offer.objects.select_for_update().filter(id__in=[i.offer_id for i in items if i.offer_id])}
            for item in items:
                offer = offers.get(item.offer_id)
                if offer is None or offer.stock < item.qty:
                    raise ApiError(422, "OUT_OF_STOCK", "Not enough stock left to confirm this order")
            for item in items:
                offers[item.offer_id].stock -= item.qty
                offers[item.offer_id].save(update_fields=["stock"])
        elif target == "CANCELLED" and order.status == "CONFIRMED":
            for item in items:
                if item.offer_id:
                    offer = Offer.objects.select_for_update().get(pk=item.offer_id)
                    offer.stock += item.qty
                    offer.save(update_fields=["stock"])

        order.status = target
        if reason:
            order.cancel_reason = reason[:255]
        order.save(update_fields=["status", "cancel_reason"])
        transaction.on_commit(lambda: announce(order))
    return order

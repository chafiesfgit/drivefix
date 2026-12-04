"""Model -> JSON in the exact shape of contract/openapi/s2-parts.yaml (camelCase, ISO dates)."""
from datetime import timezone as dt_timezone

from django.db.models import Avg, Count

from .models import Review


def iso(value):
    return value.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def part_json(part):
    data = {
        "id": str(part.id),
        "name": part.name,
        "brand": part.brand,
        "category": part.category,
        "compatibleVehicles": part.compatible_vehicles or [],
    }
    if part.reference:
        data["reference"] = part.reference
    if part.image_url:
        data["imageUrl"] = part.image_url
    return data


def supplier_ratings(supplier_ids):
    """{supplier_id: average rating (1 decimal)} for suppliers that have at least one review."""
    rows = Review.objects.filter(supplier_id__in=supplier_ids).values("supplier_id").annotate(avg=Avg("rating"), n=Count("id"))
    return {r["supplier_id"]: round(r["avg"], 1) for r in rows}


def offer_json(offer, ratings=None):
    data = {
        "id": str(offer.id),
        "partId": str(offer.part_id),
        "supplierId": str(offer.supplier_id),
        "price": offer.price,
        "stock": offer.stock,
        "condition": offer.condition,
        "warrantyMonths": offer.warranty_months,
        "deliveryWilayas": offer.delivery_wilayas or [],
        "active": offer.active,
    }
    if offer.supplier_name:
        data["supplierName"] = offer.supplier_name
    if ratings and offer.supplier_id in ratings:
        data["supplierRating"] = ratings[offer.supplier_id]
    return data


def order_json(order, with_driver=False):
    data = {
        "id": str(order.id),
        "driverId": str(order.driver_id),
        "status": order.status,
        "paymentMethod": order.payment_method,
        "deliveryAddress": order.delivery_address,
        "wilaya": order.wilaya,
        "deliveryFee": order.delivery_fee,
        "total": order.total,
        "createdAt": iso(order.created_at),
        "items": [
            {
                "offerId": str(i.offer_id) if i.offer_id else None,
                "supplierId": str(i.supplier_id),
                "qty": i.qty,
                "unitPrice": i.unit_price,
                "condition": i.condition,
                "partName": i.part_name,
                "supplierName": i.supplier_name,
            }
            for i in order.items.all()
        ],
    }
    # payUrl only while the online payment can still be made
    if order.pay_url and order.status == "PENDING" and order.payment_status == "PENDING":
        data["payUrl"] = order.pay_url
    if with_driver and order.driver_name:
        data["driverName"] = order.driver_name
    return data


def review_json(review):
    data = {
        "id": str(review.id),
        "orderId": str(review.order_id),
        "supplierId": str(review.supplier_id),
        "rating": review.rating,
        "createdAt": iso(review.created_at),
    }
    if review.comment:
        data["comment"] = review.comment
    if review.author_name:
        data["authorName"] = review.author_name
    return data

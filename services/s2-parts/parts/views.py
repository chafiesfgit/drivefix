import logging
import uuid

from django.db.models import Count, Min
from django.http import HttpResponse, JsonResponse

from common import notify
from .cache import cached_json
from common.auth import get_claims, require_role, require_service_key, user_uuid
from common.errors import ApiError
from common.http import api, as_uuid, page_params, path_uuid, read_json
from . import orders as order_rules
from .models import CONDITIONS, OPEN_STATUSES, ORDER_STATUSES, PAYMENT_METHODS, Offer, OrderItem, Order, Part, Review
from .serializers import offer_json, order_json, part_json, review_json, supplier_ratings

log = logging.getLogger("s2")


# ------------------------------------------------------------------ helpers
def paged(rows, request, convert):
    page, size = page_params(request)
    total = len(rows) if isinstance(rows, list) else rows.count()
    chunk = rows[(page - 1) * size : page * size]
    return JsonResponse({"items": [convert(r) for r in chunk], "page": page, "pageSize": size, "total": total})


def text_field(data, name, max_length, required=False):
    value = data.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(400, "VALIDATION_ERROR", f"{name} is required", name)
        return ""
    if not isinstance(value, str):
        raise ApiError(400, "VALIDATION_ERROR", f"{name} must be a string", name)
    value = value.strip()
    if len(value) > max_length:
        raise ApiError(400, "VALIDATION_ERROR", f"{name} is too long (at most {max_length} characters)", name)
    return value


def whole_number(data, name, minimum):
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        kind = "a positive integer" if minimum > 0 else "a whole number of 0 or more"
        raise ApiError(400, "VALIDATION_ERROR", f"{name} must be {kind}", name)
    return value


def wilaya_list(data, name="deliveryWilayas"):
    value = data.get(name, [])
    if not isinstance(value, list) or not all(isinstance(w, str) and 0 < len(w.strip()) <= 10 for w in value):
        raise ApiError(400, "VALIDATION_ERROR", f"{name} must be a list of wilaya codes", name)
    return [w.strip() for w in value]


@api("GET")
def health(request):
    return JsonResponse({"status": "ok"})


@api("GET", "POST", "PUT", "PATCH", "DELETE")
def not_found(request, *args, **kwargs):
    raise ApiError(404, "NOT_FOUND", "Route not found")


# ------------------------------------------------------------------ catalogue (public)
def vehicle_matches(part, wanted):
    for v in part.compatible_vehicles or []:
        v = v.lower()
        if v == "universal" or v in wanted or wanted in v:
            return True
    return False


@api("GET")
def parts_search(request):
    """?q= searches name, brand, reference and category. Filters: brand, category, vehicle. Cached (see cache.py)."""
    return cached_json(request, lambda: search_parts(request))


def search_parts(request):
    q = (request.GET.get("q") or "").strip().lower()
    vehicle = (request.GET.get("vehicle") or "").strip().lower()
    queryset = Part.objects.all()
    if request.GET.get("brand"):
        queryset = queryset.filter(brand=request.GET["brand"])
    if request.GET.get("category"):
        queryset = queryset.filter(category=request.GET["category"])
    parts = list(queryset)
    if q:
        parts = [p for p in parts if any(q in (v or "").lower() for v in (p.name, p.brand, p.reference, p.category))]
    if vehicle:
        parts = [p for p in parts if vehicle_matches(p, vehicle)]

    page, size = page_params(request)
    chunk = parts[(page - 1) * size : page * size]
    stats = {
        r["part_id"]: r
        for r in Offer.objects.filter(part_id__in=[p.id for p in chunk], active=True)
        .values("part_id")
        .annotate(min_price=Min("price"), n=Count("id"))
    }
    used = set(Offer.objects.filter(part_id__in=[p.id for p in chunk], active=True, condition="USED").values_list("part_id", flat=True))
    items = []
    for part in chunk:
        data = part_json(part)
        row = stats.get(part.id)
        data["offersCount"] = row["n"] if row else 0
        if row:
            data["minPrice"] = row["min_price"]
        data["hasUsed"] = part.id in used
        items.append(data)
    return JsonResponse({"items": items, "page": page, "pageSize": size, "total": len(parts)})


@api("GET")
def part_detail(request, pk):
    return cached_json(request, lambda: part_page(request, pk))


def part_page(request, pk):
    try:
        part = Part.objects.get(pk=path_uuid(pk, "Part"))
    except Part.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Part not found")
    offers = list(part.offers.filter(active=True).order_by("price", "id"))
    ratings = supplier_ratings([o.supplier_id for o in offers])
    return JsonResponse({"part": part_json(part), "offers": [offer_json(o, ratings) for o in offers]})


@api("GET")
def parts_compare(request):
    """?ids=<offerId>,<offerId>,<offerId>: 1 to 3 offers side by side, each with its part."""
    raw = [i for i in (request.GET.get("ids") or "").split(",") if i]
    if not 1 <= len(raw) <= 3:
        raise ApiError(400, "VALIDATION_ERROR", "Pick 1 to 3 offers", "ids")
    try:
        ids = [uuid.UUID(i) for i in raw]
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", "ids must be offer ids", "ids")
    found = {o.id: o for o in Offer.objects.select_related("part").filter(id__in=ids)}
    offers = [found[i] for i in ids if i in found]
    ratings = supplier_ratings([o.supplier_id for o in offers])
    return JsonResponse({"items": [{**offer_json(o, ratings), "part": part_json(o.part)} for o in offers]})


@api("GET")
def supplier_reviews(request, pk):
    """Public. A supplier with no review yet simply has an empty list and average 0."""
    supplier = path_uuid(pk, "Supplier")
    reviews = list(Review.objects.filter(supplier_id=supplier))
    average = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else 0
    return JsonResponse({"average": average, "items": [review_json(r) for r in reviews]})


# ------------------------------------------------------------------ supplier offers
@api("GET", "POST")
def offers_collection(request):
    claims = get_claims(request)
    require_role(claims, ("SUPPLIER",), need_approved=True)
    me = user_uuid(claims)
    if request.method == "GET":
        queryset = Offer.objects.select_related("part").filter(supplier_id=me).order_by("-created_at", "-id")
        return paged(queryset, request, lambda o: {**offer_json(o), "part": part_json(o.part)})

    data = read_json(request)
    part_id = as_uuid(data.get("partId"), "partId")
    price = whole_number(data, "price", 1)
    stock = whole_number(data, "stock", 0)
    condition = data.get("condition", "NEW")
    if condition not in CONDITIONS:
        raise ApiError(400, "VALIDATION_ERROR", "condition must be NEW or USED", "condition")
    warranty = whole_number(data, "warrantyMonths", 0) if "warrantyMonths" in data else 0
    wilayas = wilaya_list(data)
    try:
        part = Part.objects.get(pk=part_id)
    except Part.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Part not found", "partId")
    contact = notify.public_user(me) or {}
    offer = Offer.objects.create(
        part=part, supplier_id=me, supplier_name=str(contact.get("fullName", ""))[:120], price=price,
        stock=stock, condition=condition, warranty_months=warranty, delivery_wilayas=wilayas,
    )
    return JsonResponse(offer_json(offer), status=201)


@api("PATCH", "DELETE")
def offer_detail(request, pk):
    claims = get_claims(request)
    require_role(claims, ("SUPPLIER",), need_approved=True)
    try:
        offer = Offer.objects.get(pk=path_uuid(pk, "Offer"))
    except Offer.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Offer not found")
    if offer.supplier_id != user_uuid(claims):
        raise ApiError(403, "FORBIDDEN", "Not your offer")

    if request.method == "DELETE":
        in_open_order = OrderItem.objects.filter(offer=offer, order__status__in=OPEN_STATUSES).exists()
        if in_open_order:
            raise ApiError(409, "STATE_CONFLICT", "This offer is in an open order, deactivate it instead")
        offer.delete()
        return HttpResponse(status=204)

    data = read_json(request)
    if "price" in data:
        offer.price = whole_number(data, "price", 1)
    if "stock" in data:
        offer.stock = whole_number(data, "stock", 0)
    if "warrantyMonths" in data:
        offer.warranty_months = whole_number(data, "warrantyMonths", 0)
    if "deliveryWilayas" in data:
        offer.delivery_wilayas = wilaya_list(data)
    if "active" in data:
        if not isinstance(data["active"], bool):
            raise ApiError(400, "VALIDATION_ERROR", "active must be true or false", "active")
        offer.active = data["active"]
    offer.save()
    return JsonResponse(offer_json(offer))


# ------------------------------------------------------------------ orders
def visible_orders(claims):
    queryset = Order.objects.prefetch_related("items")
    role, me = claims.get("role"), user_uuid(claims)
    if role == "DRIVER":
        return queryset.filter(driver_id=me)
    if role == "SUPPLIER":
        return queryset.filter(items__supplier_id=me).distinct()
    return queryset


def _place(request, claims):
    require_role(claims, ("DRIVER",))
    data = read_json(request)
    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError(400, "VALIDATION_ERROR", "Cart is empty", "items")
    if len(raw_items) > 50:
        raise ApiError(400, "VALIDATION_ERROR", "A cart holds at most 50 lines", "items")
    lines = []
    for item in raw_items:
        if not isinstance(item, dict):
            raise ApiError(400, "VALIDATION_ERROR", "Every cart line needs offerId and qty", "items")
        qty = item.get("qty")
        if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
            raise ApiError(400, "VALIDATION_ERROR", "qty must be 1 or more", "items")
        lines.append((as_uuid(item.get("offerId"), "items"), qty))
    address = text_field(data, "deliveryAddress", 255, required=True)
    wilaya = text_field(data, "wilaya", 10, required=True)
    method = data.get("paymentMethod", "CASH")
    if method not in PAYMENT_METHODS:
        raise ApiError(400, "VALIDATION_ERROR", "paymentMethod must be CASH or SANDBOX", "paymentMethod")

    driver = user_uuid(claims)
    contact = notify.public_user(driver) or {}
    order = order_rules.place_order(driver, str(contact.get("fullName", ""))[:120], lines, address, wilaya, method)
    return JsonResponse(order_json(order, with_driver=True), status=201)


def _list(request, claims):
    require_role(claims, ("DRIVER", "SUPPLIER", "ADMIN"), need_approved=True)
    queryset = visible_orders(claims)
    status = request.GET.get("status")
    if status:
        wanted = [s.strip() for s in status.split(",") if s.strip()]
        if any(s not in ORDER_STATUSES for s in wanted):
            raise ApiError(400, "VALIDATION_ERROR", "unknown status", "status")
        queryset = queryset.filter(status__in=wanted)
    return paged(queryset, request, lambda o: order_json(o, with_driver=True))


@api("GET", "POST")
def orders_collection(request):
    claims = get_claims(request)
    return _place(request, claims) if request.method == "POST" else _list(request, claims)


@api("GET")
def order_detail(request, pk):
    claims = get_claims(request)
    require_role(claims, ("DRIVER", "SUPPLIER", "ADMIN"), need_approved=True)
    try:
        order = Order.objects.prefetch_related("items").get(pk=path_uuid(pk, "Order"))
    except Order.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Order not found")
    me, role = user_uuid(claims), claims["role"]
    mine = role == "ADMIN" or order.driver_id == me or any(i.supplier_id == me for i in order.items.all())
    if not mine:
        raise ApiError(403, "FORBIDDEN", "Not your order")
    return JsonResponse(order_json(order, with_driver=True))


@api("PATCH")
def order_status(request, pk):
    """SUPPLIER/ADMIN: CONFIRMED, SHIPPED, DELIVERED, CANCELLED. DRIVER: cancel while PENDING."""
    claims = get_claims(request)
    require_role(claims, ("DRIVER", "SUPPLIER", "ADMIN"), need_approved=True)
    data = read_json(request)
    target = data.get("status")
    if target not in ORDER_STATUSES:
        raise ApiError(400, "VALIDATION_ERROR", "status is not valid", "status")
    reason = text_field(data, "reason", 255)
    order = order_rules.change_status(path_uuid(pk, "Order"), claims["role"], user_uuid(claims), target, reason)
    return JsonResponse(order_json(Order.objects.prefetch_related("items").get(pk=order.pk), with_driver=True))


@api("POST")
def order_review(request, pk):
    """One review per DELIVERED order. It is recorded for the order's first supplier."""
    claims = get_claims(request)
    require_role(claims, ("DRIVER",))
    data = read_json(request)
    rating = data.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ApiError(400, "VALIDATION_ERROR", "rating must be a whole number from 1 to 5", "rating")
    comment = text_field(data, "comment", 1000)
    from django.db import transaction

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=path_uuid(pk, "Order"), driver_id=user_uuid(claims))
        except Order.DoesNotExist:
            raise ApiError(404, "NOT_FOUND", "Order not found")
        if order.status != "DELIVERED":
            raise ApiError(422, "BUSINESS_RULE", "You can review only after delivery")
        if order.reviewed:
            raise ApiError(409, "ALREADY_REVIEWED", "You already reviewed this order")
        first = order.items.first()
        review = Review.objects.create(
            order=order, supplier_id=first.supplier_id, rating=rating, comment=comment, author_name=order.driver_name
        )
        order.reviewed = True
        order.save(update_fields=["reviewed"])
    return JsonResponse(review_json(review))


# ------------------------------------------------------------------ internal (service to service)
@api("POST")
def payment_result(request, pk):
    """S5 reports the result of an online payment. S5 itself notifies the driver, so S2 sends nothing."""
    require_service_key(request)
    data = read_json(request)
    status = data.get("status")
    if status not in ("PAID", "FAILED"):
        raise ApiError(400, "VALIDATION_ERROR", "status must be PAID or FAILED", "status")
    updated = Order.objects.filter(pk=path_uuid(pk, "Order")).update(payment_status=status)
    if not updated:
        raise ApiError(404, "NOT_FOUND", "Order not found")
    return HttpResponse(status=204)

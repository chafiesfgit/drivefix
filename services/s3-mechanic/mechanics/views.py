import logging
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Count
from django.http import HttpResponse, JsonResponse

from common import notify
from common.auth import get_claims, require_role, user_uuid
from common.errors import ApiError
from common.http import api, as_uuid, page_params, path_uuid, read_json
from . import slots
from .models import BLOCKING_STATUSES, PLACES, STATUSES, Booking, MechanicProfile, Review, Service

log = logging.getLogger("s3")


# ------------------------------------------------------------------ helpers
def local_now():
    return datetime.now(dt_timezone(timedelta(hours=settings.LOCAL_UTC_OFFSET_HOURS)))


def iso(value):
    return value.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def paged(items, request, convert):
    page, size = page_params(request)
    total = len(items) if isinstance(items, list) else items.count()
    rows = items[(page - 1) * size : page * size]
    return JsonResponse({"items": [convert(r) for r in rows], "page": page, "pageSize": size, "total": total})


def rating_stats(mechanic_ids):
    """{mechanic_id: (average rounded to 1 decimal, number of reviews)} computed from real reviews."""
    rows = Review.objects.filter(mechanic_id__in=mechanic_ids).values("mechanic_id").annotate(avg=Avg("rating"), n=Count("id"))
    return {r["mechanic_id"]: (round(r["avg"], 1), r["n"]) for r in rows}


def profile_json(profile, stats=None):
    avg, count = (stats or rating_stats([profile.user_id])).get(profile.user_id, (None, 0))
    rating = avg if avg is not None else profile.base_rating
    data = {
        "userId": str(profile.user_id),
        "garageName": profile.garage_name,
        "wilaya": profile.wilaya,
        "offersMobile": profile.offers_mobile,
        "specialties": profile.specialties or [],
        "workingHours": profile.working_hours or {},
        "reviewsCount": count,
    }
    for key, value in (
        ("address", profile.address),
        ("lat", profile.lat),
        ("lng", profile.lng),
        ("bio", profile.bio),
        ("rating", rating),
    ):
        if value not in (None, ""):
            data[key] = value
    return data


def service_json(service):
    return {
        "id": str(service.id),
        "mechanicId": str(service.mechanic_id),
        "name": service.name,
        "price": service.price,
        "durationMin": service.duration_min,
        "active": service.active,
    }


def booking_json(booking):
    data = {
        "id": str(booking.id),
        "driverId": str(booking.driver_id),
        "mechanicId": str(booking.mechanic_id),
        "serviceId": str(booking.service_id) if booking.service_id else None,
        "price": booking.price,
        "date": booking.date.isoformat(),
        "startTime": booking.start_time,
        "place": booking.place,
        "status": booking.status,
        "createdAt": iso(booking.created_at),
        "serviceName": booking.service_name,
        "garageName": booking.mechanic.garage_name,
    }
    for key, value in (
        ("clientAddress", booking.client_address),
        ("vehicle", booking.vehicle),
        ("note", booking.note),
        ("driverName", booking.driver_name),
        ("driverPhone", booking.driver_phone),
    ):
        if value:
            data[key] = value
    return data


def review_json(review):
    data = {
        "id": str(review.id),
        "bookingId": str(review.booking_id),
        "mechanicId": str(review.mechanic_id),
        "rating": review.rating,
        "createdAt": iso(review.created_at),
    }
    if review.comment:
        data["comment"] = review.comment
    if review.author_name:
        data["authorName"] = review.author_name
    return data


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


def positive_int(data, name):
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ApiError(400, "VALIDATION_ERROR", f"{name} must be a positive integer", name)
    return value


def busy_intervals(mechanic_id, day, exclude_booking=None):
    queryset = Booking.objects.filter(mechanic_id=mechanic_id, date=day, status__in=BLOCKING_STATUSES)
    if exclude_booking:
        queryset = queryset.exclude(pk=exclude_booking)
    return [(slots.to_min(b.start_time), slots.to_min(b.start_time) + b.duration_min) for b in queryset]


def slots_for(profile, day, duration_min):
    today = local_now()
    if day < today.date():
        return []
    now_minutes = today.hour * 60 + today.minute if day == today.date() else None
    return slots.free_slots(
        day,
        profile.working_hours,
        duration_min,
        busy_intervals(profile.user_id, day),
        now_minutes,
        (settings.DEFAULT_OPEN, settings.DEFAULT_CLOSE),
    )


def get_profile_or_404(pk):
    try:
        return MechanicProfile.objects.get(pk=path_uuid(pk, "Mechanic"))
    except MechanicProfile.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Mechanic not found")


# ------------------------------------------------------------------ basics
@api("GET")
def health(request):
    return JsonResponse({"status": "ok"})


@api("GET", "POST", "PUT", "PATCH", "DELETE")
def not_found(request, *args, **kwargs):
    raise ApiError(404, "NOT_FOUND", "Route not found")


# ------------------------------------------------------------------ public catalogue
@api("GET")
def mechanics_list(request):
    """Public. Filters: wilaya, specialty, atClient=true, minRating. Best rated first."""
    wilaya = request.GET.get("wilaya")
    specialty = request.GET.get("specialty")
    at_client = request.GET.get("atClient")
    min_rating = request.GET.get("minRating")
    if at_client not in (None, "", "true", "false"):
        raise ApiError(400, "VALIDATION_ERROR", "atClient must be true or false", "atClient")
    minimum = 0.0
    if min_rating not in (None, ""):
        try:
            minimum = float(min_rating)
        except ValueError:
            raise ApiError(400, "VALIDATION_ERROR", "minRating must be a number", "minRating")

    profiles = MechanicProfile.objects.all()
    if wilaya:
        profiles = profiles.filter(wilaya=wilaya)
    if at_client == "true":
        profiles = profiles.filter(offers_mobile=True)
    profiles = list(profiles)
    if specialty:  # specialties is a JSON list: filtered here so it works on SQLite and PostgreSQL alike
        profiles = [p for p in profiles if specialty in (p.specialties or [])]
    stats = rating_stats([p.user_id for p in profiles])
    rows = [(p, profile_json(p, stats)) for p in profiles]
    rows = [r for r in rows if (r[1].get("rating") or 0) >= minimum]
    rows.sort(key=lambda r: (-(r[1].get("rating") or 0), r[1]["garageName"].lower()))
    return paged([r[1] for r in rows], request, lambda item: item)


@api("GET")
def mechanic_detail(request, pk):
    profile = get_profile_or_404(pk)
    return JsonResponse(
        {
            "profile": profile_json(profile),
            "services": [service_json(s) for s in profile.services.filter(active=True)],
            "reviews": [review_json(r) for r in profile.reviews.all()],
        }
    )


@api("GET")
def mechanic_slots(request, pk):
    """Free start times of one day. ?serviceId= sets the slot length (default: shortest active service)."""
    profile = get_profile_or_404(pk)
    raw = request.GET.get("date")
    day = slots.parse_day(raw) if raw else local_now().date()
    if day is None:
        raise ApiError(400, "VALIDATION_ERROR", "date must look like 2026-12-31", "date")
    active = list(profile.services.filter(active=True))
    chosen = next((s for s in active if str(s.id) == request.GET.get("serviceId")), None)
    duration = chosen.duration_min if chosen else min([s.duration_min for s in active] + [60])
    return JsonResponse({"date": day.isoformat(), "slots": slots_for(profile, day, duration)})


# ------------------------------------------------------------------ mechanic: own profile and services
@api("PUT")
def my_profile(request):
    claims = get_claims(request)
    require_role(claims, ("MECHANIC",), need_approved=True)
    data = read_json(request)
    garage_name = text_field(data, "garageName", 120, required=True)
    wilaya = text_field(data, "wilaya", 2, required=True)

    specialties = data.get("specialties", [])
    if not isinstance(specialties, list) or not all(isinstance(s, str) and s.strip() for s in specialties):
        raise ApiError(400, "VALIDATION_ERROR", "specialties must be a list of names", "specialties")
    working_hours = data.get("workingHours", {})
    if not isinstance(working_hours, dict) or not all(isinstance(v, str) for v in working_hours.values()):
        raise ApiError(400, "VALIDATION_ERROR", "workingHours must look like {\"sat-thu\": \"08:00-17:00\"}", "workingHours")
    for label, hours in working_hours.items():
        if not slots.valid_working_hours(label, hours):
            raise ApiError(400, "VALIDATION_ERROR", f"workingHours '{label}': '{hours}' is not understood", "workingHours")
    for name in ("lat", "lng"):
        value = data.get(name)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ApiError(400, "VALIDATION_ERROR", f"{name} must be a number", name)
    offers_mobile = data.get("offersMobile", False)
    if not isinstance(offers_mobile, bool):
        raise ApiError(400, "VALIDATION_ERROR", "offersMobile must be true or false", "offersMobile")

    values = {
        "garage_name": garage_name,
        "wilaya": wilaya,
        "address": text_field(data, "address", 255),
        "bio": text_field(data, "bio", 2000),
        "lat": data.get("lat"),
        "lng": data.get("lng"),
        "specialties": [s.strip() for s in specialties],
        "working_hours": working_hours,
        "offers_mobile": offers_mobile,
    }
    profile, _ = MechanicProfile.objects.update_or_create(user_id=user_uuid(claims), defaults=values)
    return JsonResponse(profile_json(profile))


@api("GET", "POST")
def my_services(request):
    claims = get_claims(request)
    if request.method == "GET":
        require_role(claims, ("MECHANIC",))
        return JsonResponse(
            {"items": [service_json(s) for s in Service.objects.filter(mechanic_id=user_uuid(claims))]}
        )

    require_role(claims, ("MECHANIC",), need_approved=True)
    data = read_json(request)
    name = text_field(data, "name", 120, required=True)
    price = positive_int(data, "price")
    duration = positive_int(data, "durationMin")
    try:
        profile = MechanicProfile.objects.get(pk=user_uuid(claims))
    except MechanicProfile.DoesNotExist:
        raise ApiError(422, "BUSINESS_RULE", "Create your garage profile first")
    service = Service.objects.create(mechanic=profile, name=name, price=price, duration_min=duration)
    return JsonResponse(service_json(service), status=201)


def _own_service(claims, pk):
    try:
        return Service.objects.get(pk=path_uuid(pk, "Service"), mechanic_id=user_uuid(claims))
    except Service.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Service not found")


@api("PATCH", "DELETE")
def my_service_detail(request, pk):
    claims = get_claims(request)
    require_role(claims, ("MECHANIC",))
    service = _own_service(claims, pk)
    if request.method == "DELETE":
        service.delete()
        return HttpResponse(status=204)

    data = read_json(request)
    if "name" in data:
        service.name = text_field(data, "name", 120, required=True)
    if "price" in data:
        service.price = positive_int(data, "price")
    if "durationMin" in data:
        service.duration_min = positive_int(data, "durationMin")
    if "active" in data:
        if not isinstance(data["active"], bool):
            raise ApiError(400, "VALIDATION_ERROR", "active must be true or false", "active")
        service.active = data["active"]
    service.save()
    return JsonResponse(service_json(service))


# ------------------------------------------------------------------ bookings
# status after the change -> (event, who is told, notification type). IN_PROGRESS tells nobody.
BOOKING_EVENTS = {
    "PENDING": ("booking.requested", "mechanic", "BOOKING_REQUESTED"),
    "CONFIRMED": ("booking.confirmed", "driver", "BOOKING_CONFIRMED"),
    "REJECTED": ("booking.rejected", "driver", "BOOKING_REJECTED"),
    "CANCELLED": ("booking.cancelled", "mechanic", "BOOKING_CANCELLED"),
    "DONE": ("booking.done", "driver", "BOOKING_DONE"),
}

NEXT_STATUS = {
    "PENDING": ("CONFIRMED", "REJECTED", "CANCELLED"),
    "CONFIRMED": ("IN_PROGRESS", "CANCELLED"),
    "IN_PROGRESS": ("DONE",),
    "DONE": (),
    "REJECTED": (),
    "CANCELLED": (),
}


def announce(booking):
    """After the database commit: tell the other side (RabbitMQ, or HTTP to S6 as a fallback)."""
    rule = BOOKING_EVENTS.get(booking.status)
    if not rule:
        return
    event, target, notification_type = rule
    recipient = booking.mechanic_id if target == "mechanic" else booking.driver_id
    data = {
        "bookingId": str(booking.id),
        "driverId": str(booking.driver_id),
        "mechanicId": str(booking.mechanic_id),
        "status": booking.status,
        "serviceName": booking.service_name,
        "date": booking.date.isoformat(),
        "startTime": booking.start_time,
    }
    notify.emit(event, data, recipient, notification_type, {"date": data["date"], "startTime": booking.start_time})


def _create_booking(request, claims):
    require_role(claims, ("DRIVER",))
    data = read_json(request)
    mechanic_id = as_uuid(data.get("mechanicId"), "mechanicId")
    service_id = as_uuid(data.get("serviceId"), "serviceId")
    try:
        service = Service.objects.select_related("mechanic").get(pk=service_id, mechanic_id=mechanic_id, active=True)
    except Service.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Mechanic or service not found")
    profile = service.mechanic

    day = slots.parse_day(data.get("date"))
    if day is None:
        raise ApiError(400, "VALIDATION_ERROR", "date must look like 2026-12-31", "date")
    start = data.get("startTime")
    if not slots.valid_time(start):
        raise ApiError(400, "VALIDATION_ERROR", "startTime must look like 09:30", "startTime")
    if day < local_now().date():
        raise ApiError(400, "VALIDATION_ERROR", "date cannot be in the past", "date")
    place = data.get("place", "GARAGE")
    if place not in PLACES:
        raise ApiError(400, "VALIDATION_ERROR", "place must be GARAGE or AT_CLIENT", "place")
    address = text_field(data, "clientAddress", 255)
    if place == "AT_CLIENT":
        if not profile.offers_mobile:
            raise ApiError(422, "BUSINESS_RULE", "This mechanic does not come to your place", "place")
        if not address:
            raise ApiError(400, "VALIDATION_ERROR", "clientAddress is required", "clientAddress")
    vehicle = text_field(data, "vehicle", 120)
    note = text_field(data, "note", 1000)

    driver_id = user_uuid(claims)
    contact = notify.public_user(driver_id) or {}

    with transaction.atomic():
        # Lock the mechanic row so two drivers cannot book the same slot at the same time (PostgreSQL).
        MechanicProfile.objects.select_for_update().get(pk=profile.pk)
        if start not in slots_for(profile, day, service.duration_min):
            raise ApiError(409, "SLOT_TAKEN", "This time was just taken, pick another one", "startTime")
        booking = Booking.objects.create(
            driver_id=driver_id,
            mechanic=profile,
            service=service,
            service_name=service.name,
            duration_min=service.duration_min,
            price=service.price,
            date=day,
            start_time=start,
            place=place,
            client_address=address,
            vehicle=vehicle,
            note=note,
            driver_name=str(contact.get("fullName", ""))[:120],
            driver_phone=str(contact.get("phone", ""))[:32],
        )
        transaction.on_commit(lambda: announce(booking))
    return JsonResponse(booking_json(booking), status=201)


def _list_bookings(request, claims):
    require_role(claims, ("DRIVER", "MECHANIC"))
    me = user_uuid(claims)
    queryset = Booking.objects.select_related("mechanic")
    queryset = queryset.filter(driver_id=me) if claims["role"] == "DRIVER" else queryset.filter(mechanic_id=me)
    raw = request.GET.get("status")
    if raw:
        wanted = [s.strip() for s in raw.split(",") if s.strip()]
        unknown = [s for s in wanted if s not in STATUSES]
        if unknown:
            raise ApiError(400, "VALIDATION_ERROR", f"unknown status: {unknown[0]}", "status")
        queryset = queryset.filter(status__in=wanted)
    return paged(queryset, request, booking_json)


@api("GET", "POST")
def bookings_collection(request):
    claims = get_claims(request)
    return _create_booking(request, claims) if request.method == "POST" else _list_bookings(request, claims)


@api("PATCH")
def booking_status(request, pk):
    """Mechanic: CONFIRMED / REJECTED / IN_PROGRESS / DONE. Driver: CANCELLED only (up to 2 h before)."""
    claims = get_claims(request)
    require_role(claims, ("DRIVER", "MECHANIC"), need_approved=True)
    data = read_json(request)
    target = data.get("status")
    if target not in STATUSES:
        raise ApiError(400, "VALIDATION_ERROR", "status is not valid", "status")
    me = user_uuid(claims)
    role = claims["role"]

    with transaction.atomic():
        try:
            booking = Booking.objects.select_for_update().select_related("mechanic").get(pk=path_uuid(pk, "Booking"))
        except Booking.DoesNotExist:
            raise ApiError(404, "NOT_FOUND", "Booking not found")
        mine = booking.driver_id == me if role == "DRIVER" else booking.mechanic_id == me
        if not mine:
            raise ApiError(403, "FORBIDDEN", "Not your booking")
        if target not in NEXT_STATUS[booking.status]:
            raise ApiError(409, "STATE_CONFLICT", f"Cannot go from {booking.status} to {target}")
        if role == "DRIVER" and target != "CANCELLED":
            raise ApiError(403, "FORBIDDEN", "Drivers can only cancel")
        if role == "MECHANIC" and target == "CANCELLED":
            raise ApiError(403, "FORBIDDEN", "Reject the booking instead")
        if target == "CANCELLED":
            tz = dt_timezone(timedelta(hours=settings.LOCAL_UTC_OFFSET_HOURS))
            starts = datetime.combine(booking.date, datetime.strptime(booking.start_time, "%H:%M").time(), tzinfo=tz)
            if starts - local_now() < timedelta(hours=settings.CANCEL_MIN_HOURS):
                raise ApiError(422, "TOO_LATE", f"Too late to cancel (less than {settings.CANCEL_MIN_HOURS} hours before)")
        booking.status = target
        booking.save(update_fields=["status"])
        transaction.on_commit(lambda: announce(booking))
    return JsonResponse(booking_json(booking))


@api("POST")
def booking_review(request, pk):
    """One review per DONE booking, written by the driver. Body: rating 1..5, comment optional."""
    claims = get_claims(request)
    require_role(claims, ("DRIVER",))
    data = read_json(request)
    rating = data.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ApiError(400, "VALIDATION_ERROR", "rating must be a whole number from 1 to 5", "rating")
    comment = text_field(data, "comment", 1000)
    with transaction.atomic():
        try:
            booking = Booking.objects.select_for_update().get(pk=path_uuid(pk, "Booking"), driver_id=user_uuid(claims))
        except Booking.DoesNotExist:
            raise ApiError(404, "NOT_FOUND", "Booking not found")
        if booking.status != "DONE":
            raise ApiError(422, "BUSINESS_RULE", "You can review only after the service")
        if booking.reviewed:
            raise ApiError(409, "ALREADY_REVIEWED", "You already reviewed this booking")
        review = Review.objects.create(
            booking=booking,
            mechanic_id=booking.mechanic_id,
            rating=rating,
            comment=comment,
            author_name=booking.driver_name,
        )
        booking.reviewed = True
        booking.save(update_fields=["reviewed"])
    return JsonResponse({"id": str(review.id), "rating": review.rating}, status=201)

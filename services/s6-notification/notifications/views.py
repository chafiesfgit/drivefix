import sys

from django.http import HttpResponse, JsonResponse

from common.auth import get_claims, require_role, require_service_key, user_uuid
from common.errors import ApiError
from common.http import api, as_uuid, page_params, path_uuid, read_json
from . import services
from .models import LANGUAGES, Notification, SmsLog


# ---------------------------------------------------------------- basics
@api("GET")
def health(request):
    return JsonResponse({"status": "ok"})


@api("GET", "POST", "PUT", "PATCH", "DELETE")
def not_found(request, *args, **kwargs):
    raise ApiError(404, "NOT_FOUND", "Route not found")


def _page(queryset, request, convert):
    page, size = page_params(request)
    total = queryset.count()
    rows = queryset[(page - 1) * size : page * size]
    return JsonResponse({"items": [convert(r) for r in rows], "page": page, "pageSize": size, "total": total})


# ---------------------------------------------------------------- /notifications
def _create(request):
    """Service-to-service: create an in-app notification from type + variables (+ language)."""
    require_service_key(request)
    data = read_json(request)
    user_id = as_uuid(data.get("userId"), "userId")
    type_ = data.get("type")
    if not isinstance(type_, str) or not type_.strip() or len(type_) > 40:
        raise ApiError(400, "VALIDATION_ERROR", "type is required (at most 40 characters)", "type")
    variables = data.get("variables", {})
    if variables is None:
        variables = {}
    if not isinstance(variables, dict):
        raise ApiError(400, "VALIDATION_ERROR", "variables must be an object", "variables")
    language = data.get("language")
    if language is not None and language not in LANGUAGES:
        raise ApiError(400, "VALIDATION_ERROR", "language must be ar, fr or en", "language")
    notification = services.create_notification(user_id, type_.strip(), variables, language, strict=True)
    return JsonResponse(services.notification_json(notification), status=201)


def _list(request):
    """Own notifications, newest first. ?unread=true keeps only the unread ones."""
    claims = get_claims(request)
    queryset = Notification.objects.filter(user_id=user_uuid(claims))
    unread = request.GET.get("unread")
    if unread not in (None, ""):
        if unread.lower() not in ("true", "false"):
            raise ApiError(400, "VALIDATION_ERROR", "unread must be true or false", "unread")
        if unread.lower() == "true":
            queryset = queryset.filter(read=False)
    return _page(queryset.order_by("-created_at", "-id"), request, services.notification_json)


@api("GET", "POST")
def notifications_collection(request):
    return _create(request) if request.method == "POST" else _list(request)


@api("GET")
def unread_count(request):
    claims = get_claims(request)
    return JsonResponse({"count": Notification.objects.filter(user_id=user_uuid(claims), read=False).count()})


@api("PATCH")
def mark_read(request, pk):
    claims = get_claims(request)
    try:
        notification = Notification.objects.get(pk=path_uuid(pk, "Notification"))
    except Notification.DoesNotExist:
        raise ApiError(404, "NOT_FOUND", "Notification not found")
    if notification.user_id != user_uuid(claims):
        raise ApiError(403, "FORBIDDEN", "This is not your notification")
    if not notification.read:
        notification.read = True
        notification.save(update_fields=["read"])
    return JsonResponse(services.notification_json(notification))


@api("POST")
def read_all(request):
    claims = get_claims(request)
    Notification.objects.filter(user_id=user_uuid(claims), read=False).update(read=True)
    return HttpResponse(status=204)


# ---------------------------------------------------------------- /sms and /admin/sms-log
@api("POST")
def sms_send(request):
    """Mock SMS: print the full text in this console (so the OTP can be read) and keep it in sms_log."""
    require_service_key(request)
    data = read_json(request)
    phone, text = data.get("phone"), data.get("text")
    if not isinstance(phone, str) or not phone.strip() or len(phone) > 32:
        raise ApiError(400, "VALIDATION_ERROR", "phone is required (at most 32 characters)", "phone")
    if not isinstance(text, str) or not text.strip():
        raise ApiError(400, "VALIDATION_ERROR", "text is required", "text")
    sms = SmsLog.objects.create(phone=phone.strip(), text=text, status="SENT")
    line = "-" * 64
    sys.stdout.write(f"\n{line}\n SMS to {sms.phone}\n {sms.text}\n{line}\n\n")
    sys.stdout.flush()
    return JsonResponse({"id": str(sms.id), "status": sms.status})


def _sms_json(sms):
    return {
        "id": str(sms.id),
        "phone": sms.phone,
        "text": sms.text,
        "status": sms.status,
        "createdAt": services.iso(sms.created_at),
    }


@api("GET")
def sms_log(request):
    claims = get_claims(request)
    require_role(claims, ("ADMIN",))
    return _page(SmsLog.objects.order_by("-created_at", "-id"), request, _sms_json)

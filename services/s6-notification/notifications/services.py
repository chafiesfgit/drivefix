"""Business logic of S6: templates, rendering and creating notifications."""
import re
from datetime import timezone as dt_timezone

from django.conf import settings

from common.errors import ApiError
from .default_templates import DEFAULTS
from .models import LANGUAGES, Notification, Template

VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def iso(value):
    return value.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def notification_json(n):
    return {
        "id": str(n.id),
        "userId": str(n.user_id),
        "type": n.type,
        "title": n.title,
        "body": n.body,
        "read": n.read,
        "createdAt": iso(n.created_at),
    }


def find_template(type_, language):
    """Database first, then built-in. The wanted language first, then English. None if unknown type."""
    for lang in (language, "en"):
        row = Template.objects.filter(type=type_, language=lang).first()
        if row:
            return row.title, row.body
        built_in = DEFAULTS.get(type_, {}).get(lang)
        if built_in:
            return built_in
    return None


def missing_variables(template, variables):
    title, body = template
    names = VARIABLE.findall(f"{title} {body}")
    return sorted({n for n in names if n not in variables})


def render(text, variables):
    return VARIABLE.sub(lambda m: str(variables.get(m.group(1), "")), text)


def create_notification(user_id, type_, variables, language=None, strict=True):
    """Create one in-app notification from a template.

    strict=True  (HTTP path): a missing variable is a 400, as the contract says.
    strict=False (event path): a missing variable becomes an empty text, because nobody is
    waiting for an error message and a half-filled notification is better than none.
    """
    language = language if language in LANGUAGES else settings.DEFAULT_LANGUAGE
    template = find_template(type_, language)
    if template is None:
        # Unknown type: still store something readable instead of losing the message.
        title, body = type_, ", ".join(f"{k}={v}" for k, v in variables.items())
    else:
        missing = missing_variables(template, variables)
        if missing and strict:
            raise ApiError(400, "VALIDATION_ERROR", f"Missing variable(s): {', '.join(missing)}", "variables")
        title, body = render(template[0], variables), render(template[1], variables)
    return Notification.objects.create(
        user_id=user_id, type=type_, title=title, body=body, language=language
    )

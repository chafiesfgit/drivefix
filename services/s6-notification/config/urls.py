from django.urls import include, path, re_path

from notifications import views

api_patterns = [
    path("health", views.health),
    path("notifications", views.notifications_collection),
    path("notifications/unread-count", views.unread_count),
    path("notifications/read-all", views.read_all),
    path("notifications/<str:pk>/read", views.mark_read),
    path("sms", views.sms_send),
    path("admin/sms-log", views.sms_log),
]

urlpatterns = [
    path("health", views.health),
    path("api/v1/", include(api_patterns)),
    # Anything else: JSON 404 (never an HTML page)
    re_path(r"^.*$", views.not_found),
]

from django.urls import include, path, re_path

from mechanics import views

api_patterns = [
    path("health", views.health),
    path("mechanics", views.mechanics_list),
    # "me" routes first: they must not be read as a mechanic id
    path("mechanics/me", views.my_profile),
    path("mechanics/me/services", views.my_services),
    path("mechanics/me/services/<str:pk>", views.my_service_detail),
    path("mechanics/<str:pk>", views.mechanic_detail),
    path("mechanics/<str:pk>/slots", views.mechanic_slots),
    path("bookings", views.bookings_collection),
    path("bookings/<str:pk>/status", views.booking_status),
    path("bookings/<str:pk>/review", views.booking_review),
]

urlpatterns = [
    path("health", views.health),
    path("api/v1/", include(api_patterns)),
    re_path(r"^.*$", views.not_found),
]

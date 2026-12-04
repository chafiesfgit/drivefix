from django.urls import include, path, re_path

from parts import views

api_patterns = [
    path("health", views.health),
    path("parts", views.parts_search),
    path("parts/compare", views.parts_compare),  # before parts/<id>
    path("parts/<str:pk>", views.part_detail),
    path("offers", views.offers_collection),
    path("offers/<str:pk>", views.offer_detail),
    path("orders", views.orders_collection),
    path("orders/<str:pk>", views.order_detail),
    path("orders/<str:pk>/status", views.order_status),
    path("orders/<str:pk>/review", views.order_review),
    path("suppliers/<str:pk>/reviews", views.supplier_reviews),
    path("internal/payments/<str:pk>/result", views.payment_result),
]

urlpatterns = [
    path("health", views.health),
    path("api/v1/", include(api_patterns)),
    re_path(r"^.*$", views.not_found),
]

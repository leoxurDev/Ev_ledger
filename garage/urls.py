"""URL patterns for garage and Indian EV catalogue."""

from django.urls import path

from . import views

app_name = "garage"

urlpatterns = [
    path("", views.garage_list_view, name="list"),
    path("catalogue/", views.catalogue_search_view, name="catalogue"),
    path("catalogue/<int:pk>/copy/", views.copy_catalogue_car_view, name="copy_catalogue"),
    path("add-custom/", views.custom_car_create_view, name="add_custom"),
    path("<int:pk>/", views.car_detail_view, name="car_detail"),
    path("<int:pk>/edit/", views.car_edit_view, name="car_edit"),
    path("<int:pk>/delete/", views.car_delete_view, name="car_delete"),
]

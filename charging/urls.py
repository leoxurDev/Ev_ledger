"""URL patterns for dashboard, sessions, tariffs, and CSV exports."""

from django.urls import path

from . import views

app_name = "charging"

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("log/", views.session_create_view, name="log_session"),
    path("sessions/", views.session_list_view, name="sessions"),
    path("sessions/<int:pk>/edit/", views.session_edit_view, name="session_edit"),
    path("sessions/<int:pk>/delete/", views.session_delete_view, name="session_delete"),
    path("export/sessions.csv", views.export_sessions_csv_view, name="export_csv"),
    path("tariffs/<int:pk>/edit/", views.tariff_edit_view, name="tariff_edit"),
    path("tariffs/<int:pk>/delete/", views.tariff_delete_view, name="tariff_delete"),
    path("tariffs/<int:pk>/set-default/", views.tariff_set_default_view, name="tariff_set_default"),
]

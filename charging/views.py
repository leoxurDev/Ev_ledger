"""Views for dashboard, charging sessions, tariffs, and CSV exports."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from garage.models import OwnedCar
from notifications.services import send_dc_streak_alert_best_effort

from .calculations import compute_dc_streak, crossed_three_dc_threshold
from .exports import build_sessions_csv_response
from .forms import ChargingSessionForm, TariffForm
from .models import ChargingSession, Tariff
from .queries import get_dashboard_data

IST = ZoneInfo("Asia/Kolkata")


def _get_car_dc_streak_count(user, car: OwnedCar) -> int:
    charger_types = (
        ChargingSession.objects.filter(owner=user, car=car)
        .order_by("-charged_at", "-id")
        .values_list("charger_type", flat=True)[:51]
    )
    return compute_dc_streak(charger_types, lookback_limit=50).count


@login_required
def dashboard_view(request):
    """Main authenticated dashboard showing per-car summaries, charts, and DC reminders."""
    context = get_dashboard_data(request.user)
    return render(request, "charging/dashboard.html", context)


@login_required
def session_list_view(request):
    """Newest-first paginated list of charging sessions with optional car filter."""
    cars = OwnedCar.objects.filter(owner=request.user).order_by("name", "id")
    selected_car_id = (request.GET.get("car") or "").strip()
    selected_car = None

    sessions_qs = (
        ChargingSession.objects.filter(owner=request.user)
        .select_related("car", "tariff")
        .order_by("-charged_at", "-id")
    )

    if selected_car_id:
        selected_car = get_object_or_404(OwnedCar, pk=selected_car_id, owner=request.user)
        sessions_qs = sessions_qs.filter(car=selected_car)

    paginator = Paginator(sessions_qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "charging/session_list.html",
        {
            "page_obj": page_obj,
            "cars": cars,
            "selected_car": selected_car,
            "selected_car_id": selected_car_id,
        },
    )


@login_required
def session_create_view(request):
    """Log a new charging session and send a best-effort push alert if 3-DC threshold is crossed."""
    user_cars = OwnedCar.objects.filter(owner=request.user)
    if not user_cars.exists():
        messages.info(request, "Add a car to your garage before logging a charging session.")
        return redirect("garage:list")

    initial = {}
    preselect_car_id = request.GET.get("car")
    if preselect_car_id and user_cars.filter(pk=preselect_car_id).exists():
        initial["car"] = int(preselect_car_id)

    if request.method == "POST":
        form = ChargingSessionForm(request.POST, owner=request.user)
        if form.is_valid():
            car = form.cleaned_data["car"]
            before_count = _get_car_dc_streak_count(request.user, car)
            session = form.save()
            after_count = _get_car_dc_streak_count(request.user, car)

            if crossed_three_dc_threshold(before_count, after_count):
                send_dc_streak_alert_best_effort(
                    user=request.user,
                    car=car,
                    streak_count=after_count,
                )

            messages.success(
                request,
                f"Saved {session.charger_type} charge for {car.name}: "
                f"{session.kwh_added} kWh (₹{session.cost_inr}).",
            )
            return redirect("charging:dashboard")
    else:
        form = ChargingSessionForm(owner=request.user, initial=initial)

    return render(
        request,
        "charging/session_form.html",
        {
            "form": form,
            "mode": "create",
        },
    )


@login_required
def session_edit_view(request, pk: int):
    """Edit an existing charging session owned by the current user."""
    session = get_object_or_404(ChargingSession, pk=pk, owner=request.user)
    if request.method == "POST":
        form = ChargingSessionForm(request.POST, owner=request.user, instance=session)
        if form.is_valid():
            updated = form.save()
            messages.success(
                request,
                f"Updated session for {updated.car.name}: {updated.kwh_added} kWh (₹{updated.cost_inr}).",
            )
            return redirect("charging:sessions")
    else:
        form = ChargingSessionForm(owner=request.user, instance=session)

    return render(
        request,
        "charging/session_form.html",
        {
            "form": form,
            "session": session,
            "mode": "edit",
        },
    )


@login_required
def session_delete_view(request, pk: int):
    """Confirm and delete a charging session owned by the current user."""
    session = get_object_or_404(
        ChargingSession.objects.select_related("car"),
        pk=pk,
        owner=request.user,
    )
    if request.method == "POST":
        car_name = session.car.name
        session.delete()
        messages.success(request, f"Deleted charging session for '{car_name}'.")
        return redirect("charging:sessions")

    return render(request, "charging/session_confirm_delete.html", {"session": session})


@login_required
def export_sessions_csv_view(request):
    """Export all owned sessions or one owned car's sessions as UTF-8 CSV."""
    car_id = (request.GET.get("car") or "").strip()
    sessions_qs = (
        ChargingSession.objects.filter(owner=request.user)
        .select_related("car", "tariff")
        .order_by("-charged_at", "-id")
    )

    stamp = datetime.now(IST).strftime("%Y%m%d-%H%M")
    if car_id:
        car = get_object_or_404(OwnedCar, pk=car_id, owner=request.user)
        sessions_qs = sessions_qs.filter(car=car)
        safe_slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in car.name).strip("-") or "car"
        filename = f"evlog-{safe_slug}-{stamp}.csv"
    else:
        filename = f"evlog-all-sessions-{stamp}.csv"

    return build_sessions_csv_response(sessions_qs, filename=filename)


@login_required
def tariff_edit_view(request, pk: int):
    """Edit an existing user tariff preset without modifying past session snapshots."""
    tariff = get_object_or_404(Tariff, pk=pk, owner=request.user)
    if request.method == "POST":
        form = TariffForm(request.POST, instance=tariff, owner=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated tariff '{tariff.name}'.")
            return redirect("accounts:settings")
    else:
        form = TariffForm(instance=tariff, owner=request.user)

    return render(request, "charging/tariff_form.html", {"form": form, "tariff": tariff})


@login_required
def tariff_delete_view(request, pk: int):
    """Confirm and delete a tariff preset while preserving historical session costs."""
    tariff = get_object_or_404(Tariff, pk=pk, owner=request.user)
    linked_count = tariff.sessions.count()
    if request.method == "POST":
        name = tariff.name
        tariff.delete()
        messages.success(
            request,
            f"Deleted tariff '{name}'. Historical session costs remain preserved.",
        )
        return redirect("accounts:settings")

    return render(
        request,
        "charging/tariff_confirm_delete.html",
        {"tariff": tariff, "linked_count": linked_count},
    )


@login_required
@require_POST
def tariff_set_default_view(request, pk: int):
    """Set one user-owned tariff as the default tariff."""
    tariff = get_object_or_404(Tariff, pk=pk, owner=request.user)
    tariff.is_default = True
    tariff.save()
    messages.success(request, f"'{tariff.name}' is now your default tariff.")
    return redirect("accounts:settings")

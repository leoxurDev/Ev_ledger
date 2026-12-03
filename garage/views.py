"""Views for the Indian EV catalogue, user garage, and cycle imports."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from charging.models import ChargingSession
from charging.queries import get_car_detail_summary

from .forms import CycleImportForm, OwnedCarForm
from .models import CatalogueCar, OwnedCar


@login_required
def garage_list_view(request):
    """List all cars owned by the current user."""
    cars = (
        OwnedCar.objects.filter(owner=request.user)
        .select_related("catalogue_car")
        .annotate(session_count=Count("sessions"))
        .order_by("name", "id")
    )
    return render(request, "garage/garage_list.html", {"cars": cars})


@login_required
def catalogue_search_view(request):
    """Search and filter the Indian EV catalogue before copying a variant."""
    query = (request.GET.get("q") or "").strip()
    brand_filter = (request.GET.get("brand") or "").strip()

    entries = CatalogueCar.objects.all()
    if brand_filter:
        entries = entries.filter(brand__iexact=brand_filter)
    if query:
        entries = entries.filter(
            Q(brand__icontains=query)
            | Q(model__icontains=query)
            | Q(variant__icontains=query)
            | Q(category__icontains=query)
        )

    brands = list(
        CatalogueCar.objects.order_by("brand")
        .values_list("brand", flat=True)
        .distinct()
    )
    has_starter_only = CatalogueCar.objects.filter(is_starter=True).exists() and not CatalogueCar.objects.filter(
        is_starter=False
    ).exists()

    return render(
        request,
        "garage/catalogue_search.html",
        {
            "entries": entries,
            "brands": brands,
            "query": query,
            "brand_filter": brand_filter,
            "has_starter_only": has_starter_only,
            "total_catalogue_count": CatalogueCar.objects.count(),
        },
    )


@login_required
def copy_catalogue_car_view(request, pk: int):
    """Copy a catalogue variant into the user's garage with editable name and usable kWh."""
    catalogue_car = get_object_or_404(CatalogueCar, pk=pk)
    if request.method == "POST":
        form = OwnedCarForm(
            request.POST,
            owner=request.user,
            catalogue_car=catalogue_car,
        )
        if form.is_valid():
            car = form.save()
            messages.success(request, f"Added '{car.name}' to your garage.")
            return redirect("garage:car_detail", pk=car.pk)
    else:
        form = OwnedCarForm(owner=request.user, catalogue_car=catalogue_car)

    return render(
        request,
        "garage/car_form.html",
        {
            "form": form,
            "catalogue_car": catalogue_car,
            "mode": "copy",
        },
    )


@login_required
def custom_car_create_view(request):
    """Add a custom EV directly to the user's garage."""
    if request.method == "POST":
        form = OwnedCarForm(request.POST, owner=request.user)
        if form.is_valid():
            car = form.save()
            messages.success(request, f"Added '{car.name}' to your garage.")
            return redirect("garage:car_detail", pk=car.pk)
    else:
        form = OwnedCarForm(owner=request.user)

    return render(
        request,
        "garage/car_form.html",
        {
            "form": form,
            "catalogue_car": None,
            "mode": "custom",
        },
    )


@login_required
def car_detail_view(request, pk: int):
    """Display car stats, DC streak reminder, recent charges, and manufacturer cycle import."""
    car = get_object_or_404(
        OwnedCar.objects.select_related("catalogue_car"),
        pk=pk,
        owner=request.user,
    )
    cycle_form = CycleImportForm()
    if request.method == "POST" and request.POST.get("action") == "import_cycle":
        cycle_form = CycleImportForm(request.POST, request.FILES)
        if cycle_form.is_valid():
            reading = cycle_form.save(owner=request.user, car=car)
            messages.success(
                request,
                f"Imported manufacturer-reported cycle reading: {reading.cycle_count}.",
            )
            return redirect("garage:car_detail", pk=car.pk)

    summary = get_car_detail_summary(user=request.user, car=car)
    return render(
        request,
        "garage/car_detail.html",
        {
            "car": car,
            "summary": summary,
            "cycle_form": cycle_form,
            "latest_cycle_import": car.latest_cycle_import,
        },
    )


@login_required
def car_edit_view(request, pk: int):
    """Edit an owned car's name, usable capacity, and charging limits."""
    car = get_object_or_404(OwnedCar, pk=pk, owner=request.user)
    if request.method == "POST":
        form = OwnedCarForm(request.POST, instance=car, owner=request.user)
        if form.is_valid():
            car = form.save()
            messages.success(request, f"Updated '{car.name}'.")
            return redirect("garage:car_detail", pk=car.pk)
    else:
        form = OwnedCarForm(instance=car, owner=request.user)

    return render(
        request,
        "garage/car_form.html",
        {
            "form": form,
            "car": car,
            "catalogue_car": car.catalogue_car,
            "mode": "edit",
        },
    )


@login_required
def car_delete_view(request, pk: int):
    """Confirm and delete an owned car along with its sessions and cycle imports."""
    car = get_object_or_404(OwnedCar, pk=pk, owner=request.user)
    session_count = ChargingSession.objects.filter(owner=request.user, car=car).count()
    import_count = car.cycle_imports.count()

    if request.method == "POST":
        car_name = car.name
        car.delete()
        messages.success(
            request,
            f"Deleted '{car_name}' and {session_count} associated charging session(s).",
        )
        return redirect("garage:list")

    return render(
        request,
        "garage/car_confirm_delete.html",
        {
            "car": car,
            "session_count": session_count,
            "import_count": import_count,
        },
    )

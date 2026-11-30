from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from registrations.models import Registration

from .forms import EventManagementForm
from .models import Event


def staff_required(view_func):
    """Check staff privileges on the server, never just in the template."""
    return user_passes_test(
        lambda user: user.is_authenticated and user.is_active and user.is_staff,
        login_url="checkin:login",
    )(view_func)


@staff_required
@require_GET
def manage_events(request):
    events = Event.objects.annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(
                registrations__status__in=(
                    Registration.Status.CONFIRMED,
                    Registration.Status.CHECKED_IN,
                )
            ),
        ),
    ).order_by("starts_at")
    return render(request, "events/manage_events.html", {"events": events})


@staff_required
@require_http_methods(["GET", "POST"])
def create_event(request):
    form = EventManagementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Event created successfully.")
        return redirect("events:manage")

    return render(
        request, "events/event_form.html",
        {"form": form, "is_edit": False},
    )


@staff_required
@require_http_methods(["GET", "POST"])
def edit_event(request, pk):
    if request.method == "POST":
        # Registering attendees locks the same Event row on PostgreSQL.
        # This prevents a capacity reduction from racing with registrations.
        with transaction.atomic():
            event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
            form = EventManagementForm(request.POST, instance=event)
            if form.is_valid():
                form.save()
                messages.success(request, "Event updated successfully.")
                return redirect("events:manage")
    else:
        event = get_object_or_404(Event, pk=pk)
        form = EventManagementForm(instance=event)

    return render(
        request, "events/event_form.html",
        {"form": form, "is_edit": True, "event": event},
    )

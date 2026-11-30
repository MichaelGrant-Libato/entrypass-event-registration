"""Attendee- and staff-authorized cancellation endpoints (POST only)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .level2 import CancellationError, cancel_registration
from .models import Registration


@never_cache
@login_required(login_url="accounts:login")
@require_POST
def cancel_my_ticket(request, pk):
    if request.user.is_staff or request.user.is_superuser or not request.user.is_active:
        raise PermissionDenied("Only attendees may cancel their own tickets.")
    registration = get_object_or_404(Registration, pk=pk, owner=request.user)
    try:
        cancel_registration(registration_id=registration.pk)
        messages.success(request, "Registration cancelled. Your seat is now available for the waitlist.")
    except CancellationError as exc:
        messages.error(request, str(exc))
    return redirect("accounts:ticket", pk=registration.pk)


@never_cache
@require_POST
def cancel_guest_ticket(request):
    """Guest possession is established by the existing ticket-code + email lookup session."""
    if request.user.is_authenticated:
        raise PermissionDenied("Use My Tickets for account-owned registrations.")
    registration_id = request.session.get("new_registration_id")
    if registration_id is None:
        raise PermissionDenied("Retrieve your ticket again before cancelling it.")
    registration = get_object_or_404(Registration, pk=registration_id, owner__isnull=True)
    try:
        cancel_registration(registration_id=registration.pk)
        messages.success(request, "Registration cancelled.")
    except CancellationError as exc:
        messages.error(request, str(exc))
    return redirect("registrations:confirmation")


@never_cache
@user_passes_test(lambda u: u.is_authenticated and u.is_active and u.is_staff,
                  login_url="checkin:login")
@require_POST
def cancel_staff_ticket(request, event_id, pk):
    registration = get_object_or_404(Registration, pk=pk, event_id=event_id)
    try:
        cancel_registration(registration_id=registration.pk, expected_event_id=event_id,
                            actor=request.user)
        messages.success(request, f"Cancelled registration for {registration.full_name}.")
    except CancellationError as exc:
        messages.error(request, str(exc))
    return redirect("checkin:event_attendees", event_id=event_id)

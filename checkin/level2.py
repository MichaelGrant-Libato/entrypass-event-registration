"""Undo check-in with a permanent audit record."""
from django.core.exceptions import PermissionDenied
from django.db import transaction
from events.models import Event
from registrations.models import CheckInUndo, Registration


class UndoError(Exception):
    pass


def undo_checkin(*, registration_id, staff_user, expected_event_id=None):
    if not (staff_user.is_authenticated and staff_user.is_active and staff_user.is_staff):
        raise PermissionDenied("Staff authorization required.")
    with transaction.atomic():
        event_id = (Registration.objects.filter(pk=registration_id)
                    .values_list('event_id', flat=True).first())
        if event_id is None:
            raise UndoError("Registration not found.")
        if expected_event_id is not None and event_id != expected_event_id:
            raise UndoError("Registration belongs to another event.")
        Event.objects.select_for_update().get(pk=event_id)
        registration = Registration.objects.select_for_update().get(pk=registration_id)
        if (registration.status != Registration.Status.CHECKED_IN
                or registration.checked_in_at is None):
            raise UndoError("Only a checked-in registration can be undone.")
        CheckInUndo.objects.create(
            registration=registration,
            undone_by=staff_user,
            previous_checked_in_at=registration.checked_in_at,
            previous_checked_in_by=registration.checked_in_by,
        )
        registration.status = Registration.Status.CONFIRMED
        registration.checked_in_at = None
        registration.checked_in_by = None
        registration.save(update_fields=["status", "checked_in_at", "checked_in_by"])
        return registration

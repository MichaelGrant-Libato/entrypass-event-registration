"""Level 2 cancellation. Serialize with registration and FIFO promotion using Event row locks."""
from django.db import transaction

from events.models import Event
from .models import Registration


class CancellationError(Exception):
    pass


def cancel_registration(*, registration_id, actor=None, expected_event_id=None):
    """Cancel confirmed or waitlisted bookings; never cancel checked-in bookings.

    Authorization happens in the caller; row-level business rules are enforced here.
    Event lock matches register_attendee/join_waitlist/promote_next lock ordering.
    """
    with transaction.atomic():
        event_id = (Registration.objects.filter(pk=registration_id)
                    .values_list("event_id", flat=True).first())
        if event_id is None:
            raise CancellationError("Registration not found.")
        if expected_event_id is not None and event_id != expected_event_id:
            raise CancellationError("Registration does not belong to this event.")

        Event.objects.select_for_update().get(pk=event_id)
        registration = Registration.objects.select_for_update().get(pk=registration_id)
        if registration.status == Registration.Status.CHECKED_IN:
            raise CancellationError("Checked-in registrations cannot be cancelled.")
        if registration.status == Registration.Status.CANCELLED:
            raise CancellationError("This registration has already been cancelled.")
        if registration.status not in (Registration.Status.CONFIRMED,
                                       Registration.Status.WAITLISTED):
            raise CancellationError("This registration cannot be cancelled.")
        registration.status = Registration.Status.CANCELLED
        registration.save(update_fields=["status"])
        return registration

"""Transactional, FIFO waitlist rules. No schema change needed."""
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from events.models import Event
from .models import Registration
from .services import RegistrationError, ACTIVE_STATUSES, CAPACITY_STATUSES


def queue_position(registration):
    if registration.status != Registration.Status.WAITLISTED:
        return None
    return Registration.objects.filter(
        event_id=registration.event_id,
        status=Registration.Status.WAITLISTED,
    ).filter(
        Q(registered_at__lt=registration.registered_at)
        | Q(registered_at=registration.registered_at, pk__lte=registration.pk)
    ).count()


def join_waitlist(*, event_id, full_name, email, mobile, owner=None):
    """Join only when all confirmed seats are taken or a FIFO queue exists."""
    normalized_email = email.strip().lower()
    try:
        with transaction.atomic():
            try:
                event = Event.objects.select_for_update().get(pk=event_id)
            except Event.DoesNotExist:
                raise RegistrationError('not_found', 'Event not found.')

            if event.status != Event.Status.PUBLISHED or event.starts_at <= timezone.now():
                raise RegistrationError('unavailable', 'The waitlist is not open for this event.')

            if Registration.objects.filter(
                event=event, email__iexact=normalized_email,
                status__in=ACTIVE_STATUSES,
            ).exists():
                raise RegistrationError('duplicate', 'This email already has an active registration or waitlist entry.')

            confirmed = Registration.objects.filter(
                event=event, status__in=CAPACITY_STATUSES,
            ).count()
            queued = Registration.objects.filter(
                event=event, status=Registration.Status.WAITLISTED,
            ).exists()
            if confirmed < event.capacity and not queued:
                raise RegistrationError('available', 'Seats are available. Please register instead.')

            registration = Registration(
                event=event, full_name=full_name.strip(),
                email=normalized_email, mobile=mobile.strip(),
                status=Registration.Status.WAITLISTED, owner=owner,
            )
            registration.full_clean()
            registration.save()
            return registration
    except IntegrityError:
        if Registration.objects.filter(
            event_id=event_id, email__iexact=normalized_email,
            status__in=ACTIVE_STATUSES,
        ).exists():
            raise RegistrationError('duplicate', 'This email already has an active registration or waitlist entry.') from None
        raise


def promote_next(*, event_id, staff_user):
    """Only the oldest waiting attendee can be promoted, while a seat is free."""
    if not (staff_user.is_authenticated and staff_user.is_active and staff_user.is_staff):
        raise PermissionDenied('Staff authorization is required.')

    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event_id)
        if event.status != Event.Status.PUBLISHED or event.starts_at <= timezone.now():
            raise RegistrationError('unavailable', 'Promotion is closed for this event.')

        taken = Registration.objects.filter(
            event=event, status__in=CAPACITY_STATUSES,
        ).count()
        if taken >= event.capacity:
            raise RegistrationError('full', 'No seats are available. Release a seat before promoting.')

        first = Registration.objects.filter(
            event=event, status=Registration.Status.WAITLISTED,
        ).order_by('registered_at', 'pk').first()
        if first is None:
            raise RegistrationError('empty', 'The waitlist is empty.')

        first.status = Registration.Status.CONFIRMED
        first.save(update_fields=['status'])
        return first

"""Superuser-only EntryPass operating overview.

The /admin/ route is wrapped by admin.site.admin_view in config.urls.
That wrapper uses the project's superuser-only admin.site.has_permission.
"""
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.template.response import TemplateResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from events.models import Event
from registrations.models import Registration


@require_GET
def admin_dashboard(request):
    now = timezone.now()
    active_statuses = (
        Registration.Status.CONFIRMED,
        Registration.Status.CHECKED_IN,
    )
    registration_counts = Registration.objects.aggregate(
        active=Count('pk', filter=Q(status__in=active_statuses)),
        waiting=Count('pk', filter=Q(status=Registration.Status.WAITLISTED)),
        checked_in=Count('pk', filter=Q(status=Registration.Status.CHECKED_IN)),
        cancelled=Count('pk', filter=Q(status=Registration.Status.CANCELLED)),
    )
    accounts = get_user_model().objects
    upcoming_events = list(
        Event.objects.filter(
            starts_at__gt=now,
            status=Event.Status.PUBLISHED,
        ).annotate(
            confirmed_count=Count(
                'registrations',
                filter=Q(registrations__status__in=active_statuses),
            ),
            waiting_count=Count(
                'registrations',
                filter=Q(registrations__status=Registration.Status.WAITLISTED),
            ),
        ).order_by('starts_at', 'pk')[:6]
    )
    for event in upcoming_events:
        event.remaining = max(event.capacity - event.confirmed_count, 0)
        event.occupancy_percent = min(
            100, (event.confirmed_count * 100) // max(1, event.capacity)
        )

    context = {
        **admin.site.each_context(request),
        'title': 'Overview',
        'app_list': admin.site.get_app_list(request),
        'event_count': Event.objects.count(),
        'upcoming_count': Event.objects.filter(
            status=Event.Status.PUBLISHED, starts_at__gt=now,
        ).count(),
        'active_registrations': registration_counts['active'],
        'waiting_count': registration_counts['waiting'],
        'checked_in_count': registration_counts['checked_in'],
        'cancelled_count': registration_counts['cancelled'],
        'staff_count': accounts.filter(
            is_active=True, is_staff=True, is_superuser=False,
        ).count(),
        'attendee_count': accounts.filter(
            is_active=True, is_staff=False, is_superuser=False,
        ).count(),
        'upcoming_events': upcoming_events,
        'recent_registrations': (
            Registration.objects.select_related('event')
            .order_by('-registered_at', '-pk')[:8]
        ),
    }
    return TemplateResponse(request, 'admin/entrypass_dashboard.html', context)

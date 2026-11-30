"""Task-first operations workspace for active superusers.

Django Admin at /admin/ remains the low-level maintenance interface. This
workspace links to existing, server-authorized event/check-in/waitlist actions
rather than recreating or bypassing their business rules.
"""
import csv
from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.core.paginator import Paginator

from events.models import Event
from registrations.models import Registration
from registrations.waitlist import queue_position
from .forms import StaffCreationForm

SEAT_STATUSES = (Registration.Status.CONFIRMED, Registration.Status.CHECKED_IN)


def _superuser_only(view):
    @wraps(view)
    def protected(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse('admin:login'))
        if not user.is_active or not user.is_superuser:
            raise PermissionDenied('EntryPass administrator access required.')
        return view(request, *args, **kwargs)
    return protected


def _page(request, template, context=None, *, section='overview'):
    data = dict(context or {})
    data['active_section'] = section
    return render(request, template, data)


def _event_queryset():
    return Event.objects.annotate(
        reserved_count=Count('registrations', filter=Q(registrations__status__in=SEAT_STATUSES), distinct=True),
        waiting_count=Count('registrations', filter=Q(registrations__status=Registration.Status.WAITLISTED), distinct=True),
        checked_count=Count('registrations', filter=Q(registrations__status=Registration.Status.CHECKED_IN), distinct=True),
    )


def _prepare_events(events):
    results = list(events)
    for event in results:
        event.seats_left = max(event.capacity - event.reserved_count, 0)
        event.fill_percent = min(100, round(100 * event.reserved_count / max(event.capacity, 1)))
    return results


@never_cache
@_superuser_only
@require_GET
def overview(request):
    now = timezone.now()
    upcoming = _prepare_events(_event_queryset().filter(
        status=Event.Status.PUBLISHED, starts_at__gt=now
    ).order_by('starts_at')[:6])
    stats = Registration.objects.aggregate(
        active=Count('pk', filter=Q(status__in=SEAT_STATUSES)),
        waiting=Count('pk', filter=Q(status=Registration.Status.WAITLISTED)),
        checked=Count('pk', filter=Q(status=Registration.Status.CHECKED_IN)),
    )
    recent = Registration.objects.select_related('event').order_by('-registered_at', '-pk')[:8]
    today = _prepare_events(_event_queryset().filter(
        starts_at__date=timezone.localdate(), status=Event.Status.PUBLISHED,
    ).order_by('starts_at')[:5])
    recent_checkins = Registration.objects.filter(
        status=Registration.Status.CHECKED_IN, checked_in_at__isnull=False,
    ).select_related('event', 'checked_in_by').order_by('-checked_in_at')[:5]
    return _page(request, 'operations/overview.html', {
        'upcoming': upcoming,
        'upcoming_count': Event.objects.filter(status=Event.Status.PUBLISHED, starts_at__gt=now).count(),
        'total_events': Event.objects.count(),
        'active_count': stats['active'],
        'waiting_count': stats['waiting'],
        'checked_count': stats['checked'],
        'staff_count': get_user_model().objects.filter(is_staff=True, is_superuser=False, is_active=True).count(),
        'recent': recent,
        'today': today,
        'recent_checkins': recent_checkins,
    })


@never_cache
@_superuser_only
@require_GET
def events_list(request):
    search = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', '')
    timing = request.GET.get('when', 'upcoming')
    qs = _event_queryset()
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(venue__icontains=search))
    if status in {value for value, _ in Event.Status.choices}:
        qs = qs.filter(status=status)
    if timing == 'upcoming':
        qs = qs.filter(starts_at__gte=timezone.now())
    elif timing == 'past':
        qs = qs.filter(starts_at__lt=timezone.now())
    elif timing != 'all':
        timing = 'upcoming'
        qs = qs.filter(starts_at__gte=timezone.now())
    page = Paginator(qs.order_by('starts_at', 'pk'), 12).get_page(request.GET.get('page'))
    page.object_list = _prepare_events(page.object_list)
    return _page(request, 'operations/events.html', {
        'page_obj': page, 'search': search, 'status': status, 'when': timing,
        'statuses': Event.Status.choices,
    }, section='events')


def _registration_filters(request):
    qs = Registration.objects.select_related('event', 'owner')
    q = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', '')
    event_id = request.GET.get('event', '')
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(email__icontains=q) | Q(ticket_code__icontains=q))
    if status in {value for value, _ in Registration.Status.choices}:
        qs = qs.filter(status=status)
    if event_id.isdecimal():
        qs = qs.filter(event_id=int(event_id))
    else:
        event_id = ''
    return qs, {'q': q, 'status': status, 'event_id': event_id}


@never_cache
@_superuser_only
@require_GET
def registrations_list(request):
    qs, params = _registration_filters(request)
    qs = qs.order_by('-registered_at', '-pk')
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    for record in page.object_list:
        if record.status == Registration.Status.WAITLISTED:
            record.queue_position = queue_position(record)
    query = urlencode({k: v for k, v in {'q': params['q'], 'status': params['status'], 'event': params['event_id']}.items() if v})
    return _page(request, 'operations/registrations.html', {
        'page_obj': page,
        'total_filtered': qs.count(),
        'events': Event.objects.only('pk', 'title').order_by('title'),
        'statuses': Registration.Status.choices,
        'search': params['q'], 'status': params['status'], 'event_id': params['event_id'],
        'filters_query': query,
    }, section='registrations')


def _safe_csv(value):
    cell = str(value if value is not None else '')
    # Spreadsheet-formula injection protection for user-entered fields.
    return "'" + cell if cell.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else cell


@never_cache
@_superuser_only
@require_GET
def export_registrations(request):
    qs, _ = _registration_filters(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="entrypass-registrations.csv"'
    writer = csv.writer(response)
    writer.writerow(['Attendee', 'Email', 'Mobile', 'Event', 'Status', 'Ticket reference', 'Registered (UTC)', 'Checked in (UTC)'])
    for r in qs.order_by('-registered_at', '-pk').iterator(chunk_size=500):
        writer.writerow([_safe_csv(x) for x in (
            r.full_name, r.email, r.mobile, r.event.title, r.get_status_display(),
            r.ticket_code, r.registered_at.isoformat(), r.checked_in_at.isoformat() if r.checked_in_at else '',
        )])
    return response


@never_cache
@_superuser_only
@require_GET
def registration_detail(request, pk):
    record = get_object_or_404(Registration.objects.select_related('event', 'owner', 'checked_in_by'), pk=pk)
    position = queue_position(record) if record.status == Registration.Status.WAITLISTED else None
    return _page(request, 'operations/registration_detail.html', {'record': record, 'queue_position': position}, section='registrations')


@never_cache
@_superuser_only
@require_GET
def staff_list(request):
    q = request.GET.get('q', '').strip()[:100]
    state = request.GET.get('state', 'all')
    qs = get_user_model().objects.filter(is_staff=True, is_superuser=False)
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q))
    if state == 'active':
        qs = qs.filter(is_active=True)
    elif state == 'inactive':
        qs = qs.filter(is_active=False)
    elif state != 'all':
        state = 'all'
    qs = qs.annotate(checkins=Count('processed_checkins', distinct=True)).order_by('username', 'pk')
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return _page(request, 'operations/staff.html', {
        'page_obj': page, 'search': q, 'state': state,
    }, section='staff')


@never_cache
@_superuser_only
@require_http_methods(['GET', 'POST'])
def staff_create(request):
    form = StaffCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        staff = form.save()
        messages.success(request, f'Staff account {staff.username} created. Share the initial password privately.')
        return redirect('operations:staff')
    return _page(request, 'operations/staff_form.html', {'form': form}, section='staff')


@never_cache
@_superuser_only
@require_POST
def staff_toggle(request, pk):
    staff = get_object_or_404(get_user_model(), pk=pk, is_staff=True, is_superuser=False)
    staff.is_active = not staff.is_active
    staff.save(update_fields=['is_active'])
    messages.success(request, f'{staff.username} {"enabled" if staff.is_active else "disabled"}.')
    return redirect('operations:staff')


@never_cache
@_superuser_only
@require_GET
def attendees_list(request):
    q = request.GET.get('q', '').strip()[:100]
    qs = get_user_model().objects.filter(is_staff=False, is_superuser=False)
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q))
    qs = qs.annotate(
        tickets_count=Count('owned_event_tickets', distinct=True),
        waiting_count=Count('owned_event_tickets', filter=Q(owned_event_tickets__status=Registration.Status.WAITLISTED), distinct=True),
    ).order_by('username', 'pk')
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return _page(request, 'operations/attendees.html', {'page_obj': page, 'search': q}, section='attendees')


@never_cache
@_superuser_only
@require_GET
def attendee_detail(request, pk):
    attendee = get_object_or_404(get_user_model(), pk=pk, is_staff=False, is_superuser=False)
    bookings = Registration.objects.filter(owner=attendee).select_related('event').order_by('-registered_at', '-pk')[:30]
    return _page(request, 'operations/attendee_detail.html', {'attendee': attendee, 'bookings': bookings}, section='attendees')


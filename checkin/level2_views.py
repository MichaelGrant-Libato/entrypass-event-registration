"""Staff-only Level 2 operations: undo, event CSV, live counters."""
import csv

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from events.models import Event
from registrations.models import Registration
from .level2 import UndoError, undo_checkin


def _staff(u):
    return u.is_authenticated and u.is_active and u.is_staff


def _excel_safe(value):
    text = str(value or '')
    # Protect against CSV formula injection and Excel's formula parsing.
    if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
        return "'" + text
    return text


@never_cache
@user_passes_test(_staff, login_url="checkin:login")
@require_POST
def undo_ticket(request, event_id, pk):
    get_object_or_404(Registration, pk=pk, event_id=event_id)
    try:
        registration = undo_checkin(registration_id=pk, staff_user=request.user,
                                    expected_event_id=event_id)
        messages.success(request, f"Undid check-in for {registration.full_name}.")
    except UndoError as exc:
        messages.error(request, str(exc))
    return redirect("checkin:event_attendees", event_id=event_id)


@never_cache
@user_passes_test(_staff, login_url="checkin:login")
@require_GET
def export_attendees(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response['Content-Disposition'] = f'attachment; filename="entrypass-event-{event.pk}-attendees.csv"'
    response.write('\ufeff')  # UTF-8 BOM for Excel
    writer = csv.writer(response)
    writer.writerow(['Event', 'Full name', 'Email', 'Mobile', 'Ticket code',
                     'Status', 'Registered at (PHT)', 'Checked in at (PHT)',
                     'Checked in by'])
    rows = Registration.objects.filter(event=event).select_related('checked_in_by').order_by('registered_at', 'pk')
    for r in rows.iterator():
        writer.writerow([_excel_safe(event.title), _excel_safe(r.full_name),
                         _excel_safe(r.email), _excel_safe(r.mobile),
                         _excel_safe(r.ticket_code), r.get_status_display(),
                         timezone.localtime(r.registered_at).strftime('%Y-%m-%d %I:%M %p'),
                         timezone.localtime(r.checked_in_at).strftime('%Y-%m-%d %I:%M %p')
                         if r.checked_in_at else '',
                         _excel_safe(r.checked_in_by.get_username()) if r.checked_in_by else ''])
    return response


@never_cache
@user_passes_test(_staff, login_url="checkin:login")
@require_GET
def event_counter(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    stats = Registration.objects.filter(event=event).aggregate(
        registered=Count('pk', filter=Q(status__in=('confirmed','checked_in'))),
        checked_in=Count('pk', filter=Q(status='checked_in')),
    )
    return JsonResponse(stats)

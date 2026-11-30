"""Level 2 staff dashboard, undo, CSV, live count and cancelled scan tests."""
import csv
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.models import Registration, CheckInUndo
from registrations.level2 import cancel_registration
from checkin.level2 import UndoError, undo_checkin
from checkin.services import check_in_ticket


class CheckInLevel2Tests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.staff=U.objects.create_user(username='staff-new',password='LongTestPassword22!',is_staff=True)
        self.attendee=U.objects.create_user(username='attendee-new',password='LongTestPassword22!')
        start=timezone.localtime(timezone.now()).replace(hour=0, minute=0, second=0, microsecond=0)
        self.event=Event.objects.create(title='Staff ops event',description='Test',venue='Cebu City',
            starts_at=start,ends_at=start+timedelta(hours=3),capacity=4,status=Event.Status.PUBLISHED)
        self.ticket=Registration.objects.create(event=self.event,full_name='Test Person',
            email='person@example.com',mobile='09171234567')

    def test_undo_resets_status_and_preserves_audit(self):
        self.ticket.status=Registration.Status.CHECKED_IN
        self.ticket.checked_in_at=timezone.now()
        self.ticket.checked_in_by=self.staff
        self.ticket.save()
        original=self.ticket.checked_in_at
        undo_checkin(registration_id=self.ticket.pk,staff_user=self.staff)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CONFIRMED)
        self.assertIsNone(self.ticket.checked_in_at)
        self.assertIsNone(self.ticket.checked_in_by)
        audit=CheckInUndo.objects.get(registration=self.ticket)
        self.assertEqual(audit.undone_by,self.staff)
        self.assertEqual(audit.previous_checked_in_at,original)
        self.assertEqual(audit.previous_checked_in_by,self.staff)
        self.assertIsNotNone(audit.undone_at)

    def test_undo_cannot_be_repeated(self):
        with self.assertRaises(UndoError):
            undo_checkin(registration_id=self.ticket.pk,staff_user=self.staff)
        self.assertEqual(CheckInUndo.objects.count(),0)

    def test_attendee_cannot_undo(self):
        self.client.force_login(self.attendee)
        response=self.client.post(reverse('checkin:undo_ticket',args=[self.event.pk,self.ticket.pk]))
        self.assertEqual(response.status_code,302)
        self.assertEqual(CheckInUndo.objects.count(),0)

    def test_wrong_event_cannot_undo(self):
        other=Event.objects.create(title='Different',description='Test',venue='Cebu',
            starts_at=timezone.now()+timedelta(days=2),ends_at=timezone.now()+timedelta(days=2,hours=2),
            capacity=2,status=Event.Status.PUBLISHED)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(reverse('checkin:undo_ticket',args=[other.pk,self.ticket.pk])).status_code,404)

    def test_can_check_in_again_after_undo(self):
        self.ticket.status=Registration.Status.CHECKED_IN
        self.ticket.checked_in_at=timezone.now()
        self.ticket.checked_in_by=self.staff
        self.ticket.save()
        undo_checkin(registration_id=self.ticket.pk,staff_user=self.staff)
        result=check_in_ticket(event=self.event,ticket_code=self.ticket.ticket_code,staff_user=self.staff)
        self.assertEqual(result.status,'checked_in')
        self.assertEqual(CheckInUndo.objects.filter(registration=self.ticket).count(),1)

    def test_cancelled_scan_reports_cancelled_not_invalid(self):
        cancel_registration(registration_id=self.ticket.pk)
        result=check_in_ticket(event=self.event,ticket_code=self.ticket.ticket_code,staff_user=self.staff)
        self.assertEqual(result.status,'cancelled')
        self.assertEqual(result.registration.pk,self.ticket.pk)

    def test_dashboard_counts_by_status(self):
        self.ticket.status=Registration.Status.CHECKED_IN;self.ticket.checked_in_at=timezone.now();self.ticket.save()
        Registration.objects.create(event=self.event,full_name='Wait',email='wait@example.com',mobile='09171234567',status=Registration.Status.WAITLISTED)
        Registration.objects.create(event=self.event,full_name='Cancel',email='cancel@example.com',mobile='09171234567',status=Registration.Status.CANCELLED)
        self.client.force_login(self.staff)
        response=self.client.get(reverse('checkin:dashboard'))
        self.assertEqual(response.status_code,200)
        events=list(response.context['events'])
        current=next(x for x in events if x.pk==self.event.pk)
        self.assertEqual(current.registered_count,1)
        self.assertEqual(current.checked_in_count,1)
        self.assertEqual(current.waitlist_count,1)
        self.assertEqual(current.cancelled_count,1)
        self.assertEqual(current.no_show_count,0)

    def test_no_shows_only_shown_after_event_starts(self):
        self.client.force_login(self.staff)
        response=self.client.get(reverse('checkin:dashboard'))
        e=next(x for x in response.context['events'] if x.pk==self.event.pk)
        self.assertEqual(e.no_show_count,1)
        self.event.starts_at=timezone.now()+timedelta(days=1)
        self.event.ends_at=self.event.starts_at+timedelta(hours=2)
        self.event.save(update_fields=['starts_at','ends_at'])
        response=self.client.get(reverse('checkin:dashboard'))
        e=next(x for x in response.context['events'] if x.pk==self.event.pk)
        self.assertIsNone(e.no_show_count)

    def test_event_counter_reports_current_values(self):
        self.client.force_login(self.staff)
        u=reverse('checkin:event_counter',args=[self.event.pk])
        self.assertEqual(self.client.get(u).json(),{'registered':1,'checked_in':0})
        self.ticket.status=Registration.Status.CHECKED_IN;self.ticket.checked_in_at=timezone.now();self.ticket.save()
        self.assertEqual(self.client.get(u).json(),{'registered':1,'checked_in':1})

    def test_counter_is_staff_only(self):
        u=reverse('checkin:event_counter',args=[self.event.pk])
        self.client.force_login(self.attendee)
        self.assertEqual(self.client.get(u).status_code,302)

    def test_staff_attendees_page_includes_actions_and_csv(self):
        self.client.force_login(self.staff)
        response=self.client.get(reverse('checkin:event_attendees',args=[self.event.pk]))
        self.assertContains(response,'Download CSV')
        self.assertContains(response,'Cancel')

    def test_csv_export_contains_correct_columns_and_one_event_only(self):
        self.client.force_login(self.staff)
        response=self.client.get(reverse('checkin:export_attendees',args=[self.event.pk]))
        self.assertEqual(response.status_code,200)
        self.assertIn('text/csv',response['Content-Type'])
        decoded=response.content.decode('utf-8-sig')
        rows=list(csv.reader(io.StringIO(decoded)))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][1],'Test Person')
        self.assertIn('Registered at (PHT)',rows[0])

    def test_csv_injection_is_escaped(self):
        self.ticket.full_name='=SUM(1,1)';self.ticket.save(update_fields=['full_name'])
        self.client.force_login(self.staff)
        r=self.client.get(reverse('checkin:export_attendees',args=[self.event.pk]))
        rows=list(csv.reader(io.StringIO(r.content.decode('utf-8-sig'))))
        self.assertTrue(rows[1][1].startswith("'="))

    def test_csv_not_public(self):
        self.client.force_login(self.attendee)
        response=self.client.get(reverse('checkin:export_attendees',args=[self.event.pk]))
        self.assertEqual(response.status_code,302)

    def test_undo_endpoint_get_disallowed(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('checkin:undo_ticket',args=[self.event.pk,self.ticket.pk])).status_code,405)

"""Level 2 cancellation, authorization, capacity and status acceptance checks."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.level2 import CancellationError, cancel_registration
from registrations.models import Registration
from registrations.waitlist import promote_next


class CancellationTests(TestCase):
    def setUp(self):
        start = timezone.now() + timedelta(days=4)
        self.event = Event.objects.create(title='Cancellation test', description='Test event',
            venue='Cebu City', starts_at=start, ends_at=start+timedelta(hours=2),
            capacity=1, status=Event.Status.PUBLISHED)
        U=get_user_model()
        self.owner=U.objects.create_user(username='owner@example.com', email='owner@example.com',password='LongTestPassword22!')
        self.other=U.objects.create_user(username='other@example.com', email='other@example.com',password='LongTestPassword22!')
        self.staff=U.objects.create_user(username='staff-l2',password='LongTestPassword22!',is_staff=True)
        self.ticket=Registration.objects.create(event=self.event, owner=self.owner, full_name='Owner',
            email=self.owner.email,mobile='09171234567')

    def _booking(self,status,email='waiting@example.com'):
        return Registration.objects.create(event=self.event, full_name='Waiting',
            email=email,mobile='09171234567',status=status)

    def test_attendee_can_cancel_owned_confirmed_ticket(self):
        self.client.force_login(self.owner)
        response=self.client.post(reverse('registrations:cancel_mine',args=[self.ticket.pk]))
        self.assertEqual(response.status_code,302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CANCELLED)

    def test_confirmed_cancellation_frees_one_seat(self):
        from registrations.services import register_attendee
        with self.assertRaises(Exception):
            register_attendee(event_id=self.event.pk,full_name='Someone',email='next@example.com',mobile='09171234567')
        cancel_registration(registration_id=self.ticket.pk)
        new=register_attendee(event_id=self.event.pk,full_name='Someone',email='next@example.com',mobile='09171234567')
        self.assertEqual(new.status,Registration.Status.CONFIRMED)

    def test_other_attendee_cannot_cancel_ticket_by_changing_url(self):
        self.client.force_login(self.other)
        response=self.client.post(reverse('registrations:cancel_mine',args=[self.ticket.pk]))
        self.assertEqual(response.status_code,404)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CONFIRMED)

    def test_anonymous_cannot_cancel_an_accounts_ticket(self):
        response=self.client.post(reverse('registrations:cancel_mine',args=[self.ticket.pk]))
        self.assertEqual(response.status_code,302)

    def test_get_never_cancels_ticket(self):
        self.client.force_login(self.owner)
        response=self.client.get(reverse('registrations:cancel_mine',args=[self.ticket.pk]))
        self.assertEqual(response.status_code,405)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CONFIRMED)

    def test_staff_can_cancel_other_confirmed_ticket(self):
        self.client.force_login(self.staff)
        response=self.client.post(reverse('registrations:cancel_staff',args=[self.event.pk,self.ticket.pk]))
        self.assertEqual(response.status_code,302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CANCELLED)

    def test_staff_cannot_cancel_registration_from_another_event(self):
        next_event=Event.objects.create(title='Other', description='test',venue='Cebu',
            starts_at=timezone.now()+timedelta(days=5), ends_at=timezone.now()+timedelta(days=5,hours=2),
            capacity=1,status=Event.Status.PUBLISHED)
        self.client.force_login(self.staff)
        response=self.client.post(reverse('registrations:cancel_staff',args=[next_event.pk,self.ticket.pk]))
        self.assertEqual(response.status_code,404)

    def test_nonstaff_cannot_use_staff_cancellation(self):
        self.client.force_login(self.owner)
        response=self.client.post(reverse('registrations:cancel_staff',args=[self.event.pk,self.ticket.pk]))
        self.assertEqual(response.status_code,302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CONFIRMED)

    def test_checked_in_ticket_cannot_be_cancelled(self):
        self.ticket.status=Registration.Status.CHECKED_IN
        self.ticket.checked_in_at=timezone.now()
        self.ticket.save(update_fields=['status','checked_in_at'])
        with self.assertRaisesMessage(CancellationError,'Checked-in'):
            cancel_registration(registration_id=self.ticket.pk)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CHECKED_IN)

    def test_cancellation_cannot_be_repeated(self):
        cancel_registration(registration_id=self.ticket.pk)
        with self.assertRaisesMessage(CancellationError,'already been cancelled'):
            cancel_registration(registration_id=self.ticket.pk)

    def test_waitlisted_ticket_can_be_cancelled(self):
        w=self._booking(Registration.Status.WAITLISTED)
        cancel_registration(registration_id=w.pk)
        w.refresh_from_db()
        self.assertEqual(w.status,Registration.Status.CANCELLED)

    def test_after_cancellation_fifo_promotion_takes_freed_seat(self):
        first=self._booking(Registration.Status.WAITLISTED)
        second=self._booking(Registration.Status.WAITLISTED,'waiting2@example.com')
        cancel_registration(registration_id=self.ticket.pk)
        promoted=promote_next(event_id=self.event.pk,staff_user=self.staff)
        self.assertEqual(promoted.pk,first.pk)
        second.refresh_from_db()
        self.assertEqual(second.status,Registration.Status.WAITLISTED)
        self.assertEqual(Registration.objects.filter(event=self.event,status=Registration.Status.CONFIRMED).count(),1)

    def test_guest_cancel_via_verified_ticket_lookup_session(self):
        guest=self._booking(Registration.Status.WAITLISTED)
        response=self.client.post(reverse('registrations:lookup'),
            {'ticket_code':guest.ticket_code,'email':guest.email})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.session['new_registration_id'],guest.pk)
        response=self.client.post(reverse('registrations:cancel_guest'))
        self.assertEqual(response.status_code,302)
        guest.refresh_from_db()
        self.assertEqual(guest.status,Registration.Status.CANCELLED)

    def test_guest_without_lookup_cannot_cancel(self):
        self.assertEqual(self.client.post(reverse('registrations:cancel_guest')).status_code,403)

    def test_guest_session_does_not_cancel_owned_ticket(self):
        session=self.client.session;session['new_registration_id']=self.ticket.pk;session.save()
        self.assertEqual(self.client.post(reverse('registrations:cancel_guest')).status_code,404)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Registration.Status.CONFIRMED)

    def test_cancelled_ticket_shows_cancelled_in_lookup_status(self):
        cancel_registration(registration_id=self.ticket.pk)
        self.client.force_login(self.owner)
        response=self.client.get(reverse('accounts:ticket',args=[self.ticket.pk]))
        self.assertContains(response,'cancelled',status_code=200)
        self.assertNotContains(response,'<img src="data:image/png',html=False)

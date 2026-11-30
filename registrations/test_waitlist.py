"""Waitlist behavior across attendee, staff, and ticket flows."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from .models import Registration
from .services import RegistrationError, register_attendee
from .waitlist import join_waitlist, promote_next, queue_position


class WaitlistTests(TestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title='Full test event', description='A test', venue='Cebu',
            starts_at=timezone.now() + timedelta(days=5),
            ends_at=timezone.now() + timedelta(days=5, hours=2),
            capacity=1, status=Event.Status.PUBLISHED,
        )
        self.existing = self._registration('confirmed@example.com', 'Confirmed Guest')
        User = get_user_model()
        self.staff = User.objects.create_user(
            username='queue_staff', password='LongTestPassword123!', is_staff=True,
        )
        self.visitor = User.objects.create_user(
            username='queue_visitor', email='guest1@example.com', password='LongTestPassword123!',
        )

    def _registration(self, email, name, status=Registration.Status.CONFIRMED):
        return Registration.objects.create(
            event=self.event, full_name=name, email=email,
            mobile='09171234567', status=status,
        )

    def _join(self, email='waiting@example.com', name='Waiting Guest'):
        return join_waitlist(
            event_id=self.event.pk, email=email,
            full_name=name, mobile='09171234567',
        )

    def _free_seat(self):
        self.existing.status = Registration.Status.CANCELLED
        self.existing.save(update_fields=['status'])

    def test_join_full_event_and_queue_position(self):
        first = self._join()
        second = self._join('second@example.com', 'Second Guest')
        self.assertEqual(first.status, Registration.Status.WAITLISTED)
        self.assertEqual(queue_position(first), 1)
        self.assertEqual(queue_position(second), 2)

    def test_waitlist_does_not_consume_capacity(self):
        self._join()
        taken = Registration.objects.filter(event=self.event, status__in=['confirmed', 'checked_in']).count()
        self.assertEqual(taken, 1)

    def test_duplicate_email_cannot_join_twice(self):
        self._join()
        with self.assertRaises(RegistrationError):
            self._join()

    def test_existing_confirmed_email_cannot_join(self):
        with self.assertRaises(RegistrationError):
            self._join('confirmed@example.com')

    def test_cannot_join_when_seat_available_and_queue_empty(self):
        self._free_seat()
        with self.assertRaises(RegistrationError):
            self._join()

    def test_existing_queue_prevents_bypassing_with_direct_registration(self):
        self._join()
        self._free_seat()
        with self.assertRaises(RegistrationError):
            register_attendee(event_id=self.event.pk, full_name='New Person', email='new@example.com', mobile='09171234567')

    def test_waitlisted_ticket_shows_position_but_no_qr(self):
        registration = self._join()
        session = self.client.session
        session['new_registration_id'] = registration.pk
        session.save()
        response = self.client.get(reverse('registrations:confirmation'))
        self.assertContains(response, 'Waitlist position')
        self.assertContains(response, '1')
        self.assertNotContains(response, 'Entry QR code')
        self.assertNotContains(response, 'data:image/png;base64')

    def test_attendee_can_join_via_form(self):
        self.client.force_login(self.visitor)
        response = self.client.post(reverse('registrations:waitlist', args=[self.event.pk]), {
            'full_name':'Guest One', 'email':'guest1@example.com', 'mobile':'09171234567',
        })
        self.assertRedirects(response, reverse('registrations:confirmation'))
        self.assertTrue(Registration.objects.filter(event=self.event, email='guest1@example.com', status='waitlisted').exists())

    def test_attendee_form_rejects_invalid_mobile(self):
        self.client.force_login(self.visitor)
        response = self.client.post(reverse('registrations:waitlist', args=[self.event.pk]), {
            'full_name':'Guest One', 'email':'guest1@example.com', 'mobile':'0917123456',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '11-digit')

    def test_unavailable_event_rejects_waitlist(self):
        self.event.status = Event.Status.CLOSED
        self.event.save(update_fields=['status'])
        with self.assertRaises(RegistrationError):
            self._join()

    def test_staff_page_restricted(self):
        url = reverse('events:manage_waitlist', args=[self.event.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.visitor)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

    def test_no_promotion_without_seat(self):
        self._join()
        with self.assertRaises(RegistrationError):
            promote_next(event_id=self.event.pk, staff_user=self.staff)

    def test_fifo_promotion_and_qr_on_lookup(self):
        first = self._join()
        second = self._join('second@example.com', 'Second Guest')
        self._free_seat()
        promoted = promote_next(event_id=self.event.pk, staff_user=self.staff)
        self.assertEqual(promoted.pk, first.pk)
        first.refresh_from_db()
        self.assertEqual(first.status, Registration.Status.CONFIRMED)
        self.assertEqual(queue_position(second), 1)
        self.assertEqual(queue_position(first), None)
        session = self.client.session
        session['new_registration_id'] = first.pk
        session.save()
        response = self.client.get(reverse('registrations:confirmation'))
        self.assertContains(response, 'Entry QR code')
        self.assertContains(response, 'data:image/png;base64')

    def test_staff_can_promote_through_form(self):
        first = self._join()
        self._free_seat()
        self.client.force_login(self.staff)
        response = self.client.post(reverse('events:manage_waitlist', args=[self.event.pk]))
        self.assertRedirects(response, reverse('events:manage_waitlist', args=[self.event.pk]))
        first.refresh_from_db()
        self.assertEqual(first.status, Registration.Status.CONFIRMED)

    def test_closed_event_cannot_promote(self):
        self._join()
        self._free_seat()
        self.event.status = Event.Status.CLOSED
        self.event.save(update_fields=['status'])
        with self.assertRaises(RegistrationError):
            promote_next(event_id=self.event.pk, staff_user=self.staff)

    def test_nonstaff_cannot_promote(self):
        self._join()
        self._free_seat()
        with self.assertRaises(PermissionDenied):
            promote_next(event_id=self.event.pk, staff_user=self.visitor)

    def test_event_detail_displays_waitlist_action_when_full(self):
        response = self.client.get(reverse('events:detail', args=[self.event.pk]))
        self.assertContains(response, reverse('registrations:waitlist', args=[self.event.pk]))

    def test_waitlisted_scan_has_specific_not_confirmed_result(self):
        from checkin.services import check_in_ticket
        wait = self._join()
        local_now = timezone.localtime()
        self.event.starts_at = local_now.replace(hour=9, minute=0, second=0, microsecond=0)
        self.event.ends_at = local_now.replace(hour=22, minute=0, second=0, microsecond=0)
        self.event.save(update_fields=['starts_at', 'ends_at'])
        result = check_in_ticket(event=self.event, ticket_code=wait.ticket_code, staff_user=self.staff)
        self.assertEqual(result.status, 'waitlisted')
        wait.refresh_from_db()
        self.assertIsNone(wait.checked_in_at)
        self.client.force_login(self.staff)
        response = self.client.post(reverse('checkin:event_checkin', args=[self.event.pk]), {'ticket_code': wait.ticket_code})
        self.assertContains(response, 'On waitlist')

    def test_lookup_waitlisted_ref_preserves_no_qr(self):
        wait = self._join()
        response = self.client.post(reverse('registrations:lookup'), {
            'ticket_code':wait.ticket_code,'email':wait.email,
        }, follow=True)
        self.assertContains(response, 'Waitlist position')
        self.assertNotContains(response, 'Entry QR code')

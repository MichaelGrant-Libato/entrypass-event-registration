from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from events.models import Event
from registrations.models import Registration


class AttendeeAccessTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.alice = User.objects.create_user(username='alice@example.com', email='alice@example.com', password='StrongDemoPwd42!')
        self.bob = User.objects.create_user(username='bob@example.com', email='bob@example.com', password='StrongDemoPwd42!')
        self.staff = User.objects.create_user(username='staff_test', password='StrongDemoPwd42!', is_staff=True)
        self.admin = User.objects.create_superuser(username='root_test', email='root@example.com', password='StrongDemoPwd42!')
        start = timezone.now() + timedelta(days=4)
        self.event = Event.objects.create(title='Tickets Demo', description='An event', venue='Cebu', starts_at=start, ends_at=start+timedelta(hours=2), capacity=4, status=Event.Status.PUBLISHED)
        self.ticket = Registration.objects.create(event=self.event, full_name='Alice Test', email=self.alice.email, mobile='09171234567', owner=self.alice)

    def test_anonymous_dashboard_redirects_to_login(self):
        response = self.client.get(reverse('accounts:tickets'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/account/login/', response['Location'])

    def test_only_owner_can_see_ticket(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse('accounts:ticket', args=[self.ticket.pk]))
        self.assertContains(response, self.ticket.ticket_code)
        self.assertContains(response, 'Entry QR code for your ticket')

    def test_another_user_cannot_view_guessed_ticket_id(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse('accounts:ticket', args=[self.ticket.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('accounts:tickets')), self.ticket.ticket_code)

    def test_staff_and_admin_denied_attendee_portal(self):
        for user in (self.staff, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse('accounts:tickets')).status_code, 403)
                self.assertEqual(self.client.get(reverse('accounts:ticket', args=[self.ticket.pk])).status_code, 403)

    def test_public_signup_cannot_grant_staff(self):
        response = self.client.post(reverse('accounts:register'), {
            'email':'newattendee@example.com','password1':'SafePassword98!','password2':'SafePassword98!',
            'is_staff':'true','is_superuser':'true',
        })
        self.assertEqual(response.status_code, 302)
        user=get_user_model().objects.get(username='newattendee@example.com')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_staff_cannot_sign_in_via_attendee_login(self):
        response=self.client.post(reverse('accounts:login'), {'username':'staff_test','password':'StrongDemoPwd42!'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_unowned_ticket_not_auto_claimed_by_email(self):
        legacy=Registration.objects.create(event=self.event, full_name='Guest', email=self.bob.email, mobile='09171234568')
        self.client.force_login(self.bob)
        response=self.client.get(reverse('accounts:tickets'))
        self.assertNotContains(response, legacy.ticket_code)
        legacy.refresh_from_db()
        self.assertIsNone(legacy.owner_id)

    def test_guest_ticket_can_be_saved_from_same_browser_session(self):
        legacy=Registration.objects.create(event=self.event, full_name='Guest', email=self.bob.email, mobile='09171234568')
        session=self.client.session
        session['new_registration_id']=legacy.pk
        session.save()
        response=self.client.post(reverse('accounts:login'), {'username':self.bob.email,'password':'StrongDemoPwd42!'})
        self.assertEqual(response.status_code, 302)
        legacy.refresh_from_db()
        self.assertEqual(legacy.owner_id,self.bob.pk)

    def test_guest_ticket_not_claimed_for_different_email(self):
        legacy=Registration.objects.create(event=self.event, full_name='Guest', email=self.bob.email, mobile='09171234568')
        session=self.client.session
        session['new_registration_id']=legacy.pk
        session.save()
        self.client.post(reverse('accounts:login'), {'username':self.alice.email,'password':'StrongDemoPwd42!'})
        legacy.refresh_from_db()
        self.assertIsNone(legacy.owner_id)

    def test_waitlist_shows_position_and_no_active_qr(self):
        ticket=Registration.objects.create(event=self.event, full_name='Bob', email=self.bob.email, mobile='09171234568', status=Registration.Status.WAITLISTED, owner=self.bob)
        self.client.force_login(self.bob)
        response=self.client.get(reverse('accounts:ticket', args=[ticket.pk]))
        self.assertContains(response, 'waiting list')
        self.assertContains(response, '#1')
        self.assertNotContains(response, 'alt="Entry QR code for your ticket"')

    def test_logged_in_booking_is_saved_to_account(self):
        self.client.force_login(self.bob)
        response=self.client.post(reverse('registrations:register', args=[self.event.pk]), {
            'full_name':'Bob Test','email':self.bob.email,'mobile':'09171234568',
        })
        self.assertEqual(response.status_code, 302)
        ticket=Registration.objects.get(event=self.event, email=self.bob.email)
        self.assertEqual(ticket.owner_id,self.bob.pk)


    def test_wrong_email_booking_is_not_added_to_account(self):
        self.client.force_login(self.bob)

        response = self.client.post(
            reverse("registrations:register", args=[self.event.pk]),
            {
                "full_name": "Wrong Email",
                "email": "other@example.com",
                "mobile": "09171234568",
            },
        )

        # The server rejects a booking with another email.
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Use your account email to save this ticket.",
        )

        # No registration should have been created.
        self.assertFalse(
            Registration.objects.filter(
                event=self.event,
                email="other@example.com",
            ).exists()
        )


    def test_logout_requires_post(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse('accounts:logout')).status_code,405)
        self.assertEqual(self.client.post(reverse('accounts:logout')).status_code,302)

    def test_attendee_cannot_access_staff_workspace(self):
        self.client.force_login(self.alice)
        response=self.client.get(reverse('checkin:dashboard'))
        self.assertIn(response.status_code,(302,403))

    def test_attendee_cannot_access_django_admin(self):
        self.client.force_login(self.alice)
        response=self.client.get(reverse('admin:index'))
        self.assertNotEqual(response.status_code,200)

from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from events.models import Event
from registrations.models import Registration


class TicketClaimSecurityTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.a = U.objects.create_user(username='ava@example.com', email='ava@example.com', password='RealPassword42!')
        self.b = U.objects.create_user(username='ben@example.com', email='ben@example.com', password='RealPassword42!')
        self.staff = U.objects.create_user(username='staff_demo', password='RealPassword42!', is_staff=True)
        start = timezone.now() + timedelta(days=8)
        self.event = Event.objects.create(title='Test Portal', description='Test event', venue='Cebu', starts_at=start, ends_at=start+timedelta(hours=2), capacity=15, status=Event.Status.PUBLISHED)
        self.guest = Registration.objects.create(event=self.event, full_name='Ava Guest', email='ava@example.com', mobile='09171234567')

    def test_claim_requires_login(self):
        response = self.client.get(reverse('accounts:claim'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/account/login/', response.url)

    def test_correct_user_and_code_claims_ticket(self):
        self.client.force_login(self.a)
        response = self.client.post(reverse('accounts:claim'), {'ticket_code':self.guest.ticket_code.lower()})
        self.assertRedirects(response, reverse('accounts:tickets'))
        self.guest.refresh_from_db()
        self.assertEqual(self.guest.owner_id, self.a.pk)
        self.assertContains(self.client.get(reverse('accounts:tickets')), self.guest.ticket_code)

    def test_other_email_cannot_claim_even_with_correct_code(self):
        self.client.force_login(self.b)
        response = self.client.post(reverse('accounts:claim'), {'ticket_code':self.guest.ticket_code})
        self.assertEqual(response.status_code,200)
        self.guest.refresh_from_db()
        self.assertIsNone(self.guest.owner_id)

    def test_staff_cannot_use_attendee_claim(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('accounts:claim')).status_code,403)

    def test_claim_requires_valid_code(self):
        self.client.force_login(self.a)
        response = self.client.post(reverse('accounts:claim'), {'ticket_code':'hello'})
        self.assertEqual(response.status_code,200)
        self.guest.refresh_from_db()
        self.assertIsNone(self.guest.owner_id)

    def test_cannot_claim_ticket_twice(self):
        self.client.force_login(self.a)
        self.client.post(reverse('accounts:claim'), {'ticket_code':self.guest.ticket_code})
        self.client.logout()
        self.client.force_login(self.b)
        response = self.client.post(reverse('accounts:claim'), {'ticket_code':self.guest.ticket_code})
        self.assertEqual(response.status_code,200)
        self.guest.refresh_from_db()
        self.assertEqual(self.guest.owner_id,self.a.pk)

    def test_existing_guest_stays_unclaimed_until_proof(self):
        self.client.force_login(self.a)
        self.client.get(reverse('accounts:tickets'))
        self.guest.refresh_from_db()
        self.assertIsNone(self.guest.owner_id)

    def test_anonymous_cannot_see_owned_ticket_via_old_session(self):
        self.guest.owner = self.a
        self.guest.save(update_fields=['owner'])
        session=self.client.session
        session['new_registration_id']=self.guest.pk
        session.save()
        response=self.client.get(reverse('registrations:confirmation'))
        self.assertNotEqual(response.status_code,200)

    def test_other_user_cannot_see_owned_ticket_via_old_session(self):
        self.guest.owner = self.a
        self.guest.save(update_fields=['owner'])
        self.client.force_login(self.b)
        session=self.client.session
        session['new_registration_id']=self.guest.pk
        session.save()
        response=self.client.get(reverse('registrations:confirmation'))
        self.assertNotEqual(response.status_code,200)

    def test_lookup_does_not_expose_owned_ticket_to_guest(self):
        self.guest.owner = self.a
        self.guest.save(update_fields=['owner'])
        response=self.client.post(reverse('registrations:lookup'), {'email':self.a.email,'ticket_code':self.guest.ticket_code})
        self.assertEqual(response.status_code,200)
        self.assertNotContains(response, 'Entry QR code')
        self.assertNotIn('new_registration_id', self.client.session)

    def test_owner_can_still_see_ticket_from_my_tickets(self):
        self.guest.owner = self.a
        self.guest.save(update_fields=['owner'])
        self.client.force_login(self.a)
        response=self.client.get(reverse('accounts:ticket',args=[self.guest.pk]))
        self.assertContains(response,self.guest.ticket_code)

    def test_public_signup_hides_staff_signin(self):
        response=self.client.get(reverse('accounts:login'))
        self.assertNotContains(response,'Staff sign-in')

    def test_navigation_has_no_public_staff_item(self):
        response=self.client.get(reverse('events:list'))
        self.assertContains(response,'Staff access')
        self.assertNotContains(response,'class="nav-link" href="/staff/"')

    def test_staff_login_rejects_attendee_credentials(self):
        response=self.client.post(reverse('checkin:login'),{'username':self.a.username,'password':'RealPassword42!'})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('_auth_user_id',self.client.session)

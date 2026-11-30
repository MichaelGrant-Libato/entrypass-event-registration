"""Account-first registration and waitlist acceptance checks."""
from datetime import timedelta
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from events.models import Event
from registrations.models import Registration


class AccountFirstFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='attendee123@example.com', email='attendee123@example.com',
            password='StrongPassword55!'
        )
        start = timezone.now() + timedelta(days=5)
        self.event = Event.objects.create(
            title='Registration check', description='Test', venue='Cebu',
            starts_at=start, ends_at=start + timedelta(hours=2), capacity=2,
            status=Event.Status.PUBLISHED,
        )
        self.register_url = reverse('registrations:register', args=[self.event.pk])
        self.waitlist_url = reverse('registrations:waitlist', args=[self.event.pk])
        self.data = {'full_name':'Test Attendee','mobile':'09171234567'}

    def test_anonymous_registration_get_and_post_redirect(self):
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                response=method(self.register_url)
                self.assertEqual(response.status_code,302)
                self.assertTrue(response.url.startswith(reverse('accounts:login')))
                self.assertIn(quote(self.register_url, safe='/'),response.url)
        self.assertFalse(Registration.objects.exists())

    def test_anonymous_waitlist_get_and_post_redirect(self):
        self.event.capacity=1
        self.event.save(update_fields=['capacity'])
        Registration.objects.create(event=self.event,full_name='Existing',email='existing@example.com',mobile='09171234567')
        for method in (self.client.get,self.client.post):
            with self.subTest(method=method.__name__):
                response=method(self.waitlist_url)
                self.assertEqual(response.status_code,302)
                self.assertIn(reverse('accounts:login'),response.url)
        self.assertEqual(Registration.objects.count(),1)

    def test_event_button_sends_anonymous_to_login_preserving_event(self):
        response=self.client.get(reverse('events:detail',args=[self.event.pk]))
        self.assertContains(response,reverse('accounts:login')+'?next='+self.register_url)

    def test_login_returns_to_original_event_registration(self):
        response=self.client.post(reverse('accounts:login')+'?next='+self.register_url,{
            'username':self.user.email, 'password':'StrongPassword55!',
            'next':self.register_url,
        })
        self.assertRedirects(response,self.register_url)

    def test_signup_returns_to_original_event_registration(self):
        response=self.client.post(reverse('accounts:register')+'?next='+self.register_url,{
            'email':'newvisitor@example.com','password1':'AnotherStrongPassword55!',
            'password2':'AnotherStrongPassword55!','next':self.register_url,
        })
        self.assertRedirects(response,self.register_url)

    def test_signup_rejects_external_redirect(self):
        response=self.client.post(reverse('accounts:register')+'?next=//malicious.example',{
            'email':'safevisitor@example.com','password1':'AnotherStrongPassword55!',
            'password2':'AnotherStrongPassword55!','next':'//malicious.example',
        })
        self.assertRedirects(response,reverse('accounts:tickets'))

    def test_email_disabled_and_user_owned_ticket(self):
        self.client.force_login(self.user)
        page=self.client.get(self.register_url)
        self.assertContains(page,'disabled')
        response=self.client.post(self.register_url,self.data)
        self.assertRedirects(response,reverse('registrations:confirmation'))
        ticket=Registration.objects.get(event=self.event)
        self.assertEqual(ticket.email,self.user.email)
        self.assertEqual(ticket.owner_id,self.user.pk)
        self.assertContains(self.client.get(reverse('accounts:tickets')),ticket.ticket_code)

    def test_cannot_post_different_email(self):
        self.client.force_login(self.user)
        response=self.client.post(self.register_url,{**self.data,'email':'someoneelse@example.com'})
        self.assertContains(response,'Use your account email to save this ticket.')
        self.assertFalse(Registration.objects.exists())

    def test_reuses_name_and_mobile_from_latest_owned_booking(self):
        older=Event.objects.create(title='Earlier booking',description='Test',venue='Cebu',
            starts_at=timezone.now()+timedelta(days=4),ends_at=timezone.now()+timedelta(days=4,hours=1),
            capacity=5,status=Event.Status.PUBLISHED)
        Registration.objects.create(owner=self.user,event=older,full_name='Saved Name',
            email=self.user.email,mobile='09991234567')
        self.client.force_login(self.user)
        page=self.client.get(self.register_url)
        self.assertContains(page,'Saved Name')
        self.assertContains(page,'09991234567')

    def test_waitlist_owned_by_signed_in_account(self):
        self.event.capacity=1
        self.event.save(update_fields=['capacity'])
        Registration.objects.create(event=self.event,full_name='Existing',email='existing@example.com',mobile='09171234567')
        self.client.force_login(self.user)
        response=self.client.post(self.waitlist_url,self.data)
        self.assertRedirects(response,reverse('registrations:confirmation'))
        wait=Registration.objects.get(event=self.event,email=self.user.email)
        self.assertEqual(wait.status,Registration.Status.WAITLISTED)
        self.assertEqual(wait.owner_id,self.user.pk)

    def test_staff_cannot_register_or_join_waitlist(self):
        staff=get_user_model().objects.create_user(username='operator',email='operator@example.com',
            password='LongTestPassword123!',is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.register_url).status_code,403)
        self.assertEqual(self.client.post(self.waitlist_url,self.data).status_code,403)

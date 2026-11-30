"""UI regression tests: presentation changes must not weaken auth/ownership."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event


class ProfessionalUIRegressionTests(TestCase):
    def test_home_uses_clear_event_discovery_text(self):
        response = self.client.get(reverse("events:list"))
        self.assertContains(response, "Find upcoming events")
        self.assertNotContains(response, "Make it yours")

    def test_guest_navigation_has_public_account_actions(self):
        response = self.client.get(reverse("events:list"))
        self.assertContains(response, reverse("accounts:register"))
        self.assertContains(response, reverse("accounts:login"))
        self.assertNotContains(response, 'class="xp-logout-button"')
        self.assertContains(response, "Staff access")

    def test_attendee_header_has_post_only_sign_out(self):
        user = get_user_model().objects.create_user(
            username="visitor@example.com", email="visitor@example.com",
            password="TemporaryStrongPass55!",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("events:list"))
        self.assertContains(response, reverse("accounts:logout"))
        self.assertContains(response, "My tickets")
        self.assertContains(response, 'method="post"')
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)

    def test_staff_has_separate_navigation(self):
        user = get_user_model().objects.create_user(
            username="staffdemo", password="TemporaryStrongPass55!", is_staff=True,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("events:list"))
        self.assertContains(response, reverse("checkin:logout"))
        self.assertContains(response, "Staff workspace")
        self.assertNotContains(response, 'href="' + reverse("accounts:tickets") + '"')

    def test_login_and_signup_have_direct_headings(self):
        login = self.client.get(reverse("accounts:login"))
        signup = self.client.get(reverse("accounts:register"))
        self.assertContains(login, "<h1>Sign in</h1>", html=True)
        self.assertContains(signup, "<h1>Create an account</h1>", html=True)
        self.assertNotContains(login, "Your next event starts here")
        self.assertNotContains(signup, "More experiences")

    def test_event_details_retain_registration_link(self):
        starts = timezone.now() + timedelta(days=7)
        event = Event.objects.create(
            title="Cebu Community Talk", description="A local event.",
            starts_at=starts, ends_at=starts + timedelta(hours=2),
            venue="Cebu City Hall", capacity=15, status=Event.Status.PUBLISHED,
        )
        response = self.client.get(reverse("events:detail", args=[event.pk]))
        self.assertContains(response, "Event information")
        self.assertContains(response, reverse("registrations:register", args=[event.pk]))
        self.assertContains(response, event.venue)

    def test_ticket_list_empty_state_is_not_fake_dashboard(self):
        user = get_user_model().objects.create_user(
            username="empties@example.com", email="empties@example.com",
            password="TemporaryStrongPass55!",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:tickets"))
        self.assertContains(response, "No tickets yet")
        self.assertNotContains(response, "ALL TICKETS")
        self.assertContains(response, reverse("accounts:claim"))

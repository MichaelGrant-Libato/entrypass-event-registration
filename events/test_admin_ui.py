"""Regression checks for a consistently styled, superuser-only Django admin."""
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.models import Registration


class AdminInterfaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser(
            username="ui_admin", email="ui-admin@example.com",
            password="TestAdminPassword42!",
        )
        cls.staff = User.objects.create_user(
            username="ui_staff", password="TestStaffPassword42!", is_staff=True,
        )
        cls.event = Event.objects.create(
            title="UI test event", description="Test", venue="Cebu",
            starts_at=timezone.now() + timedelta(days=3),
            ends_at=timezone.now() + timedelta(days=3, hours=2),
            capacity=5, status=Event.Status.PUBLISHED,
        )
        Registration.objects.create(
            event=cls.event, full_name="Demo Attendee",
            email="ui-attendee@example.com", mobile="09171234567",
        )

    def test_admin_dashboard_uses_shared_entrypass_theme(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "events/admin-ui.css")
        self.assertContains(response, "EntryPass")
        self.assertContains(response, "Overview")

    def test_events_admin_listing_uses_same_theme(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:events_event_changelist"))
        self.assertContains(response, "events/admin-ui.css")
        self.assertContains(response, "UI test event")

    def test_registration_admin_listing_uses_same_theme(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:registrations_registration_changelist"))
        self.assertContains(response, "events/admin-ui.css")
        self.assertContains(response, "Demo Attendee")

    def test_user_management_admin_uses_same_theme(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:auth_user_changelist"))
        self.assertContains(response, "events/admin-ui.css")

    def test_regular_staff_cannot_access_admin(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:index"))
        self.assertNotEqual(response.status_code, 200)

    def test_custom_admin_stylesheet_is_discoverable(self):
        css_file = finders.find("events/admin-ui.css")
        self.assertTrue(css_file and Path(css_file).is_file())

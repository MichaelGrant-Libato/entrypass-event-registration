from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from registrations.models import Registration

from .models import Event


class StaffEventManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="event_staff", password="TestPassword123!", is_staff=True
        )
        self.non_staff = User.objects.create_user(
            username="regular", password="TestPassword123!"
        )
        self.start = (timezone.localtime(timezone.now()) + timedelta(days=14)).replace(
            second=0, microsecond=0,
        )
        self.event = Event.objects.create(
            title="Existing Event", description="Details", venue="Cebu",
            starts_at=self.start, ends_at=self.start + timedelta(hours=2),
            capacity=3, status=Event.Status.PUBLISHED,
        )
        self.manage_url = reverse("events:manage")
        self.create_url = reverse("events:manage_create")
        self.edit_url = reverse("events:manage_edit", args=[self.event.pk])

    def payload(self, **overrides):
        data = {
            "title": "New Workshop",
            "description": "Software development workshop",
            "venue": "Cebu IT Park",
            "starts_at": self.start.strftime("%Y-%m-%dT%H:%M"),
            "ends_at": (self.start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "30",
            "status": Event.Status.DRAFT,
        }
        data.update(overrides)
        return data

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.manage_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_regular_user_cannot_create_or_edit_events(self):
        self.client.force_login(self.non_staff)
        self.assertEqual(self.client.get(self.manage_url).status_code, 302)
        self.assertEqual(self.client.post(self.create_url, self.payload()).status_code, 302)
        self.assertEqual(self.client.post(self.edit_url, self.payload()).status_code, 302)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Existing Event")
        self.assertFalse(Event.objects.filter(title="New Workshop").exists())

    def test_staff_can_see_management_page(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.manage_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Existing Event")

    def test_staff_can_create_draft_that_stays_hidden(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.create_url, self.payload())
        self.assertRedirects(response, self.manage_url)
        event = Event.objects.get(title="New Workshop")
        self.assertEqual(event.status, Event.Status.DRAFT)
        self.assertNotContains(self.client.get(reverse("events:list")), "New Workshop")

    def test_staff_can_create_published_event_visible_to_attendees(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            self.create_url, self.payload(status=Event.Status.PUBLISHED)
        )
        self.assertRedirects(response, self.manage_url)
        self.assertContains(self.client.get(reverse("events:list")), "New Workshop")

    def test_staff_can_edit_and_close_event(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            self.edit_url,
            self.payload(title="Updated Existing Event", status=Event.Status.CLOSED),
        )
        self.assertRedirects(response, self.manage_url)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Updated Existing Event")
        self.assertEqual(self.event.status, Event.Status.CLOSED)
        self.assertNotContains(
            self.client.get(reverse("events:list")), "Updated Existing Event"
        )

    def test_end_before_start_is_rejected(self):
        self.client.force_login(self.staff)
        earlier = (self.start - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(self.create_url, self.payload(ends_at=earlier))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "End time must be after start time")
        self.assertFalse(Event.objects.filter(title="New Workshop").exists())

    def test_zero_capacity_is_rejected(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.create_url, self.payload(capacity="0"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.filter(title="New Workshop").exists())

    def test_capacity_below_registered_attendees_is_rejected(self):
        for i in range(2):
            Registration.objects.create(
                event=self.event, full_name=f"Attendee {i}",
                email=f"attendee{i}@example.com", mobile="09171234567",
            )
        self.client.force_login(self.staff)
        response = self.client.post(self.edit_url, self.payload(capacity="1"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Capacity cannot be lower than 2")
        self.event.refresh_from_db()
        self.assertEqual(self.event.capacity, 3)

    def test_event_model_enforces_capacity_rule_in_admin_too(self):
        for i in range(2):
            Registration.objects.create(
                event=self.event, full_name=f"Attendee {i}",
                email=f"model{i}@example.com", mobile="09171234567",
            )
        self.event.capacity = 1
        with self.assertRaises(ValidationError):
            self.event.full_clean()

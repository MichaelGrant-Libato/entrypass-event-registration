"""Level 3 camera UI uses the existing protected ticket-check-in workflow."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.models import Registration


class CameraCheckInTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="scan_staff", password="SafePassword123!", is_staff=True)
        self.attendee = User.objects.create_user(username="scan_attendee", password="SafePassword123!")
        start = timezone.localtime(timezone.now()).replace(hour=9, minute=0, second=0, microsecond=0)
        self.event = Event.objects.create(
            title="Camera QR test", description="Test", venue="Demo hall",
            starts_at=start, ends_at=start + timedelta(hours=8),
            capacity=5, status=Event.Status.PUBLISHED,
        )
        self.ticket = Registration.objects.create(
            event=self.event, full_name="Demo Attendee",
            email="demo-scan@example.com", mobile="09171234567",
        )
        self.url = reverse("checkin:event_checkin", args=[self.event.pk])

    def test_scanner_is_on_existing_staff_page(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Scan a QR ticket")
        self.assertContains(response, 'data-l3-scanner')
        self.assertContains(response, 'id="entrypass-checkin-form"')
        self.assertContains(response, "Enter a ticket code manually")
        self.assertContains(response, "level3-scanner.js")
        self.assertContains(response, "level3-scanner.css")

    def test_scanner_assets_are_locally_available(self):
        self.assertIsNotNone(finders.find("events/level3-scanner.js"))
        self.assertIsNotNone(finders.find("events/level3-scanner.css"))

    def test_staff_camera_post_keeps_existing_validation(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {"ticket_code": self.ticket.ticket_code})
        self.assertContains(response, "Checked in")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Registration.Status.CHECKED_IN)
        response = self.client.post(self.url, {"ticket_code": self.ticket.ticket_code})
        self.assertContains(response, "Already checked in")

    def test_nonstaff_cannot_access_camera_page_or_post(self):
        self.client.force_login(self.attendee)
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(self.url, {"ticket_code": self.ticket.ticket_code}).status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Registration.Status.CONFIRMED)

    def test_anonymous_cannot_access_camera_page(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_scanning_other_event_ticket_does_not_check_in(self):
        other = Event.objects.create(
            title="Different event", description="Test", venue="Other",
            starts_at=self.event.starts_at, ends_at=self.event.ends_at,
            capacity=5, status=Event.Status.PUBLISHED,
        )
        other_ticket = Registration.objects.create(
            event=other, full_name="Different Person",
            email="other-scan@example.com", mobile="09171234567",
        )
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {"ticket_code": other_ticket.ticket_code})
        self.assertContains(response, "Invalid ticket")
        other_ticket.refresh_from_db()
        self.assertEqual(other_ticket.status, Registration.Status.CONFIRMED)

    def test_scanning_cancelled_ticket_rejects_entry(self):
        self.ticket.status = Registration.Status.CANCELLED
        self.ticket.save(update_fields=["status"])
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {"ticket_code": self.ticket.ticket_code})
        self.assertContains(response, "Cancelled")
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)

    def test_scanning_waitlisted_ticket_rejects_entry(self):
        self.ticket.status = Registration.Status.WAITLISTED
        self.ticket.save(update_fields=["status"])
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {"ticket_code": self.ticket.ticket_code})
        self.assertContains(response, "On waitlist")
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)

    def test_camera_start_disabled_before_event_day(self):
        self.event.starts_at += timedelta(days=1)
        self.event.ends_at += timedelta(days=1)
        self.event.save(update_fields=["starts_at", "ends_at"])
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertContains(response, 'data-checkin-enabled="false"')
        self.assertContains(response, "Check-in is only available on the event day")

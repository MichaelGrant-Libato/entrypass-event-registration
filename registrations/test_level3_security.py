"""Regression tests for Level 3 lookup, ticket claim, and check-in throttles."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.models import Registration, RequestRateLimit
from registrations.security_limits import consume_request


class PersistentThrottleTests(TestCase):
    def test_blocks_after_configured_limit(self):
        for _ in range(3):
            self.assertEqual(consume_request(scope="unit", principal="alice", limit=3, window_seconds=60), (False, 0))
        limited, retry = consume_request(scope="unit", principal="alice", limit=3, window_seconds=60)
        self.assertTrue(limited)
        self.assertGreater(retry, 0)
        self.assertEqual(RequestRateLimit.objects.count(), 1)
        key = RequestRateLimit.objects.get().key
        self.assertEqual(len(key), 64)
        self.assertNotIn("alice", key)

    def test_scopes_are_independent(self):
        consume_request(scope="lookup", principal="alice", limit=1, window_seconds=60)
        allowed, _ = consume_request(scope="scan", principal="alice", limit=1, window_seconds=60)
        self.assertFalse(allowed)

    def test_window_resets(self):
        consume_request(scope="reset", principal="alice", limit=1, window_seconds=60)
        RequestRateLimit.objects.filter().update(window_started_at=timezone.now() - timedelta(minutes=2))
        limited, _ = consume_request(scope="reset", principal="alice", limit=1, window_seconds=60)
        self.assertFalse(limited)
        self.assertEqual(RequestRateLimit.objects.get().hits, 1)


class RateLimitedEndpointsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="staff_security", password="TestPassword123!", is_staff=True)
        self.attendee = User.objects.create_user(username="security@example.com", email="security@example.com", password="TestPassword123!")
        start = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        self.event = Event.objects.create(title="Security Test Event", description="Security test",
                                          venue="Test Venue", starts_at=start,
                                          ends_at=start + timedelta(hours=8), capacity=10,
                                          status=Event.Status.PUBLISHED)
        self.ticket = Registration.objects.create(event=self.event, full_name="Ana Cruz",
                                                  email="security@example.com", mobile="09171234567")

    def test_lookup_post_is_rate_limited(self):
        url = reverse("registrations:lookup")
        data = {"ticket_code": "EP-" + "0" * 32, "email": "notfound@example.com"}
        for _ in range(20):
            response = self.client.post(url, data, REMOTE_ADDR="192.0.2.10")
            self.assertEqual(response.status_code, 200)
        response = self.client.post(url, data, REMOTE_ADDR="192.0.2.10")
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many ticket lookups", status_code=429)
        self.assertIn("Retry-After", response)

    def test_other_ip_has_separate_lookup_allowance(self):
        url = reverse("registrations:lookup")
        data = {"ticket_code": "EP-" + "0" * 32, "email": "notfound@example.com"}
        for _ in range(20):
            self.client.post(url, data, REMOTE_ADDR="192.0.2.10")
        response = self.client.post(url, data, REMOTE_ADDR="192.0.2.11")
        self.assertEqual(response.status_code, 200)

    def test_claim_post_is_rate_limited(self):
        self.client.force_login(self.attendee)
        url = reverse("accounts:claim")
        for _ in range(12):
            response = self.client.post(url, {"ticket_code": "EP-" + "0" * 32})
            self.assertEqual(response.status_code, 200)
        response = self.client.post(url, {"ticket_code": "EP-" + "0" * 32})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many ticket claims", status_code=429)

    def test_checkin_requests_are_limited_per_staff_account(self):
        self.client.force_login(self.staff)
        url = reverse("checkin:event_checkin", args=[self.event.pk])
        # Count requests at the service boundary to avoid 121 full template renders.
        for _ in range(120):
            consume_request(scope="staff-checkin", principal=f"staff:{self.staff.pk}", limit=120, window_seconds=60)
        response = self.client.post(url, {"ticket_code": self.ticket.ticket_code})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many check-in requests", status_code=429)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Registration.Status.CONFIRMED)

    def test_valid_checkin_still_succeeds_before_limit(self):
        self.client.force_login(self.staff)
        url = reverse("checkin:event_checkin", args=[self.event.pk])
        response = self.client.post(url, {"ticket_code": self.ticket.ticket_code})
        self.assertEqual(response.status_code, 200)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Registration.Status.CHECKED_IN)

    def test_authenticated_lookup_uses_account_limit_not_shared_proxy(self):
        url = reverse("registrations:lookup")
        data = {"ticket_code": "EP-" + "0" * 32, "email": "notfound@example.com"}
        self.client.force_login(self.attendee)
        for _ in range(20):
            self.assertEqual(self.client.post(url, data, REMOTE_ADDR="192.0.2.10").status_code, 200)
        self.assertEqual(self.client.post(url, data, REMOTE_ADDR="192.0.2.10").status_code, 429)
        self.client.logout()
        # A guest sharing the same proxy address has a separate budget.
        self.assertEqual(self.client.post(url, data, REMOTE_ADDR="192.0.2.10").status_code, 200)

    def test_new_ip_cannot_override_limit_with_forwarded_header(self):
        url = reverse("registrations:lookup")
        data = {"ticket_code": "EP-" + "0" * 32, "email": "notfound@example.com"}
        for _ in range(20):
            self.client.post(url, data, REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR=str(_))
        response = self.client.post(url, data, REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR="203.0.113.199")
        self.assertEqual(response.status_code, 429)

"""Health endpoint contract for external HTTP uptime monitors."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class HealthMonitorTests(TestCase):
    def test_health_is_public_json_without_db_access(self):
        with self.assertNumQueries(0):
            response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok", "service": "entrypass"})
        self.assertIn("no-store", response.get("Cache-Control", ""))

    def test_health_rejects_post(self):
        response = self.client.post(reverse("health"))
        self.assertEqual(response.status_code, 405)

    def test_health_succeeds_for_logged_in_staff(self):
        user = get_user_model().objects.create_user(
            username="monitor_test_staff", password="TemporaryStrongPassword43!", is_staff=True
        )
        self.client.force_login(user)
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

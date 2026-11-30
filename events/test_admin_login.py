"""Admin login page branding and superuser-only authorization."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class EntryPassAdminLoginTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            username="admin_login_test", email="admin-login@example.com",
            password="TestPassword495!",
        )
        self.staff = User.objects.create_user(
            username="staff_login_test", password="TestPassword495!", is_staff=True,
        )

    def test_custom_login_template_is_used(self):
        response = self.client.get(reverse("admin:login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin/entrypass_login.html")
        self.assertContains(response, "Administrator sign in")
        self.assertContains(response, "admin-login.css")

    def test_superuser_can_sign_in_normally(self):
        response = self.client.post(reverse("admin:login"), {
            "username": "admin_login_test", "password": "TestPassword495!",
            "next": reverse("admin:index"),
        })
        self.assertRedirects(response, reverse("admin:index"), fetch_redirect_response=False)

    def test_regular_staff_cannot_enter_admin(self):
        response = self.client.post(reverse("admin:login"), {
            "username": "staff_login_test", "password": "TestPassword495!",
            "next": reverse("admin:index"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

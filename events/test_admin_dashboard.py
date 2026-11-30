"""Administrator dashboard, view-only registration records and role isolation."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from registrations.models import Registration


class AdminDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.superuser = User.objects.create_superuser(
            username='superuser_dashboard',
            email='admin-dashboard@example.com',
            password='StrongDashboardPwd42!',
        )
        self.staff = User.objects.create_user(
            username='entrypass_dashboard_staff',
            password='StrongDashboardPwd42!',
            is_staff=True,
        )
        self.attendee = User.objects.create_user(
            username='dashboard_attendee@example.com',
            email='dashboard_attendee@example.com',
            password='StrongDashboardPwd42!',
        )
        start = timezone.now() + timedelta(days=3)
        self.event = Event.objects.create(
            title='Admin Dashboard Demo',
            venue='Cebu', description='Preview test',
            starts_at=start, ends_at=start + timedelta(hours=2),
            capacity=4, status=Event.Status.PUBLISHED,
        )
        self.confirmed = Registration.objects.create(
            event=self.event, full_name='Confirmed Attendee',
            email='confirmed-dashboard@example.com', mobile='09171234567',
            status=Registration.Status.CONFIRMED,
        )
        self.waitlisted = Registration.objects.create(
            event=self.event, full_name='Waiting Attendee',
            email='waiting-dashboard@example.com', mobile='09171234568',
            status=Registration.Status.WAITLISTED,
        )
        self.url = reverse('admin_dashboard')

    def test_dashboard_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response.url)

    def test_staff_cannot_access_admin_dashboard(self):
        self.client.force_login(self.staff)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)

    def test_attendee_cannot_access_admin_dashboard(self):
        self.client.force_login(self.attendee)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)

    def test_superuser_sees_overview(self):
        self.client.force_login(self.superuser)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'admin/entrypass_dashboard.html')
        self.assertContains(response, 'Upcoming events')
        self.assertContains(response, self.event.title)

    def test_dashboard_counts_only_confirmed_as_seat(self):
        self.client.force_login(self.superuser)
        response = self.client.get(self.url)
        self.assertEqual(response.context['active_registrations'], 1)
        self.assertEqual(response.context['waiting_count'], 1)
        self.assertEqual(response.context['upcoming_count'], 1)
        event = response.context['upcoming_events'][0]
        self.assertEqual(event.confirmed_count, 1)
        self.assertEqual(event.remaining, 3)

    def test_staff_and_user_management_are_linked(self):
        self.client.force_login(self.superuser)
        response = self.client.get(self.url)
        self.assertContains(response, reverse('admin:auth_user_add'))
        self.assertContains(response, reverse('admin:auth_user_changelist'))

    def test_registration_records_are_view_only(self):
        self.client.force_login(self.superuser)
        changelist = reverse('admin:registrations_registration_changelist')
        response = self.client.get(changelist)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.confirmed.full_name)
        # The dashboard never enables unsafe editing of status/ticket values.
        change_url = reverse('admin:registrations_registration_change', args=[self.confirmed.pk])
        self.assertNotEqual(self.client.post(change_url, {'status': 'checked_in'}).status_code, 302)
        self.confirmed.refresh_from_db()
        self.assertEqual(self.confirmed.status, Registration.Status.CONFIRMED)

    def test_staff_cannot_use_registration_admin_direct_url(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin:registrations_registration_changelist'))
        self.assertNotEqual(response.status_code, 200)

    def test_admin_index_reverse_uses_dashboard(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'Administration')
        self.assertTemplateUsed(response, 'admin/entrypass_dashboard.html')

from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from events.models import Event
from registrations.models import Registration


class OperationsWorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser('ep_admin', 'admin@example.com', 'DemoSafePassword999!')
        cls.staff = User.objects.create_user('ep_staff', 'staff@example.com', 'DemoSafePassword999!', is_staff=True)
        cls.attendee = User.objects.create_user('ep_attendee', 'attendee@example.com', 'DemoSafePassword999!')
        cls.event = Event.objects.create(
            title='Cebu Developer Night', description='Demo', venue='Cebu IT Park',
            starts_at=timezone.now()+timedelta(days=3),
            ends_at=timezone.now()+timedelta(days=3, hours=2),
            capacity=3, status=Event.Status.PUBLISHED,
        )
        cls.record = Registration.objects.create(
            event=cls.event, full_name='Test Visitor', email='attendee@example.com',
            mobile='09171234567', owner=cls.attendee,
        )
        cls.waiting = Registration.objects.create(
            event=cls.event, full_name='Waiting Visitor', email='waiting@example.com',
            mobile='09171234568', status=Registration.Status.WAITLISTED,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_overview_shows_real_metrics(self):
        result = self.client.get(reverse('operations:overview'))
        self.assertEqual(result.status_code, 200)
        self.assertContains(result, 'Cebu Developer Night')
        self.assertEqual(result.context['active_count'], 1)
        self.assertEqual(result.context['waiting_count'], 1)

    def test_admin_root_links_to_control_workspace(self):
        result = self.client.get('/admin/')
        self.assertEqual(result.status_code, 200)
        self.assertContains(result, reverse('operations:overview'))

    def test_builtin_user_maintenance_remains_accessible_to_admin(self):
        result = self.client.get(reverse('admin:auth_user_changelist'))
        self.assertEqual(result.status_code, 200)

    def test_attendee_and_staff_must_not_access_any_workspace_route(self):
        urls = [
            reverse('operations:overview'), reverse('operations:events'),
            reverse('operations:registrations'), reverse('operations:staff'),
            reverse('operations:staff_create'), reverse('operations:attendees'),
            reverse('operations:registration', args=[self.record.pk]),
            reverse('operations:attendee', args=[self.attendee.pk]),
            reverse('operations:export_registrations'),
        ]
        for user in (self.attendee, self.staff):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)

    def test_visitor_redirected_to_admin_login(self):
        self.client.logout()
        result = self.client.get(reverse('operations:overview'))
        self.assertEqual(result.status_code, 302)
        self.assertIn('/admin/login/', result['Location'])

    def test_event_search_status_and_time_filters(self):
        resp = self.client.get(reverse('operations:events'), {'q':'Developer', 'status':'published', 'when':'all'})
        self.assertContains(resp, 'Cebu Developer Night')
        resp = self.client.get(reverse('operations:events'), {'q':'Nonexistent Event', 'when':'all'})
        self.assertNotContains(resp, 'Cebu Developer Night')

    def test_registration_status_and_event_filters(self):
        resp = self.client.get(reverse('operations:registrations'), {'status':'waitlisted', 'event':str(self.event.pk)})
        self.assertContains(resp, 'Waiting Visitor')
        self.assertNotContains(resp, 'Test Visitor')

    def test_registration_detail_is_read_only(self):
        url = reverse('operations:registration', args=[self.record.pk])
        self.assertContains(self.client.get(url), self.record.ticket_code)
        self.assertEqual(self.client.post(url, {'status':'cancelled'}).status_code, 405)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, Registration.Status.CONFIRMED)

    def test_csv_export_is_filtered_and_quotes_formulas(self):
        self.record.full_name = '=HYPERLINK("evil")'
        self.record.save(update_fields=['full_name'])
        resp = self.client.get(reverse('operations:export_registrations'), {'status':'confirmed'})
        self.assertEqual(resp.status_code, 200)
        self.assertIn('text/csv', resp['Content-Type'])
        self.assertIn("'=HYPERLINK", resp.content.decode())
        self.assertNotIn('Waiting Visitor', resp.content.decode())

    def test_staff_creation_enforces_non_superuser_role(self):
        resp = self.client.post(reverse('operations:staff_create'), {
            'username':'new_staff', 'email':'newstaff@example.com',
            'password1':'LongEnoughPassword777!', 'password2':'LongEnoughPassword777!',
            'is_superuser': 'on',
        })
        self.assertRedirects(resp, reverse('operations:staff'))
        u = get_user_model().objects.get(username='new_staff')
        self.assertTrue(u.is_staff)
        self.assertFalse(u.is_superuser)
        self.assertTrue(u.check_password('LongEnoughPassword777!'))

    def test_staff_creation_rejects_password_mismatch(self):
        resp = self.client.post(reverse('operations:staff_create'), {
            'username':'bad_staff', 'email':'badstaff@example.com',
            'password1':'LongEnoughPassword777!', 'password2':'DifferentPassword777!',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Passwords do not match')
        self.assertFalse(get_user_model().objects.filter(username='bad_staff').exists())

    def test_staff_disable_is_post_only_and_disallows_superuser(self):
        url = reverse('operations:staff_toggle', args=[self.staff.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)
        self.assertEqual(self.client.post(reverse('operations:staff_toggle', args=[self.admin.pk])).status_code, 404)

    def test_attendee_records_only_show_attendees(self):
        resp = self.client.get(reverse('operations:attendees'))
        self.assertContains(resp, 'ep_attendee')
        self.assertNotContains(resp, 'ep_staff')
        self.assertContains(self.client.get(reverse('operations:attendee', args=[self.attendee.pk])), 'Cebu Developer Night')
        self.assertEqual(self.client.get(reverse('operations:attendee', args=[self.staff.pk])).status_code, 404)

    def test_django_admin_links_remain_available(self):
        self.assertContains(self.client.get(reverse('operations:staff')), reverse('admin:auth_user_change', args=[self.staff.pk]))
        self.assertContains(self.client.get(reverse('operations:staff')), reverse('admin:auth_user_password_change', args=[self.staff.pk]))

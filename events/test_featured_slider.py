"""Featured-ticket carousel server rendering checks.

Browser behavior such as timing, hover pausing and keyboard focus must be
verified manually; these tests verify template data and safe fallbacks.
"""
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Event


class FeaturedEventSliderTests(TestCase):
    def setUp(self):
        self.now = timezone.now()

    def make_event(self, title, days, status=Event.Status.PUBLISHED):
        starts_at = self.now + timedelta(days=days)
        return Event.objects.create(
            title=title, description='Demo', venue='Cebu IT Park',
            starts_at=starts_at, ends_at=starts_at + timedelta(hours=2),
            capacity=15, status=status,
        )

    def test_three_events_are_in_the_preview(self):
        events = [self.make_event(f'Event {i}', i) for i in range(1, 4)]
        response = self.client.get(reverse('events:list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode().count('data-featured-slide'), 3)
        self.assertContains(response, f'data-event-url="{reverse("events:detail", args=[events[2].pk])}"')
        self.assertContains(response, '1 / 3')
        for event in events:
            self.assertContains(response, event.title)

    def test_one_event_has_a_static_fallback(self):
        self.make_event('Only available event', 1)
        response = self.client.get(reverse('events:list'))
        self.assertContains(response, 'Only available event')
        self.assertEqual(response.content.decode().count('data-featured-slide'), 1)
        self.assertContains(response, 'data-featured-controls hidden')

    def test_empty_schedule_has_a_placeholder_without_real_slides(self):
        response = self.client.get(reverse('events:list'))
        self.assertContains(response, 'New event details will appear here.')
        self.assertEqual(response.content.decode().count('data-featured-slide'), 0)
        self.assertContains(response, 'data-featured-controls hidden')

    def test_only_future_published_events_are_featured(self):
        self.make_event('Shown event', 3)
        self.make_event('Private draft', 4, Event.Status.DRAFT)
        self.make_event('Closed event', 5, Event.Status.CLOSED)
        self.make_event('Past event', -3)
        response = self.client.get(reverse('events:list'))
        self.assertContains(response, 'Shown event')
        self.assertNotContains(response, 'Private draft')
        self.assertNotContains(response, 'Closed event')
        self.assertNotContains(response, 'Past event')
        self.assertEqual(response.content.decode().count('data-featured-slide'), 1)

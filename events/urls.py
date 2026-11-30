
from django.urls import path
from . import management_views, views
from registrations import waitlist_views

app_name = "events"

urlpatterns = [
    path("", views.event_list, name="list"),
    path("events/<int:pk>/", views.event_detail, name="detail"),
    path("manage/events/", management_views.manage_events, name="manage"),
    path("manage/events/new/", management_views.create_event, name="manage_create"),
    path("manage/events/<int:pk>/edit/", management_views.edit_event, name="manage_edit"),
    path("manage/events/<int:pk>/waitlist/", waitlist_views.staff_waitlist, name="manage_waitlist"),
]

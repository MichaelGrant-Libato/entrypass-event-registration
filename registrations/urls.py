
from django.urls import path

from . import views, waitlist_views

app_name = "registrations"

urlpatterns = [
    path(
        "events/<int:event_id>/register/",
        views.event_registration,
        name="register",
    ),
    path(
        "events/<int:event_id>/waitlist/",
        waitlist_views.event_waitlist,
        name="waitlist",
    ),
    path(
        "confirmation/",
        views.registration_confirmation,
        name="confirmation",
    ),
    path(
        "lookup/",
        views.ticket_lookup,
        name="lookup",
    ),
]

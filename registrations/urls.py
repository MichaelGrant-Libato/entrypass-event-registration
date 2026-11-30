
from django.urls import path

from . import views, waitlist_views, level2_views

app_name = "registrations"

urlpatterns = [
    path("my-tickets/<int:pk>/cancel/", level2_views.cancel_my_ticket, name="cancel_mine"),
    path("guest-ticket/cancel/", level2_views.cancel_guest_ticket, name="cancel_guest"),
    path("staff/events/<int:event_id>/registrations/<int:pk>/cancel/", level2_views.cancel_staff_ticket, name="cancel_staff"),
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

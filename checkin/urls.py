
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from .forms import StaffLoginForm
from . import views, level2_views

app_name = "checkin"

urlpatterns = [
    path("events/<int:event_id>/registrations/<int:pk>/undo/", level2_views.undo_ticket, name="undo_ticket"),
    path("events/<int:event_id>/export/", level2_views.export_attendees, name="export_attendees"),
    path("events/<int:event_id>/counter/", level2_views.event_counter, name="event_counter"),
    path(
        "",
        views.dashboard,
        name="dashboard",
    ),
    path(
        "events/<int:event_id>/checkin/",
        views.event_checkin,
        name="event_checkin",
    ),
    path(
        "login/",
        LoginView.as_view(
            template_name="checkin/login.html",
            authentication_form=StaffLoginForm,
            next_page="checkin:dashboard",
        ),
        name="login",
    ),
    path(
        "logout/",
        LogoutView.as_view(
            next_page="checkin:login",
        ),
        name="logout",
    ),
    path(
        "events/<int:event_id>/attendees/",
        views.event_attendees,
        name="event_attendees",
    ),
]

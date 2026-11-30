from django.contrib.auth.views import LogoutView
from django.urls import path
from .views import AttendeeLoginView, claim_ticket, my_ticket, my_tickets, sign_up

app_name = "accounts"

urlpatterns = [
    path("register/", sign_up, name="register"),
    path("login/", AttendeeLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="events:list"), name="logout"),
    path("tickets/", my_tickets, name="tickets"),
    path("tickets/claim/", claim_ticket, name="claim"),
    path("tickets/<int:pk>/", my_ticket, name="ticket"),
]

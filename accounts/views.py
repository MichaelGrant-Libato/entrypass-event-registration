from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from registrations.models import Registration
from registrations.qr import generate_ticket_qr
from registrations.security_limits import consume_request
from .forms import AttendeeLoginForm, AttendeeSignUpForm, TicketClaimForm


def _save_recent_guest_ticket(request, user):
    # A recent guest booking may be saved by the same browser session,
    # only when its email matches the authenticated account.
    registration_id = request.session.get("new_registration_id")
    if registration_id:
        Registration.objects.filter(
            pk=registration_id, owner__isnull=True,
            email__iexact=user.email,
        ).update(owner=user)


def _attendee_only(user):
    if user.is_staff or user.is_superuser or not user.is_active:
        raise PermissionDenied("This page is for attendee accounts only.")


def _safe_signup_next(request):
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if (candidate.startswith("/") and not candidate.startswith("//")
            and url_has_allowed_host_and_scheme(
                candidate, allowed_hosts={request.get_host()},
                require_https=request.is_secure())):
        return candidate
    return ""


@never_cache
@require_http_methods(["GET", "POST"])
def sign_up(request):
    next_url = _safe_signup_next(request)
    if request.user.is_authenticated:
        return redirect("checkin:dashboard") if request.user.is_staff else redirect(next_url or "accounts:tickets")
    form = AttendeeSignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        _save_recent_guest_ticket(request, user)
        return redirect(next_url or "accounts:tickets")
    return render(request, "accounts/signup.html", {"form": form, "next": next_url})


class AttendeeLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = AttendeeLoginForm
    next_page = "accounts:tickets"
    redirect_authenticated_user = False

    def form_valid(self, form):
        result = super().form_valid(form)
        _save_recent_guest_ticket(self.request, self.request.user)
        return result


@never_cache
@login_required(login_url="accounts:login")
@require_GET
def my_tickets(request):
    _attendee_only(request.user)
    tickets = list(Registration.objects.filter(owner=request.user).select_related("event").order_by("-registered_at"))
    return render(request, "accounts/tickets.html", {
        "tickets": tickets,
        "total_count": len(tickets),
        "confirmed_count": sum(t.status in (Registration.Status.CONFIRMED, Registration.Status.CHECKED_IN) for t in tickets),
        "waiting_count": sum(t.status == Registration.Status.WAITLISTED for t in tickets),
    })


@never_cache
@login_required(login_url="accounts:login")
@require_http_methods(["GET", "POST"])
def claim_ticket(request):
    _attendee_only(request.user)
    form = TicketClaimForm(request.POST or None)
    if request.method == "POST":
        limited, retry_after = consume_request(
            scope="ticket-claim", principal=f"account:{request.user.pk}",
            limit=12, window_seconds=300,
        )
        if limited:
            form.add_error(None, "Too many ticket claims. Please try again in a few minutes.")
            response = render(
                request, "accounts/claim.html", {"form": form}, status=429,
            )
            response["Retry-After"] = str(retry_after)
            return response
    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["ticket_code"]
        # No email-only claims: possession of the random ticket code and
        # a signed-in account with a matching email are both required.
        # A conditional UPDATE also prevents simultaneous double claims.
        with transaction.atomic():
            claimed = Registration.objects.filter(
                ticket_code=code,
                email__iexact=request.user.email,
                owner__isnull=True,
            ).update(owner=request.user)
        if claimed == 1:
            return redirect("accounts:tickets")
        # Uniform failure so we don't disclose whether a code exists,
        # belongs to a different email, or is already claimed.
        form.add_error(None, "We couldn't add that ticket. Check its code and the email used for registration, or contact the organizer.")
    return render(request, "accounts/claim.html", {"form": form})


@never_cache
@login_required(login_url="accounts:login")
@require_GET
def my_ticket(request, pk):
    _attendee_only(request.user)
    ticket = get_object_or_404(
        Registration.objects.select_related("event"), pk=pk, owner=request.user,
    )
    entry_valid = ticket.status in (
        Registration.Status.CONFIRMED,
        Registration.Status.CHECKED_IN,
    )
    position = None
    if ticket.status == Registration.Status.WAITLISTED:
        position = Registration.objects.filter(
            event_id=ticket.event_id,
            status=Registration.Status.WAITLISTED,
        ).filter(
            Q(registered_at__lt=ticket.registered_at)
            | Q(registered_at=ticket.registered_at, pk__lte=ticket.pk)
        ).count()
    return render(request, "accounts/ticket_detail.html", {
        "ticket": ticket, "entry_valid": entry_valid,
        "qr_code_data": generate_ticket_qr(ticket.ticket_code) if entry_valid else None,
        "queue_position": position,
    })

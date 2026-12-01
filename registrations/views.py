
from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from events.models import Event

from .forms import AttendeeRegistrationForm, TicketLookupForm
from .qr import generate_ticket_qr
from .models import Registration
from .services import RegistrationError, register_attendee
from .security_limits import consume_request, remote_ip
from .waitlist import queue_position


CAPACITY_STATUSES = [
    Registration.Status.CONFIRMED,
    Registration.Status.CHECKED_IN,
]


@never_cache
@login_required(login_url="accounts:login")
@require_http_methods(["GET", "POST"])
def event_registration(request, event_id):
    if request.user.is_staff or request.user.is_superuser or not request.user.is_active or not request.user.email:
        raise PermissionDenied("An active attendee account is required.")
    event = get_object_or_404(
        Event,
        pk=event_id,
        status=Event.Status.PUBLISHED,
    )

    registered_count = Registration.objects.filter(
        event=event,
        status__in=CAPACITY_STATUSES,
    ).count()

    spots_left = max(event.capacity - registered_count, 0)

    # Prevent displaying the form for closed or full events.
    if request.method == "GET":
        if event.starts_at <= timezone.now() or spots_left == 0:
            return redirect("events:detail", pk=event.pk)

    form = AttendeeRegistrationForm(
        request.POST if request.method == "POST" else None
    )

    # The account owns the registration; browser-supplied email is never trusted.
    account_email = request.user.email.strip().lower()
    form.fields["email"].initial = account_email
    form.fields["email"].disabled = True
    if request.method == "GET":
        previous = Registration.objects.filter(owner=request.user).order_by("-registered_at").first()
        if previous:
            form.fields["full_name"].initial = previous.full_name
            form.fields["mobile"].initial = previous.mobile
    if request.method == "POST" and form.is_valid():
        posted_email = request.POST.get("email")
        if posted_email is not None and posted_email.strip().lower() != account_email:
            form.add_error("email", "Use your account email to save this ticket.")

    if request.method == "POST" and form.is_valid():
        try:
            registration = register_attendee(
                event_id=event.pk,
                full_name=form.cleaned_data["full_name"],
                email=form.cleaned_data["email"],
                mobile=form.cleaned_data["mobile"],
                owner=request.user,
            )

        except RegistrationError as error:
            form.add_error(None, str(error))

        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))

        else:
            # Only this browser session can view this confirmation.
            request.session["new_registration_id"] = registration.pk

            return redirect("registrations:confirmation")

    return render(
        request,
        "registrations/registration_form.html",
        {
            "event": event,
            "form": form,
            "spots_left": spots_left,
        },
    )


@never_cache
@require_GET
def registration_confirmation(request):
    registration_id = request.session.get(
        "new_registration_id"
    )

    if not registration_id:
        return redirect("events:list")

    registration = (
        Registration.objects.select_related("event")
        .filter(pk=registration_id)
        .first()
    )

    if registration is None:
        return redirect("events:list")


    can_present_ticket = registration.status in (
        Registration.Status.CONFIRMED, Registration.Status.CHECKED_IN,
    )
    # Ticket ownership wins over any old or shared browser session.
    if registration.owner_id is not None and (
        not request.user.is_authenticated
        or registration.owner_id != request.user.pk
    ):
        request.session.pop("new_registration_id", None)
        return redirect("accounts:login" if not request.user.is_authenticated else "events:list")

    # Do not expose another account's ticket via an old browser session.
    if request.user.is_authenticated and not request.user.is_staff:
        if registration.owner_id is None and registration.email.lower() == request.user.email.lower():
            Registration.objects.filter(pk=registration.pk, owner__isnull=True).update(owner=request.user)
            registration.owner_id = request.user.id
        elif registration.owner_id != request.user.id:
            request.session.pop("new_registration_id", None)
            return redirect("accounts:tickets")

    return render(
        request,
        "registrations/confirmation.html",
        {
            "registration": registration,
            "queue_position": queue_position(registration),
            "qr_code_data": generate_ticket_qr(registration.ticket_code)
            if can_present_ticket else None,
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
def ticket_lookup(request):
    form = TicketLookupForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST":
        # Revoke access to any previously viewed ticket
        # before processing a new lookup.
        request.session.pop("new_registration_id", None)

        limited, retry_after = consume_request(
            scope="ticket-lookup",
            principal=(f"account:{request.user.pk}" if request.user.is_authenticated
                       else f"ip:{remote_ip(request)}"),
            limit=20, window_seconds=300,
        )
        if limited:
            form.add_error(None, "Too many ticket lookups. Please try again in a few minutes.")
            response = render(
                request, "registrations/ticket_lookup.html",
                {"form": form}, status=429,
            )
            response["Retry-After"] = str(retry_after)
            return response

        if form.is_valid():
            ticket_code = form.cleaned_data["ticket_code"]
            email = form.cleaned_data["email"]

            registration = Registration.objects.filter(
                ticket_code=ticket_code,
                email__iexact=email,
            ).first()

            if registration is None or (
                registration.owner_id is not None
                and registration.owner_id != getattr(request.user, "pk", None)
            ):
                form.add_error(None, "Ticket not found")
            elif registration.owner_id is not None:
                return redirect("accounts:ticket", pk=registration.pk)
            else:
                request.session["new_registration_id"] = registration.pk
                return redirect("registrations:confirmation")

    return render(
        request,
        "registrations/ticket_lookup.html",
        {"form": form},
    )


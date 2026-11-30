"""Public waitlist registration and staff-only FIFO promotion screens."""
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from events.models import Event
from .forms import AttendeeRegistrationForm
from .models import Registration
from .services import CAPACITY_STATUSES, RegistrationError
from .waitlist import join_waitlist, promote_next


@never_cache
@require_http_methods(['GET', 'POST'])
def event_waitlist(request, event_id):
    event = get_object_or_404(Event, pk=event_id, status=Event.Status.PUBLISHED)
    if event.starts_at <= timezone.now():
        return redirect('events:detail', pk=event.pk)

    taken = Registration.objects.filter(event=event, status__in=CAPACITY_STATUSES).count()
    waiting = Registration.objects.filter(event=event, status=Registration.Status.WAITLISTED).count()
    if taken < event.capacity and waiting == 0:
        return redirect('registrations:register', event_id=event.pk)

    form = AttendeeRegistrationForm(request.POST or None)
    if request.user.is_authenticated and not request.user.is_staff:
        form.fields["email"].initial = request.user.email
        form.fields["email"].widget.attrs["readonly"] = "readonly"
        if request.method == 'POST' and form.is_valid():
            if form.cleaned_data["email"].lower() != request.user.email.strip().lower():
                form.add_error("email", "Use your account email to save this waitlist entry.")

    if request.method == 'POST' and form.is_valid():
        try:
            registration = join_waitlist(
                event_id=event.pk,
                full_name=form.cleaned_data['full_name'],
                email=form.cleaned_data['email'],
                mobile=form.cleaned_data['mobile'],
            )
        except RegistrationError as error:
            form.add_error(None, str(error))
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            if request.user.is_authenticated and not request.user.is_staff:
                Registration.objects.filter(
                    pk=registration.pk, owner__isnull=True,
                    email__iexact=request.user.email,
                ).update(owner=request.user)
            request.session['new_registration_id'] = registration.pk
            return redirect('registrations:confirmation')

    return render(request, 'registrations/waitlist_join.html', {
        'event': event, 'form': form, 'waiting_count': waiting,
    })


def staff_required(view):
    return user_passes_test(
        lambda user: user.is_authenticated and user.is_active and user.is_staff,
        login_url='checkin:login',
    )(view)


@never_cache
@staff_required
@require_http_methods(['GET', 'POST'])
def staff_waitlist(request, pk):
    event = get_object_or_404(Event, pk=pk)
    if request.method == 'POST':
        try:
            result = promote_next(event_id=event.pk, staff_user=request.user)
        except RegistrationError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f'{result.full_name} has been promoted to a confirmed attendee.')
        return redirect('events:manage_waitlist', pk=event.pk)

    waiting = list(Registration.objects.filter(
        event=event, status=Registration.Status.WAITLISTED,
    ).order_by('registered_at', 'pk'))
    taken = Registration.objects.filter(event=event, status__in=CAPACITY_STATUSES).count()
    can_promote = (
        bool(waiting) and taken < event.capacity
        and event.status == Event.Status.PUBLISHED
        and event.starts_at > timezone.now()
    )
    return render(request, 'registrations/waitlist_manage.html', {
        'event': event, 'waiting': waiting,
        'taken': taken, 'can_promote': can_promote,
    })

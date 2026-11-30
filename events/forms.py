from django import forms

from .models import Event


class EventManagementForm(forms.ModelForm):
    """Staff-facing form for creating and editing event details."""

    class Meta:
        model = Event
        fields = [
            "title", "description", "venue", "starts_at", "ends_at",
            "capacity", "status",
        ]
        labels = {
            "starts_at": "Start time (Cebu)",
            "ends_at": "End time (Cebu)",
        }
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Event title"}),
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": "What is this event about?"}),
            "venue": forms.TextInput(attrs={"placeholder": "Venue and room"}),
            "starts_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "ends_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "capacity": forms.NumberInput(attrs={"min": 1}),
            "status": forms.Select(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("starts_at", "ends_at"):
            self.fields[name].input_formats = [
                "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S",
            ]
            self.fields[name].help_text = "Local time in Asia/Manila (UTC+8)."

    def clean_capacity(self):
        capacity = self.cleaned_data["capacity"]
        if self.instance.pk:
            taken = self.instance.registrations.filter(
                status__in=("confirmed", "checked_in"),
            ).count()
            if capacity < taken:
                raise forms.ValidationError(
                    f"Capacity cannot be lower than {taken} confirmed attendees."
                )
        return capacity

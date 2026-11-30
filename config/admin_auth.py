"""Only active superusers can authenticate through the administrator login."""
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError


class SuperuserOnlyAdminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            # Do not disclose whether the account exists or is staff.
            raise ValidationError("Invalid administrator credentials.", code="not_superuser")

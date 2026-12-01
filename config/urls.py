"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin

# Only superusers may enter Django admin, even if a staff account is authenticated.
def _admin_access(request):
    return request.user.is_authenticated and request.user.is_active and request.user.is_superuser

admin.site.has_permission = _admin_access
admin.site.site_header = "EntryPass administration"
admin.site.site_title = "EntryPass admin"
admin.site.index_title = "Overview"
from django.urls import include, path
from config.admin_dashboard import admin_dashboard
from config.health import health_check

urlpatterns = [
    path('control/', include('operations.urls')),
    path("health/", health_check, name="health"),

    path("admin/", admin.site.admin_view(admin_dashboard), name="admin_dashboard"),
    path("admin/", admin.site.urls),
    path("account/", include("accounts.urls")),
    path("staff/", include("checkin.urls")),
    path("registrations/", include("registrations.urls")),
    path("", include("events.urls")),
]

# Only superusers may sign in to the EntryPass administrator portal.
from config.admin_auth import SuperuserOnlyAdminAuthenticationForm
admin.site.login_template = "admin/entrypass_login.html"
admin.site.login_form = SuperuserOnlyAdminAuthenticationForm

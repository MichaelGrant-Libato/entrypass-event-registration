"""Shallow, public health response for uptime monitoring.

No database access, authentication, sensitive metadata or third-party calls.
This confirms the Django worker is serving HTTP; it is not a DB readiness probe.
"""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@never_cache
@require_GET
def health_check(request):
    return JsonResponse({"status": "ok", "service": "entrypass"})

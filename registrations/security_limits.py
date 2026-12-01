"""Persistent request throttling shared by Django processes and web workers.

Protects ticket references from repeated lookup attempts without trusting user-
controlled X-Forwarded-For headers. Rate-limit keys contain no plaintext IPs.
"""
import hashlib
import hmac
import math

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import RequestRateLimit


def consume_request(*, scope, principal, limit, window_seconds):
    """Return (limited: bool, retry_after_seconds: int).

    On PostgreSQL, locking the counter row serializes concurrent requests.
    The first request in a new fixed window counts as one.
    """
    if not scope or not principal or limit < 1 or window_seconds < 1:
        raise ValueError("Invalid rate limit configuration")
    identity = f"{scope}\0{principal}".encode("utf-8")
    secret = str(settings.SECRET_KEY).encode("utf-8")
    key = hmac.new(secret, identity, hashlib.sha256).hexdigest()
    now = timezone.now()

    with transaction.atomic():
        bucket, _ = RequestRateLimit.objects.select_for_update().get_or_create(
            key=key,
            defaults={"window_started_at": now, "hits": 0},
        )
        age = (now - bucket.window_started_at).total_seconds()
        if age >= window_seconds or age < 0:
            bucket.window_started_at = now
            bucket.hits = 1
            bucket.save(update_fields=["window_started_at", "hits"])
            return False, 0
        if bucket.hits >= limit:
            return True, max(1, math.ceil(window_seconds - age))
        bucket.hits += 1
        bucket.save(update_fields=["hits"])
        return False, 0


def remote_ip(request):
    # HTTP_X_FORWARDED_FOR is not used: clients can forge it unless the entire
    # proxy trust chain is explicitly configured and secured.
    return request.META.get("REMOTE_ADDR") or "unknown"

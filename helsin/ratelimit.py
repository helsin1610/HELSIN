"""Small fixed-window rate limiter backed by Django's cache framework.

Good enough for sensitive endpoints (login, registration, coupons, reviews, AI chat).  The default
LocMemCache is per-process; configure a shared cache backend when running several workers.
"""
from dataclasses import dataclass

from django.core.cache import cache


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int


def client_ip(request):
    """Peer address as seen by Django.  X-Forwarded-For is deliberately NOT trusted."""
    return request.META.get('REMOTE_ADDR', 'unknown')


def identity_for(request):
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        return f'u{user.pk}'
    return f'ip:{client_ip(request)}'


def hit(scope, identity, limit, window):
    """Record one hit for ``identity`` in ``scope``; report whether it is still within ``limit``/``window`` seconds."""
    key = f'rl:{scope}:{identity}'
    if cache.add(key, 1, timeout=window):
        return RateLimitResult(True, limit - 1, window)
    try:
        count = cache.incr(key)
    except ValueError:                      # key expired between add() and incr()
        cache.add(key, 1, timeout=window)
        count = 1
    return RateLimitResult(count <= limit, max(limit - count, 0), window)


def reset(scope, identity):
    cache.delete(f'rl:{scope}:{identity}')

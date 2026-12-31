from django.core.cache import cache


def allow_request(bucket, identifier, limit, period):
    """Allow up to `limit` requests per cache window for the given identifier."""
    key = f"safe:throttle:{bucket}:{identifier}"
    if cache.add(key, 1, timeout=period):
        return True

    try:
        return cache.incr(key) <= limit
    except ValueError:
        # The key may have expired between the initial add and increment.
        return cache.add(key, 1, timeout=period)

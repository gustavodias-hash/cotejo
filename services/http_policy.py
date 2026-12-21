"""How often a portal may be called and when a request may be repeated."""

import threading
import time

import requests

MAXIMUM_WAIT_SECONDS = 30.0

# Statuses that usually go away on their own.
TEMPORARY_STATUSES = frozenset({429, 500, 502, 503, 504})
# The portal refused the request before processing it.
REFUSED_STATUSES = frozenset({429})


class RateLimiter:
    """Space requests evenly; each caller reserves its own time slot."""

    def __init__(self, requests_per_second, clock=time.monotonic):
        self._interval = 1 / requests_per_second
        self._clock = clock
        self._next_slot = 0.0
        self._lock = threading.Lock()

    def set_rate(self, requests_per_second):
        with self._lock:
            self._interval = 1 / requests_per_second

    def reserve(self):
        """Return how many seconds to wait before sending the request."""
        with self._lock:
            now = self._clock()
            slot = max(now, self._next_slot)
            self._next_slot = slot + self._interval
            return slot - now


_shared_limiters = {}
_shared_limiters_lock = threading.Lock()


def shared_limiter(portal, requests_per_second):
    """Return one limiter per portal, so two screens cannot add up their rates."""
    with _shared_limiters_lock:
        limiter = _shared_limiters.get(portal)
        if limiter is None:
            limiter = _shared_limiters[portal] = RateLimiter(requests_per_second)
        else:
            limiter.set_rate(requests_per_second)
        return limiter


def may_repeat_status(status, repeatable):
    """A POST that may have had an effect is repeated only if it was refused."""
    return status in (TEMPORARY_STATUSES if repeatable else REFUSED_STATUSES)


def may_repeat_error(error, repeatable):
    """Without a connection the request never left, so it is always repeatable."""
    if isinstance(error, requests.ConnectTimeout):
        return True
    if isinstance(error, requests.exceptions.SSLError):
        return False
    return repeatable and isinstance(
        error,
        (
            requests.Timeout,
            requests.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    )


def retry_delay(attempt, backoff_seconds, retry_after=None):
    """Double the wait at each attempt, or follow the Retry-After header."""
    delay = backoff_seconds * 2 ** (attempt - 1)
    try:
        delay = max(delay, float(retry_after))
    except (TypeError, ValueError):  # missing, or a date instead of seconds
        pass
    return min(delay, MAXIMUM_WAIT_SECONDS)

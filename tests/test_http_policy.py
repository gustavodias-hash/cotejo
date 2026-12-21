import threading
import unittest

import requests

from services.http_policy import (
    MAXIMUM_WAIT_SECONDS,
    RateLimiter,
    may_repeat_error,
    may_repeat_status,
    retry_delay,
    shared_limiter,
)


class RateLimiterTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0

    def test_calls_are_spaced_evenly(self):
        limiter = RateLimiter(4, clock=lambda: self.now)
        self.assertEqual([limiter.reserve() for _ in range(4)], [0, 0.25, 0.5, 0.75])

    def test_idle_time_does_not_accumulate_a_burst(self):
        limiter = RateLimiter(2, clock=lambda: self.now)
        limiter.reserve()
        self.now += 60
        self.assertEqual([limiter.reserve(), limiter.reserve()], [0, 0.5])

    def test_threads_never_share_a_slot(self):
        limiter = RateLimiter(10, clock=lambda: self.now)
        waits = []
        threads = [
            threading.Thread(target=lambda: waits.append(limiter.reserve()))
            for _ in range(20)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len({round(wait, 6) for wait in waits}), 20)

    def test_one_limiter_per_portal(self):
        first = shared_limiter("https://a.test", 5)
        self.assertIs(shared_limiter("https://a.test", 9), first)
        self.assertIsNot(shared_limiter("https://b.test", 5), first)


class RetryPolicyTests(unittest.TestCase):
    def test_statuses(self):
        for status in (429, 500, 502, 503, 504):
            self.assertTrue(may_repeat_status(status, repeatable=True))
        for status in (200, 303, 400, 401, 404, 501):
            self.assertFalse(may_repeat_status(status, repeatable=True))

    def test_a_post_with_possible_effect_repeats_only_when_refused(self):
        self.assertTrue(may_repeat_status(429, repeatable=False))
        self.assertFalse(may_repeat_status(503, repeatable=False))
        self.assertTrue(may_repeat_error(requests.ConnectTimeout(), repeatable=False))
        for error in (requests.ReadTimeout(), requests.ConnectionError()):
            self.assertFalse(may_repeat_error(error, repeatable=False))
            self.assertTrue(may_repeat_error(error, repeatable=True))

    def test_certificate_and_address_errors_are_permanent(self):
        for error in (requests.exceptions.SSLError(), requests.exceptions.InvalidURL()):
            self.assertFalse(may_repeat_error(error, repeatable=True))

    def test_wait_doubles_and_has_a_limit(self):
        self.assertEqual([retry_delay(n, 0.5) for n in (1, 2, 3, 4)], [0.5, 1, 2, 4])
        self.assertEqual(retry_delay(20, 1), MAXIMUM_WAIT_SECONDS)

    def test_retry_after_only_extends_the_wait(self):
        self.assertEqual(retry_delay(1, 0.5, "3"), 3)
        self.assertEqual(retry_delay(3, 1, "1"), 4)
        self.assertEqual(retry_delay(1, 0.5, "Wed, 21 Oct 2026 07:28:00 GMT"), 0.5)
        self.assertEqual(retry_delay(1, 0.5, "9999"), MAXIMUM_WAIT_SECONDS)


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch

import limits


class LimiterTests(unittest.TestCase):
    def test_visitor_and_site_caps(self):
        limiter = limits.Limiter()
        buckets = lambda who: [(f'a:{who}', 2, limits.HOUR), ('a:all', 3, limits.DAY)]
        self.assertTrue(limiter.allow(buckets('x')))
        self.assertTrue(limiter.allow(buckets('x')))
        self.assertFalse(limiter.allow(buckets('x')))
        self.assertTrue(limiter.allow(buckets('y')))
        self.assertFalse(limiter.allow(buckets('z')))

    def test_window_expires(self):
        limiter = limits.Limiter()
        with patch.object(limits, 'monotonic', return_value=0.0):
            self.assertTrue(limiter.allow([('a', 1, limits.HOUR)]))
        with patch.object(limits, 'monotonic', return_value=float(limits.HOUR)):
            self.assertTrue(limiter.allow([('a', 1, limits.HOUR)]))

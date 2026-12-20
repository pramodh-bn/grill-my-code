import unittest
from unittest.mock import patch

import grill
from grill import GateError

OVERLOADED = GateError('Nebius returned HTTP 529. Detail: System is overloaded')


@patch('grill.sleep')
class NebiusRetryTests(unittest.TestCase):
    def test_retries_overload_then_returns_reply(self, sleep):
        with patch('grill.get_json', side_effect=[OVERLOADED, {'ok': 1}]) as call:
            self.assertEqual(grill.post_nebius('u', {}, 'k')[0], {'ok': 1})
        self.assertEqual(call.call_count, 2)

    def test_gives_up_after_two_retries(self, sleep):
        with patch('grill.get_json', side_effect=OVERLOADED) as call:
            with self.assertRaises(GateError):
                grill.post_nebius('u', {}, 'k')
        self.assertEqual(call.call_count, 3)

    def test_other_errors_and_slow_failures_are_not_retried(self, sleep):
        with patch('grill.get_json', side_effect=GateError('Nebius returned HTTP 401.')) as call:
            with self.assertRaises(GateError):
                grill.post_nebius('u', {}, 'k')
        self.assertEqual(call.call_count, 1)
        with patch('grill.get_json', side_effect=OVERLOADED) as call, \
             patch('grill.monotonic', side_effect=[0.0, 0.0, 7.0]):
            with self.assertRaises(GateError):
                grill.post_nebius('u', {}, 'k')
        self.assertEqual(call.call_count, 1)

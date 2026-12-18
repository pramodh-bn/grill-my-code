import unittest

from coach import CoachStore, collapse_repeated_question, verified_session_lines
from grill import GateError

SOURCE = (
    "SESSION_TTL = 60 * 60\n"
    "x = 1\n"
    "if now - session.created >= SESSION_TTL:\n"
    "    del sessions[key]\n"
    "def grade_interview():\n"
    "    if session is None or monotonic() - session.created >= SESSION_TTL:\n"
    "        raise LookupError('This interview has expired. Start a new one.')\n"
)


class CoachTests(unittest.TestCase):
    def setUp(self):
        self.sandbox_calls = []
        self.store = CoachStore(
            phrase_fn=None,
            source_reader=lambda: SOURCE,
            sandbox_fn=self.fake_sandbox,
        )

    def fake_sandbox(self, files):
        self.sandbox_calls.append(files)
        return {
            'ran': True, 'command': 'python3 harness on real server.py (at 3600s, missing session ID)',
            'commit': 'local', 'exitCode': 0, 'ok': True, 'durationSeconds': 3.1,
            'stdout': 'at_3600: expired -> This interview has expired.\n'
                      'missing_id: expired -> This interview has expired.',
            'stderr': '',
        }

    def test_verified_lines_and_tampered_source(self):
        lines = verified_session_lines(SOURCE)
        self.assertEqual((lines['ttl'][0], lines['cleanup'][0], lines['grade'][0]), (1, 3, 6))
        with self.assertRaisesRegex(GateError, 'session-expiry branch changed'):
            verified_session_lines(SOURCE.replace('>= SESSION_TTL', '> SESSION_TTL'))

    def test_wrong_prediction_gets_equality_hint_then_fresh_case_and_debrief(self):
        first = self.store.start('sender-a')
        self.assertIn("dogfooding", first)
        self.assertIn("not your repository", first)
        self.assertIn('You submit at exactly 3,600 seconds. Does grading begin?', first)
        self.assertIn('server.py:6', first)
        self.assertIn('sandbox', first)
        self.assertIn('Reply yes or no, then explain.', first)

        hint = self.store.handle('sender-a', 'Yes. I thought it expired only after the hour was over.')
        self.assertIn('What happens at equality?', hint)
        self.assertIn('server.py:6', hint)
        self.assertNotIn('its ID is missing', hint)
        self.assertIn('Luxor sandbox check', hint)
        self.assertIn('on prototype server.py', hint)
        self.assertEqual(len(self.sandbox_calls), 1)

        fresh = self.store.handle('sender-a', 'Yes, equality counts as expired.')
        self.assertIn('only ten seconds old, but its ID is missing. Does grading begin?', fresh)
        self.assertIn('server.py:6', fresh)

        check = self.store.handle('sender-a', 'No')
        self.assertIn('Correct: when the ID is missing', check)
        self.assertIn('What would you check before predicting the result?', check)

        design = self.store.handle('sender-a', 'Check whether the session ID exists in _sessions first.')
        self.assertIn("instead of trusting the client's timer?", design)

        debrief = self.store.handle('sender-a', 'Client timers can be manipulated, so the server rechecks.')
        self.assertIn('initial prediction corrected with hint', debrief)
        self.assertIn('equality retry correct', debrief)
        self.assertIn('fresh case (missing ID) correct', debrief)
        self.assertIn('not auto-graded', debrief)
        self.assertFalse(self.store.has_session('sender-a'))

    def test_correct_initial_answer_skips_equality_hint(self):
        self.store.start('sender-a')
        fresh = self.store.handle('sender-a', 'No, equality counts as expired, so grading does not begin.')
        self.assertIn('its ID is missing', fresh)
        self.assertNotIn('What happens at equality?', fresh)
        self.store.handle('sender-a', 'no')
        self.store.handle('sender-a', 'check the session lookup')
        debrief = self.store.handle('sender-a', 'the server cannot trust the client')
        self.assertIn('initial prediction initially correct', debrief)
        self.assertIn('equality retry not needed', debrief)

    def test_unclear_initial_answer_is_rephrased_then_fresh_case(self):
        self.store.start('sender-a')
        follow_up = self.store.handle('sender-a', 'maybe it depends')
        self.assertIn('Answer yes or no', follow_up)
        fresh = self.store.handle('sender-a', 'no, grading does not begin')
        self.assertIn('its ID is missing', fresh)
        self.store.handle('sender-a', 'maybe')
        self.store.handle('sender-a', 'check the ID')
        debrief = self.store.handle('sender-a', 'server-side check')
        self.assertIn('initial prediction clarified after an unclear answer', debrief)
        self.assertIn('fresh case (missing ID) unclear', debrief)

    def test_sandbox_command_runs_boundary_check_and_keeps_session(self):
        self.store.start('sender-a')
        reply = self.store.handle('sender-a', '@grillmycode sandbox')
        self.assertIn('Luxor sandbox check', reply)
        self.assertIn('on prototype server.py: exit 0 in 3.1s.', reply)
        self.assertIn('at_3600: expired', reply)
        self.assertIn('The coach session continues.', reply)
        self.assertEqual(len(self.sandbox_calls), 1)
        self.assertIn('server.py', self.sandbox_calls[0])
        fresh = self.store.handle('sender-a', 'no')
        self.assertIn('its ID is missing', fresh)

    def test_nebius_phrasing_is_used_and_invalid_output_falls_back(self):
        proof = {'provider': 'Nebius Token Factory', 'model': 'served/model', 'latencyMs': 800, 'completionTokens': 21}
        custom = ('Your session is still alive and you submit at exactly 3,600 seconds. '
                  'Does grading begin? See `server.py:6` for the `comparison`.')
        store = CoachStore(phrase_fn=lambda prompt: (custom, proof), source_reader=lambda: SOURCE)
        reply = store.start('sender-a')
        self.assertIn('See server.py:6 for the comparison.', reply)
        self.assertNotIn('`', reply)
        self.assertNotIn('Coach phrasing', reply)
        self.assertNotIn('served/model', reply)

        bad = CoachStore(phrase_fn=lambda prompt: ('hello there', proof), source_reader=lambda: SOURCE)
        reply = bad.start('sender-a')
        self.assertIn('You submit at exactly 3,600 seconds. Does grading begin?', reply)
        self.assertNotIn('Coach phrasing', reply)

        def boom(prompt):
            raise GateError('Nebius down')

        fallback = CoachStore(phrase_fn=boom, source_reader=lambda: SOURCE)
        reply = fallback.start('sender-a')
        self.assertIn('Nebius phrasing unavailable; verified template used.', reply)

    def test_prompt_carries_builder_message_and_verified_lines(self):
        seen = {}

        def capture(prompt):
            seen['prompt'] = prompt
            return ('Does grading begin at exactly 3,600 seconds? Check server.py:6.', {'model': 'm', 'latencyMs': 1})

        store = CoachStore(phrase_fn=capture, source_reader=lambda: SOURCE)
        store.start('sender-a')
        store.handle('sender-a', 'Yes, I thought it expired after the hour')
        self.assertIn('server.py:6', seen['prompt'])
        self.assertIn('Yes, I thought it expired after the hour', seen['prompt'])

    def test_repeated_trailing_question_is_collapsed(self):
        self.assertEqual(
            collapse_repeated_question('At server.py:6, does grading begin? Does grading begin?'),
            'At server.py:6, does grading begin?',
        )
        self.assertEqual(collapse_repeated_question('First? Second?'), 'First? Second?')

    def test_repeated_unclear_answers_move_on_instead_of_looping(self):
        self.store.start('sender-a')
        first = self.store.handle('sender-a', 'maybe')
        self.assertIn('Answer yes or no', first)
        second = self.store.handle('sender-a', 'hmm')
        self.assertIn('Moving on.', second)
        self.assertIn('its ID is missing', second)


if __name__ == '__main__':
    unittest.main()

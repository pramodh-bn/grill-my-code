import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from behavior_demo import read_choice, read_target, run_demo, verified_branches
from grill import GateError


SOURCE = '''def _gate_satisfied(gate, question_type):
    if gate == "any":
        return True
    if gate == "open":
        return question_type in ("open", "meaning")
    if gate == "meaning":
        return question_type == "meaning"
    return False
'''


class BehaviorDemoTests(unittest.TestCase):
    def test_verified_branches_and_tampered_source(self):
        branches = verified_branches(SOURCE)
        self.assertFalse(branches["meaning"].accepts("open"))
        self.assertTrue(branches["open"].accepts("meaning"))
        for changed in (SOURCE.replace('("open", "meaning")', '("open",)'),
                        SOURCE.replace('return question_type == "meaning"', 'return True'),
                        SOURCE.replace('if gate == "meaning":', 'if gate != "meaning":'),
                        SOURCE.replace('    return False', '    return True')):
            with self.subTest(changed=changed), self.assertRaises(GateError):
                verified_branches(changed)

    def test_local_working_tree_is_supported(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'app' / 'session.py'
            file.parent.mkdir()
            file.write_text(SOURCE, encoding='utf-8')
            revision, source, citation = read_target(folder)
            self.assertEqual(revision, 'local working tree')
            self.assertEqual(source, SOURCE)
            self.assertEqual(citation, str(file))

    def test_wrong_answer_gets_hint_and_transfer(self):
        answers = iter(['yes, I thought any gate works', 'no, open differs from meaning',
                        'yes, meaning is included'])
        messages = []
        with patch('behavior_demo.read_target', return_value=('local working tree', SOURCE, 'app/session.py')):
            result = run_demo('any', input_fn=lambda prompt: next(answers), output_fn=messages.append)
        self.assertEqual((result['initial_correct'], result['corrected_with_hint'], result['transfer_correct']),
                         (False, True, True))
        self.assertTrue(any('Hint:' in msg for msg in messages))

    def test_correct_answer_gets_no_assistance_and_direct_transfer(self):
        answers = iter(['no, the equality only accepts meaning', 'yes, meaning is in the tuple'])
        messages = []
        with patch('behavior_demo.read_target', return_value=('local working tree', SOURCE, 'app/session.py')):
            result = run_demo('any', input_fn=lambda prompt: next(answers), output_fn=messages.append)
        self.assertEqual((result['initial_answer'], result['initial_correct'],
                          result['corrected_with_hint'], result['transfer_answer'], result['transfer_correct']),
                         ('correct', True, False, 'correct', True))
        text = '\n'.join(messages)
        self.assertNotIn('Hint:', text)
        self.assertNotIn('Unclear answer', text)
        self.assertIn('now reverse the direction', text)

    def test_unclear_answer_gets_targeted_follow_up_before_transfer(self):
        answers = iter(['maybe it depends', 'no, the comparison only accepts meaning',
                        'yes, meaning is allowed'])
        messages = []
        with patch('behavior_demo.read_target', return_value=('local working tree', SOURCE, 'app/session.py')):
            result = run_demo('any', input_fn=lambda prompt: next(answers), output_fn=messages.append)
        self.assertEqual((result['initial_answer'], result['initial_correct'], result['corrected_with_hint']),
                         ('unclear', False, True))
        text = '\n'.join(messages)
        self.assertIn('Unclear answer', text)
        self.assertIn('apply that comparison in reverse', text)
        self.assertIn('clarified after an unclear answer', text)
        self.assertNotIn('Hint:', text)

    def test_unclear_transfer_answer_is_labeled_without_credit(self):
        answers = iter(['no', 'maybe'])
        messages = []
        with patch('behavior_demo.read_target', return_value=('local working tree', SOURCE, 'app/session.py')):
            result = run_demo('any', input_fn=lambda prompt: next(answers), output_fn=messages.append)
        self.assertEqual((result['transfer_answer'], result['transfer_correct']), ('unclear', False))
        self.assertIn('transfer unclear', '\n'.join(messages))

    def test_correct_answer_skips_hint_and_source_change_blocks_result(self):
        answers = iter(['no', 'yes'])
        with patch('behavior_demo.read_target', side_effect=[('local working tree', SOURCE, 'app/session.py'),
                                                             ('local working tree', SOURCE + '\n', 'app/session.py')]):
            with self.assertRaisesRegex(GateError, 'Source changed'):
                run_demo('any', input_fn=lambda prompt: next(answers), output_fn=lambda msg: None)

    def test_ambiguous_answer_is_not_counted(self):
        for answer in ('yes, maybe', 'yes, not exactly', 'I do not know', 'yes or no'):
            with self.subTest(answer=answer):
                self.assertIsNone(read_choice(answer))

    def test_clear_explanations_with_common_negations_still_count(self):
        for answer, expected in (('no, it does not', False),
                                 ('No, open is not equal to meaning', False),
                                 ('Yes, the open branch allows open or meaning', True),
                                 ('yes, not sure', None)):
            with self.subTest(answer=answer):
                self.assertIs(read_choice(answer), expected)

    def test_equality_phrase_and_short_words_are_classified(self):
        for answer, expected in (('Equality counts. The session expires before grading starts.', True),
                                 ('yeah', True),
                                 ('nope', False),
                                 ('no idea', None),
                                 ('hmm', None)):
            with self.subTest(answer=answer):
                self.assertIs(read_choice(answer), expected)


if __name__ == '__main__':
    unittest.main()

import unittest
from unittest.mock import patch

from fetch_job import prepare_question, repository_from_message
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


class FetchJobTests(unittest.TestCase):
    def test_one_repository_required(self):
        self.assertEqual(repository_from_message('Interview https://github.com/example/repo'),
                         'https://github.com/example/repo')
        self.assertEqual(repository_from_message('Interview https://github.com/example/repo/tree/main/src/core.'),
                         'https://github.com/example/repo/tree/main/src/core')
        for text in ('no url', 'https://github.com/a/b and https://github.com/c/d'):
            with self.subTest(text=text), self.assertRaises(GateError):
                repository_from_message(text)

    def test_question_has_verified_pinned_lines(self):
        with patch('fetch_job.read_target', return_value=('a' * 40, SOURCE, 'https://github.com/example/repo/blob/' + 'a' * 40 + '/app/session.py')):
            result = prepare_question('https://github.com/example/repo')
        self.assertIn('#L6', result)
        self.assertIn('#L7', result)
        self.assertIn('aaaaaaa', result)

    def test_unsupported_source_fails_without_question(self):
        with patch('fetch_job.read_target', return_value=('a' * 40, SOURCE.replace('== "meaning"', '!= "meaning"'), 'citation')):
            with self.assertRaises(GateError):
                prepare_question('https://github.com/example/repo')


if __name__ == '__main__':
    unittest.main()

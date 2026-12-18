import unittest

import json

from fetch_interview import (
    CardReply, InterviewStore, START_HINT, interview_request_from_message,
    parse_numbered_answers, strip_mentions,
)
from grill import GateError

COMMIT = 'a' * 40
URL = 'https://github.com/example/repo'
SOURCES = {'config.py': 'TIMEOUT = 30\nMAX_RETRIES = 3\nRETRY_BACKOFF = 2\nQUEUE_LIMIT = 10\nPAGE_SIZE = 25\n'}
ITEMS = [
    {'id': f'F{index}', 'question': f'Question {index}?', 'value': value,
     'path': 'config.py', 'line': index,
     'citation': f'https://github.com/example/repo/blob/{COMMIT}/config.py#L{index}'}
    for index, value in enumerate(('30', '3', '2', '10', '25'), start=1)
]
RESULT = {
    'repository': URL, 'commit': COMMIT, 'model': 'served/model', 'partial_scan': False,
    'questions': ITEMS, 'seconds': {'total': 1.5},
    'model_run': {'provider': 'Nebius Token Factory', 'model': 'served/model',
                  'latencyMs': 1200, 'completionTokens': 42},
    'provider': 'nebius',
}


class FetchInterviewTests(unittest.TestCase):
    def setUp(self):
        self.fetches = []

        def fake_fetch(owner, repo, pinned_commit=None, prefix="", lens="general"):
            self.fetches.append((owner, repo, pinned_commit, prefix, lens))
            return pinned_commit, SOURCES, False

        self.sandbox_calls = []
        self.requests = []

        def fake_run(url, lens='general', provider=None):
            self.requests.append((url, lens, provider))
            return RESULT, SOURCES

        self.store = InterviewStore(
            run_fn=fake_run,
            fetch_fn=fake_fetch,
            sandbox_fn=self.fake_sandbox,
            shorten_fn=lambda url: 'https://is.gd/test',
            cards=False,
        )

    def fake_sandbox(self, owner, repo, commit, sources):
        self.sandbox_calls.append((owner, repo, commit, sources))
        return {'ran': True, 'command': 'python3 -m unittest discover -s tests -q', 'commit': commit,
                'exitCode': 0, 'ok': True, 'durationSeconds': 4.2, 'stdout': 'OK\nRan 2 tests', 'stderr': ''}

    def test_start_returns_five_questions_with_nebius_proof(self):
        reply = self.store.handle('sender-a', f'Interview {URL}')
        self.assertIn('5 questions on example/repo.', reply)
        self.assertNotIn('Nebius', reply)
        self.assertNotIn('served/model', reply)
        self.assertNotIn('commit', reply)
        self.assertNotIn('completion tokens', reply)
        for index, item in enumerate(ITEMS, start=1):
            self.assertIn(f'{index}. {item["question"]}', reply)
            self.assertIn(f'{item["path"]}:{item["line"]}', reply)
            self.assertNotIn(item['citation'], reply)
        self.assertNotIn('http', reply)
        self.assertIn('sandbox', reply)

    def test_lens_and_provider_prefixes_are_parsed(self):
        url, lens, provider = interview_request_from_message(
            f'backend nexus {URL}'
        )
        self.assertEqual(url, URL)
        self.assertEqual(lens, 'backend')
        self.assertEqual(provider, 'fireworks')

        url, lens, provider = interview_request_from_message(
            f'shipmas design {URL}'
        )
        self.assertEqual(url, URL)
        self.assertEqual(lens, 'system-design')
        self.assertEqual(provider, 'nebius')

    def test_design_lens_uses_four_facts_and_one_reflection(self):
        design_items = [
            {**ITEMS[0], 'kind': 'fact'},
            {**ITEMS[1], 'kind': 'fact'},
            {**ITEMS[2], 'kind': 'fact'},
            {**ITEMS[3], 'kind': 'fact'},
            {**ITEMS[4], 'kind': 'reflection'},
        ]
        design_result = {**RESULT, 'questions': design_items, 'lens': 'system-design'}

        def fake_design_run(url, lens='general', provider=None):
            self.requests.append((url, lens, provider))
            return design_result, SOURCES

        self.store._run = fake_design_run
        reply = self.store.handle('sender-a', f'design nexus {URL}')
        self.assertIn('4 scored questions and 1 ungraded design reflection', reply)
        self.assertIn('Question 1?', reply)
        graded = self.store.handle('sender-a', '1) 30 2) 3 3) 2 4) 10 5) reflection')
        self.assertIn('Score: 4/4 (100%)', graded)
        self.assertEqual(self.requests, [(URL, 'system-design', 'fireworks')])

    def test_proof_command_shows_model_tokens_commit_and_scan(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', 'proof')
        self.assertIn('Model: Nebius Token Factory served/model', reply)
        self.assertIn('Latency: 1.20s · 42 completion tokens', reply)
        self.assertIn('Commit: ' + COMMIT, reply)
        self.assertIn('Scan:', reply)

    def test_links_command_returns_clickable_citations_on_request(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', 'links')
        self.assertIn('Source links at commit aaaaaaa', reply)
        for item in ITEMS:
            self.assertIn(f'{item["path"]}:{item["line"]}', reply)
            self.assertIn('https://is.gd/test', reply)

    def test_code_command_returns_cited_source_lines_without_urls(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', 'code')
        self.assertIn('Cited lines at commit aaaaaaa:', reply)
        self.assertIn('1. config.py:1', reply)
        self.assertIn('TIMEOUT = 30', reply)
        self.assertNotIn('http', reply)

    def test_card_reply_builds_custom_card_with_questions_and_buttons(self):
        store = InterviewStore(run_fn=lambda url, lens='general', provider=None: (RESULT, SOURCES), cards=True)
        reply = store.handle('sender-a', f'Interview {URL}')
        self.assertIsInstance(reply, CardReply)
        self.assertEqual(reply.text, 'Fill the answer boxes, tap a button, or reply with numbered answers.')
        self.assertEqual(len(reply.cards), 1)
        card = reply.cards[0]
        self.assertEqual(card['card_kind'], 'custom')
        self.assertEqual(card['card_protocol_version'], '1')
        self.assertEqual(card['requires_card_interaction'], 'true')
        payload = json.loads(card['card_payload'])
        root = payload['root']
        self.assertEqual(root['type'], 'section')
        self.assertIn('5 questions on example/repo', root['title'])
        values = [child.get('value', '') for child in root['children']]
        self.assertIn('1. Question 1?', values)
        self.assertIn('config.py:1', values)
        inputs = [child['name'] for child in root['children'] if child['type'] == 'input']
        self.assertEqual(inputs, ['q1', 'q2', 'q3', 'q4', 'q5'])
        actions = [child['action']['selection']['action']
                   for child in root['children'] if child['type'] == 'button']
        self.assertEqual(actions, ['grade'])
        hint = [child['value'] for child in root['children'] if child['type'] == 'text'][-1]
        self.assertIn('links', hint)

    def test_grading_with_cards_returns_result_card(self):
        store = InterviewStore(run_fn=lambda url, lens='general', provider=None: (RESULT, SOURCES),
                               fetch_fn=lambda owner, repo, pinned_commit=None, prefix="", lens="general": (pinned_commit, SOURCES, False),
                               cards=True)
        store.handle('sender-a', URL)
        reply = store.handle('sender-a', '1) 30 2) 3 3) 2 4) 10 5) 25')
        self.assertIsInstance(reply, CardReply)
        self.assertEqual(reply.text, 'Graded. Details below.')
        payload = json.loads(reply.cards[0]['card_payload'])
        root = payload['root']
        self.assertEqual(root['title'], 'Score: 5/5 (100%) on example/repo')
        values = [child.get('value', '') for child in root['children']]
        self.assertIn('1. ✓ Question 1?', values)
        self.assertIn('Expected 30 · config.py:1', values)
        self.assertIn('TIMEOUT = 30', values)

    def test_numbered_answers_are_graded_after_pinned_recheck(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', '@grillmycode 1) 30 seconds 2) 3 3) 2 4) 10 5) 25')
        self.assertIn('Score: 5/5 (100%)', reply)
        self.assertIn('1. ✓ 30 — config.py:1', reply)
        self.assertEqual(self.fetches, [('example', 'repo', COMMIT, '', 'general')])
        self.assertEqual(self.store.handle('sender-a', '1) 30'), START_HINT)

    def test_scoped_subdirectory_url_keeps_prefix_for_grading(self):
        scoped = 'https://github.com/example/repo/tree/main/sub'
        reply = self.store.handle('sender-a', f'Interview {scoped}')
        self.assertIn('5 questions on example/repo/sub.', reply)
        self.assertIn('Score: 5/5', self.store.handle('sender-a', '1) 30 2) 3 3) 2 4) 10 5) 25'))
        self.assertEqual(self.fetches, [('example', 'repo', COMMIT, 'sub', 'general')])

    def test_partial_answers_score_only_surfaced_facts(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', '1) 30 seconds\n3) 2')
        self.assertIn('Score: 2/5 (40%)', reply)
        self.assertIn('2. ✗ expected 3', reply)
        self.assertIn('4. ✗ expected 10', reply)

    def test_unnumbered_reply_asks_for_numbers_and_keeps_session(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', 'maybe 30')
        self.assertIn('numbered answers', reply)
        self.assertIn('Score: 1/5', self.store.handle('sender-a', '1) 30'))

    def test_sandbox_command_runs_check_and_keeps_session(self):
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', '@grillmycode sandbox')
        self.assertIn('Luxor sandbox check', reply)
        self.assertIn('Luxor sandbox check passed: ran 2 repository tests in a fresh VM (4.2s, exit 0, at commit aaaaaaa).', reply)
        self.assertIn('Command: python3 -m unittest discover -s tests -q', reply)
        self.assertIn('OK', reply)
        self.assertEqual(self.sandbox_calls, [('example', 'repo', COMMIT, SOURCES)])
        self.assertIn('Score: 5/5', self.store.handle('sender-a', '1) 30 2) 3 3) 2 4) 10 5) 25'))

    def test_sandbox_not_configured_reports_reason(self):
        self.store._sandbox = lambda *args: {'ran': False, 'reason': 'LUXOR_API_KEY is not configured on this server.'}
        self.store.handle('sender-a', URL)
        reply = self.store.handle('sender-a', 'sandbox')
        self.assertIn('Luxor sandbox: not run', reply)
        self.assertIn('LUXOR_API_KEY', reply)

    def test_changed_pinned_commit_refuses_score(self):
        self.store.handle('sender-a', URL)
        self.store._fetch = lambda owner, repo, pinned_commit=None, prefix="", lens="general": ('b' * 40, SOURCES, False)
        with self.assertRaisesRegex(GateError, 'Pinned commit changed'):
            self.store.handle('sender-a', '1) 30')

    def test_plain_message_without_session_returns_start_hint(self):
        self.assertEqual(self.store.handle('sender-a', 'hello'), START_HINT)

    def test_sessions_are_per_sender_and_new_url_restarts(self):
        self.store.handle('sender-a', URL)
        self.assertEqual(self.store.handle('sender-b', '1) 30'), START_HINT)
        restarted = self.store.handle('sender-a', 'Try https://github.com/example/repo')
        self.assertIn('5 questions on example/repo.', restarted)

    def test_failed_run_raises_without_creating_session(self):
        def boom(url, lens='general', provider=None):
            raise GateError('Only 2 verified candidate facts found; need five.')

        self.store._run = boom
        with self.assertRaises(GateError):
            self.store.handle('sender-a', URL)
        self.assertEqual(self.store.handle('sender-a', '1) 30'), START_HINT)

    def test_expired_sessions_are_pruned(self):
        self.store = InterviewStore(ttl_seconds=0, run_fn=lambda url, lens='general', provider=None: (RESULT, SOURCES))
        self.store.handle('sender-a', URL)
        self.assertEqual(self.store.handle('sender-a', '1) 30'), START_HINT)

    def test_strip_mentions_and_numbered_parser(self):
        for raw, expected in (('@grillmycode 1) 30', '1) 30'),
                              ('grillmycode: 2) 3', '2) 3'),
                              ('1) 30 @grillmycode', '1) 30'),
                              ('@grillmycode\u200b: yes', 'yes'),
                              ('@grillmycode: yes', 'yes')):
            with self.subTest(raw=raw):
                self.assertEqual(strip_mentions(raw), expected)
        self.assertEqual(parse_numbered_answers('1) 30 2) 3', 5), {1: '30', 2: '3'})
        self.assertEqual(parse_numbered_answers('1. version 1.2 is fine', 5), {1: 'version 1.2 is fine'})
        self.assertEqual(parse_numbered_answers('9) ignored 1) kept', 5), {1: 'kept'})


if __name__ == '__main__':
    unittest.main()

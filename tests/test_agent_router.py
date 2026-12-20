import unittest

from agent_router import HELP_TEXT, AgentRouter
from coach import CoachStore
from fetch_interview import InterviewStore

COACH_SOURCE = (
    "SESSION_TTL = 60 * 60\n"
    "if now - session.created >= SESSION_TTL:\n"
    "    del sessions[key]\n"
    "if session is None or monotonic() - session.created >= SESSION_TTL:\n"
    "    raise LookupError('expired')\n"
)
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
}


class AgentRouterTests(unittest.TestCase):
    def setUp(self):
        self.fetches = []
        interviews = InterviewStore(
            run_fn=lambda url, lens='general', provider=None: (RESULT, SOURCES),
            fetch_fn=lambda owner, repo, pinned_commit=None, prefix='', lens='general': (
                self.fetches.append((owner, repo, pinned_commit, prefix, lens)) or (pinned_commit, SOURCES, False)),
            sandbox_fn=lambda *args: {'ran': False, 'reason': 'LUXOR_API_KEY is not configured on this server.'},
            shorten_fn=lambda url: '',
            cards=False,
        )
        coach = CoachStore(
            phrase_fn=None,
            source_reader=lambda: COACH_SOURCE,
            sandbox_fn=lambda files: {'ran': False, 'reason': 'LUXOR_API_KEY is not configured on this server.'},
        )
        self.router = AgentRouter(interviews=interviews, coach=coach, cards=False)

    def test_unknown_message_returns_help_text(self):
        reply = self.router.handle('sender-a', 'hello')
        self.assertEqual(reply, HELP_TEXT)
        self.assertIn('Interview <paste a public GitHub repo URL>', reply)
        self.assertNotIn('https://', reply)
        self.assertIn('coach', reply)
        self.assertIn('not your repository', reply)

    def test_provider_commands_switch_model_provider(self):
        reply = self.router.handle('sender-a', 'nexus')
        self.assertIn('Fireworks Nexus', reply)
        self.assertEqual(self.router.interviews.provider_for('sender-a'), 'fireworks')

        reply = self.router.handle('sender-a', 'shipmas')
        self.assertIn('Nebius Token Factory', reply)
        self.assertEqual(self.router.interviews.provider_for('sender-a'), 'nebius')

    def test_provider_prefix_on_repository_url_uses_requested_provider(self):
        self.router.handle('sender-a', 'nexus')
        reply = self.router.handle('sender-a', f'nexus backend {URL}')
        self.assertIn('5 questions on example/repo.', reply)
        self.assertEqual(self.router.interviews.provider_for('sender-a'), 'fireworks')

    def test_coach_command_starts_coach_and_answers_route_to_it(self):
        first = self.router.handle('sender-a', '@grillmycode coach')
        self.assertIn("Demo coach", first)
        self.assertIn("not your repository", first)
        self.assertIn('You submit at exactly 3,600 seconds. Does grading begin?', first)
        self.assertIn('server.py:4', first)
        fresh = self.router.handle('sender-a', 'no')
        self.assertIn('its ID is missing', fresh)

    def test_url_routes_to_five_question_interview_and_grades(self):
        reply = self.router.handle('sender-a', f'Interview {URL}')
        self.assertIn('5 questions on example/repo.', reply)
        self.assertNotIn('Nebius', reply)
        graded = self.router.handle('sender-a', '1) 30 2) 3 3) 2 4) 10 5) 25')
        self.assertIn('Score: 5/5 (100%)', graded)
        self.assertEqual(self.fetches, [('example', 'repo', COMMIT, '', 'general')])

    def test_switching_between_coach_and_interview_clears_the_other_session(self):
        self.router.handle('sender-a', 'coach')
        interview = self.router.handle('sender-a', URL)
        self.assertIn('5 questions on example/repo.', interview)
        self.assertFalse(self.router.coach.has_session('sender-a'))
        coach = self.router.handle('sender-a', 'coach')
        self.assertIn('Does grading begin?', coach)
        self.assertFalse(self.router.interviews.has_session('sender-a'))

    def test_coach_sandbox_command_reports_not_configured(self):
        self.router.handle('sender-a', 'coach')
        reply = self.router.handle('sender-a', 'sandbox')
        self.assertIn('Luxor sandbox: not run', reply)
        self.assertIn('LUXOR_API_KEY', reply)

    def test_coach_evict_routes_to_card_coach(self):
        first = self.router.handle('sender-a', '@grillmycode coach evict')
        self.assertIn('MAX_SESSIONS', first)
        self.assertIn('100 stored sessions', first)
        self.assertIn('server.py:', first)
        reply = self.router.handle('sender-a', 'yes')
        self.assertIn('evicted user tries to grade', reply)


if __name__ == '__main__':
    unittest.main()

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server
from grill import GateError


REPO = 'https://github.com/example/public'
COMMIT = 'a' * 40
SOURCE = 'TIMEOUT = 12\n'
ITEM = {'id': 'F1', 'question': 'What timeout?', 'path': 'app/config.py', 'line': 1,
        'value': '12', 'citation': f'https://github.com/example/public/blob/{COMMIT}/app/config.py#L1'}
RESULT = {'commit': COMMIT, 'partial_scan': False, 'seconds': {'total': .5}, 'questions': [ITEM] * 5}


class ServerTests(unittest.TestCase):
    def setUp(self):
        with server._lock:
            server._sessions.clear()
        server._limiter.clear()

    def test_start_hides_values_and_grade_rechecks_pinned_source(self):
        # Use five distinct IDs, since the actual generator guarantees uniqueness.
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)],
                  'model_run': {'provider': 'Nebius Token Factory', 'model': 'served/model',
                                'latencyMs': 99, 'completionTokens': 17}}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})), \
             patch.object(server, 'fetch_sources', return_value=(COMMIT, {'app/config.py': SOURCE}, False)) as fetch:
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'provider': 'nebius', 'questionCount': 5})
            self.assertNotIn('"value"', json.dumps(session))
            self.assertNotIn('TIMEOUT = 12', json.dumps(session))
            self.assertEqual(session['modelRun']['model'], 'served/model')
            scored = server.grade_interview(session['sessionId'], {'answers': [{'questionId': 'F0', 'text': '12 seconds'}]})
            self.assertEqual((scored['surfaced'], scored['asked'], scored['score']), (1, 5, .2))
            self.assertEqual(scored['details'][0]['citation']['url'], ITEM['citation'])
            fetch.assert_called_once_with('example', 'public', pinned_commit=COMMIT, lens='general')
            self.assertEqual(session['provider'], 'nebius')

    def test_changed_evidence_refuses_all_scores(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})), \
             patch.object(server, 'fetch_sources', return_value=(COMMIT, {'app/config.py': 'TIMEOUT = 13\n'}, False)):
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'questionCount': 5})
            with self.assertRaises(GateError):
                server.grade_interview(session['sessionId'], {'answers': []})

    def test_invalid_lens_and_answer_id_rejected(self):
        with self.assertRaises(ValueError):
            server.start_interview({'repoUrl': REPO, 'lens': 'database', 'questionCount': 5})
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})):
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'questionCount': 5})
        with self.assertRaises(ValueError):
            server.grade_interview(session['sessionId'], {'answers': [{'questionId': 'other', 'text': '12'}]})

    def test_provider_can_be_switched_per_request(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})) as run:
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'provider': 'fireworks', 'questionCount': 5})
        run.assert_called_once_with(REPO, 'general', 'fireworks')
        self.assertEqual(session['provider'], 'fireworks')

    def test_provider_alias_nexus_maps_to_fireworks(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})) as run:
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'provider': 'nexus', 'questionCount': 5})
        run.assert_called_once_with(REPO, 'general', 'fireworks')
        self.assertEqual(session['provider'], 'fireworks')

    def test_invalid_provider_rejected(self):
        with self.assertRaises(ValueError):
            server.start_interview({'repoUrl': REPO, 'lens': 'general', 'provider': 'openai', 'questionCount': 5})

    def test_system_design_lens_hides_fact_values_and_excludes_reflection_from_score(self):
        questions = []
        for i in range(5):
            item = {**ITEM, 'id': f'F{i}', 'kind': 'reflection' if i == 4 else 'fact'}
            questions.append(item)
        result = {**RESULT, 'lens': 'system-design', 'questions': questions}
        source = ''.join(f'TIMEOUT = 12\n' for _ in range(5))
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': source})) as run, \
             patch.object(server, 'fetch_sources', return_value=(COMMIT, {'app/config.py': source}, False)) as fetch:
            session = server.start_interview({'repoUrl': REPO, 'lens': 'system-design', 'provider': 'nebius', 'questionCount': 5})
            self.assertNotIn('"value"', json.dumps(session))
            self.assertEqual([q['kind'] for q in session['questions']], ['fact'] * 4 + ['reflection'])
            scored = server.grade_interview(session['sessionId'], {'answers': [
                {'questionId': f'F{i}', 'text': '12'} for i in range(4)
            ]})
            self.assertEqual((scored['surfaced'], scored['asked'], scored['score']), (4, 4, 1))
            run.assert_called_once_with(REPO, 'system-design', 'nebius')
            fetch.assert_called_once_with('example', 'public', pinned_commit=COMMIT, lens='system-design')

    def test_http_start_hides_fact_value(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        try:
            payload = json.dumps({'repoUrl': REPO, 'lens': 'general', 'questionCount': 5}).encode()
            request = Request(f'http://127.0.0.1:{httpd.server_port}/api/interviews',
                              data=payload, headers={'Content-Type': 'application/json'})
            with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})):
                with urlopen(request) as response:
                    body = response.read().decode()
            self.assertNotIn('"value"', body)
            self.assertEqual(len(json.loads(body)['questions']), 5)
        finally:
            httpd.shutdown()
            httpd.server_close()
            worker.join(timeout=1)

    def test_snapshot_files_and_file_content_are_scoped_to_session(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})):
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'questionCount': 5})
        listing = server.list_files(session['sessionId'])
        self.assertEqual(listing['files'], [{'path': 'app/config.py', 'lines': 1, 'citedLines': [1]}])
        content = server.read_file(session['sessionId'], 'app/config.py')
        self.assertEqual(content['content'], SOURCE)
        self.assertEqual(content['citedLines'], [1])
        with self.assertRaises(ValueError):
            server.read_file(session['sessionId'], '../.env')
        with self.assertRaises(LookupError):
            server.list_files('missing-session')

    def test_sandbox_runs_pinned_check_for_session(self):
        result = {**RESULT, 'questions': [{**ITEM, 'id': f'F{i}'} for i in range(5)]}
        fake = {'ran': True, 'command': 'python3 -m unittest', 'exitCode': 0, 'durationSeconds': 1.0}
        with patch.object(server, 'run_with_evidence', return_value=(result, {'app/config.py': SOURCE})):
            session = server.start_interview({'repoUrl': REPO, 'lens': 'general', 'questionCount': 5})
        with patch.object(server.luxor_sandbox, 'run_pinned_check', return_value=fake) as sandbox:
            self.assertEqual(server.run_sandbox(session['sessionId']), fake)
        sandbox.assert_called_once_with('example', 'public', COMMIT, {})


if __name__ == '__main__':
    unittest.main()

import os
import sys
import types
import unittest
from unittest.mock import patch

import luxor_sandbox


class LuxorSandboxTests(unittest.TestCase):
    def test_configured_requires_lx_or_tk_prefix(self):
        for key, expected in (('lx_abc', True), ('tk_abc', True), ('', False), ('bad', False)):
            with self.subTest(key=key), patch.dict(os.environ, {'LUXOR_API_KEY': key}):
                self.assertIs(luxor_sandbox.configured(), expected)

    def test_test_command_prefers_tests_dir(self):
        self.assertEqual(luxor_sandbox.test_command({'tests/test_a.py': ''}),
                         'python3 -m unittest discover -s tests -q')
        self.assertEqual(luxor_sandbox.test_command({'app.py': ''}), 'python3 -m compileall -q .')
        self.assertEqual(luxor_sandbox.test_command({'codex-rs/core/src/lib.rs': ''}), 'cargo test --quiet')
        self.assertEqual(luxor_sandbox.test_command({'src/index.ts': ''}), 'npm test --if-present')
        self.assertEqual(luxor_sandbox.test_command({'cmd/main.go': ''}), 'go test ./...')

    def test_build_script_pins_commit_and_bounds_archive(self):
        script = luxor_sandbox.build_script('owner', 'repo', 'a' * 40, 'python3 -m compileall -q .')
        self.assertIn(f'https://codeload.github.com/owner/repo/tar.gz/{"a" * 40}', script)
        self.assertIn('--max-filesize 5000000', script)
        self.assertIn('timeout 25 python3 -m compileall -q .', script)

    def test_run_without_key_does_not_create_sandbox(self):
        with patch.dict(os.environ, {'LUXOR_API_KEY': ''}):
            result = luxor_sandbox.run_pinned_check('o', 'r', 'a' * 40, {'app.py': ''})
        self.assertFalse(result['ran'])
        self.assertIn('LUXOR_API_KEY', result['reason'])

    def test_run_with_fake_sdk_returns_evidence_and_terminates(self):
        calls = {}

        class FakeSession:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                calls['closed'] = True
                return False

            def exec(self, *args, **kwargs):
                calls['args'] = args
                calls['kwargs'] = kwargs
                return types.SimpleNamespace(exit_code=0, stdout_text='OK', stderr_text='')

        class FakeSandbox:
            @staticmethod
            def create(**kwargs):
                calls['create'] = kwargs
                return FakeSession()

        fake = types.ModuleType('luxor_ai')
        fake.Sandbox = FakeSandbox
        fake.CommandTimeoutError = type('CommandTimeoutError', (Exception,), {})
        with patch.dict(os.environ, {'LUXOR_API_KEY': 'lx_test'}), \
             patch.dict(sys.modules, {'luxor_ai': fake}):
            result = luxor_sandbox.run_pinned_check('owner', 'repo', 'a' * 40, {'tests/test_a.py': ''})
        self.assertTrue(result['ran'])
        self.assertEqual(result['exitCode'], 0)
        self.assertTrue(calls['closed'])
        self.assertIn('codeload.github.com/owner/repo/tar.gz/' + 'a' * 40, calls['args'][2])
        passed = str(calls['args']) + str(calls['kwargs']) + str(calls['create'])
        self.assertNotIn('LUXOR_API_KEY', passed)
        self.assertNotIn('lx_test', passed)

    def test_timeout_is_reported(self):
        class Timeout(Exception):
            pass

        class FakeSandbox:
            @staticmethod
            def create(**kwargs):
                class Session:
                    def __enter__(self):
                        return self

                    def __exit__(self, *exc):
                        return False

                    def exec(self, *args, **kwargs):
                        raise Timeout()

                return Session()

        fake = types.ModuleType('luxor_ai')
        fake.Sandbox = FakeSandbox
        fake.CommandTimeoutError = Timeout
        with patch.dict(os.environ, {'LUXOR_API_KEY': 'lx_test'}), \
             patch.dict(sys.modules, {'luxor_ai': fake}):
            result = luxor_sandbox.run_pinned_check('owner', 'repo', 'a' * 40, {'app.py': ''})
        self.assertTrue(result['ran'])
        self.assertTrue(result['timedOut'])
        self.assertIn('timed out', luxor_sandbox.format_result(result))

    def test_format_result(self):
        text = luxor_sandbox.format_result({
            'ran': True, 'command': 'python3 -m compileall -q .', 'commit': 'a' * 40,
            'exitCode': 1, 'durationSeconds': 2.5, 'stdout': '', 'stderr': 'SyntaxError',
        })
        self.assertIn('exit 1 in 2.5s', text)
        self.assertIn('SyntaxError', text)
        self.assertIn('not run', luxor_sandbox.format_result({'ran': False, 'reason': 'x'}))
        local = luxor_sandbox.format_result({
            'ran': True, 'command': 'python3 harness', 'commit': 'local',
            'exitCode': 0, 'durationSeconds': 3.0, 'stdout': 'at_3600: expired', 'stderr': '',
        })
        self.assertIn('on prototype server.py: exit 0 in 3.0s', local)

    def test_session_boundary_check_requires_key(self):
        with patch.dict(os.environ, {'LUXOR_API_KEY': ''}):
            result = luxor_sandbox.run_session_boundary_check({'server.py': 'x = 1'})
        self.assertFalse(result['ran'])
        self.assertIn('LUXOR_API_KEY', result['reason'])

    def test_files_script_uploads_compressed_files_and_harness(self):
        script = luxor_sandbox.build_files_script({'server.py': 'SESSION_TTL = 60 * 60\n'}, luxor_sandbox.SESSION_HARNESS)
        self.assertIn("os.makedirs('/tmp/proto', exist_ok=True)", script)
        self.assertIn('import server', script)
        self.assertIn('grade_interview', script)
        self.assertNotIn('SESSION_TTL = 60 * 60', script)

    def test_session_boundary_check_runs_real_harness_in_fake_sdk(self):
        calls = {}

        class FakeSession:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                calls['closed'] = True
                return False

            def exec(self, *args, **kwargs):
                calls['args'] = args
                return types.SimpleNamespace(
                    exit_code=0,
                    stdout_text='at_3600: expired -> This interview has expired.\nmissing_id: expired -> This interview has expired.',
                    stderr_text='',
                )

        class FakeSandbox:
            @staticmethod
            def create(**kwargs):
                return FakeSession()

        fake = types.ModuleType('luxor_ai')
        fake.Sandbox = FakeSandbox
        fake.CommandTimeoutError = type('CommandTimeoutError', (Exception,), {})
        with patch.dict(os.environ, {'LUXOR_API_KEY': 'lx_test'}), \
             patch.dict(sys.modules, {'luxor_ai': fake}):
            result = luxor_sandbox.run_session_boundary_check({'server.py': 'x = 1', 'grill.py': 'y = 2'})
        self.assertTrue(result['ran'])
        self.assertEqual(result['commit'], 'local')
        self.assertTrue(calls['closed'])
        self.assertIn('grade_interview', calls['args'][2])
        self.assertIn('on prototype server.py', luxor_sandbox.format_result(result))


if __name__ == '__main__':
    unittest.main()

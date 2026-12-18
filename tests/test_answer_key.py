import unittest

from answer_key import eviction_branch, server_branches, session_expiry_branch
from grill import GateError

SOURCE = (
    "SESSION_TTL = 60 * 60\n"
    "MAX_SESSIONS = 100\n"
    "if now - session.created >= SESSION_TTL:\n"
    "    del _sessions[key]\n"
    "if len(_sessions) >= MAX_SESSIONS:\n"
    "    del _sessions[next(iter(_sessions))]\n"
    "if session is None or monotonic() - session.created >= SESSION_TTL:\n"
    "    raise LookupError('expired')\n"
)


class AnswerKeyTests(unittest.TestCase):
    def test_session_branch_verifies_lines(self):
        branch = session_expiry_branch(SOURCE)
        self.assertFalse(branch.predict.expected)
        self.assertTrue(branch.retry.expected)
        self.assertFalse(branch.transfer.expected)
        self.assertIn("server.py:7", branch.predict.evidence)
        self.assertEqual(len(branch.reflections), 2)

    def test_eviction_branch_verifies_lines(self):
        branch = eviction_branch(SOURCE)
        self.assertTrue(branch.predict.expected)
        self.assertTrue(branch.retry.expected)
        self.assertFalse(branch.transfer.expected)
        self.assertIn("server.py:5", branch.predict.evidence)
        self.assertIn("server.py:6", branch.predict.evidence)
        self.assertIn("server.py:7", branch.transfer.evidence)
        self.assertIn("server.py:2", branch.debrief)

    def test_changed_branch_refuses_to_cite(self):
        with self.assertRaisesRegex(GateError, "evict"):
            eviction_branch(SOURCE.replace("if len(_sessions) >= MAX_SESSIONS:", "if len(_sessions) > MAX_SESSIONS:"))
        with self.assertRaises(GateError):
            session_expiry_branch(SOURCE.replace(">= SESSION_TTL", "> SESSION_TTL"))

    def test_server_branches_contains_both(self):
        self.assertEqual(set(server_branches(SOURCE)), {"session", "evict"})


if __name__ == '__main__':
    unittest.main()

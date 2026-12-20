"""Cards must reflect actual coach state and actual execution outcomes."""

import json
import unittest

from agent_router import AgentRouter
from coach import CoachStore
from card_coach import CardCoachStore
from fetch_interview import CardReply


SOURCE = (
    "SESSION_TTL = 60 * 60\n"
    "if now - session.created >= SESSION_TTL:\n"
    "    del sessions[key]\n"
    "if session is None or monotonic() - session.created >= SESSION_TTL:\n"
    "    raise LookupError('expired')\n"
)
RESULT = {
    "ran": True, "exitCode": 0, "durationSeconds": 1.08,
    "command": "python3 harness on real server.py", "commit": "local",
    "stdout": "at_3600: expired -> This interview has expired.\nmissing_id: expired -> This interview has expired.",
    "stderr": "",
}


def payload(reply, index=0):
    return json.loads(reply.cards[index]["card_payload"])


def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)


class CoachPresentationTests(unittest.TestCase):
    def store(self, result=None):
        return CoachStore(
            cards=True, phrase_fn=None, source_reader=lambda: SOURCE,
            sandbox_fn=lambda files: RESULT if result is None else result,
        )

    def test_first_card_separates_question_from_verified_source_without_answer(self):
        reply = self.store().start("builder")
        self.assertIsInstance(reply, CardReply)
        root = payload(reply)["root"]
        self.assertEqual(root["title"], "Predict the boundary")
        sections = {node["title"]: node for node in walk(root) if node["type"] == "section"}
        self.assertIn("The situation", sections)
        self.assertIn("Your prediction", sections)
        self.assertIn("Verified source", sections)
        self.assertIn("server.py:4", json.dumps(sections["Verified source"]))
        question = json.dumps(sections["Your prediction"])
        self.assertIn("Does grading begin?", question)
        self.assertNotIn("expired", question.lower())
        self.assertIn("not your repository", json.dumps(root))
        self.assertNotIn("3,600", reply.text)  # No duplicated full message above the card.

    def test_sandbox_keeps_session_and_shows_only_reported_cases(self):
        store = self.store()
        store.start("builder")
        reply = store.handle("builder", "sandbox")
        root = payload(reply)["root"]
        self.assertEqual(root["title"], "Luxor boundary check")
        serialized = json.dumps(root)
        self.assertIn("At exactly 3,600 seconds", serialized)
        self.assertIn("Missing session ID", serialized)
        self.assertIn("1.08", serialized)
        self.assertIn("expired ->", serialized)
        self.assertTrue(store.has_session("builder"))
        self.assertEqual(payload(store.handle("builder", "no"))["root"]["title"], "Try a fresh case")

    def test_zero_exit_without_case_output_does_not_invent_successful_predictions(self):
        store = self.store({**RESULT, "stdout": ""})
        store.start("builder")
        serialized = json.dumps(payload(store.handle("builder", "sandbox")))
        self.assertIn("Run completed", serialized)
        self.assertIn("No boundary-case outcomes were reported", serialized)
        self.assertNotIn("expired ->", serialized)
        self.assertNotIn("Missing session ID", serialized)

    def test_failed_and_unavailable_runs_never_render_a_success_badge(self):
        for result in ({"ran": False, "reason": "Service unavailable"},
                       {**RESULT, "exitCode": 1, "stdout": "", "stderr": "ImportError"},
                       {**RESULT, "exitCode": None, "timedOut": True, "stdout": ""}):
            with self.subTest(result=result):
                store = self.store(result)
                store.start("builder")
                serialized = json.dumps(payload(store.handle("builder", "sandbox")))
                self.assertNotIn('"variant": "success"', serialized)
                self.assertNotIn("expired ->", serialized)

    def test_wrong_prediction_returns_execution_evidence_and_retry_then_debrief(self):
        store = self.store()
        store.start("builder")
        reply = store.handle("builder", "yes")
        self.assertEqual(len(reply.cards), 2)
        self.assertEqual(payload(reply, 0)["root"]["title"], "Look at the comparison")
        self.assertEqual(payload(reply, 1)["root"]["title"], "Luxor boundary check")
        self.assertIn("Not quite", reply.text)
        self.assertIn("below the question", reply.text)
        fresh = store.handle("builder", "yes")
        self.assertEqual(payload(fresh)["root"]["title"], "Try a fresh case")
        self.assertIn("Correct. Now try a fresh case below.", fresh.text)
        store.handle("builder", "no")
        store.handle("builder", "check the lookup first")
        recap = payload(store.handle("builder", "the server owns expiry"))
        self.assertIn("corrected with hint", json.dumps(recap))
        self.assertIn("remain ungraded", json.dumps(recap))
        self.assertFalse(store.has_session("builder"))

    def test_welcome_buttons_contain_complete_requests_without_visible_url_previews(self):
        router = AgentRouter(coach=self.store())
        reply = router.handle("builder", "@grillmycode hello")
        root = payload(reply)["root"]
        nodes = list(walk(root))
        actions = [node["action"]["selection"]["action"] for node in nodes if node["type"] == "button"]
        self.assertIn("Interview https://github.com/pramodh-bn/conversation-sparring", actions)
        self.assertIn("coach", actions)
        self.assertIn("coach evict", actions)
        visible = " ".join(node.get("value", "") + node.get("label", "") for node in nodes)
        self.assertNotIn("https://", visible)
        self.assertIn("Interview YOUR_PUBLIC_GITHUB_REPO_URL", visible)
        # The selection is exactly what fetch_agent passes back to the router.
        self.assertEqual(payload(router.handle("builder", "coach"))["root"]["title"], "Predict the boundary")

    def test_example_button_routes_to_repository_interview(self):
        class FakeInterviews:
            def __init__(self):
                self.requests = []

            def has_session(self, sender):
                return False

            def handle(self, sender, message):
                self.requests.append((sender, message))
                return "example requested"

        interviews = FakeInterviews()
        router = AgentRouter(interviews=interviews, coach=self.store())
        welcome = payload(router.handle("builder", "hello"))["root"]
        self.assertEqual(interviews.requests, [])
        action = next(node["action"]["selection"]["action"] for node in walk(welcome)
                      if node["type"] == "button" and node["primary"])
        reply = router.handle("builder", action)
        self.assertEqual(reply, "example requested")
        self.assertEqual(interviews.requests[0][1],
                         "Interview https://github.com/pramodh-bn/conversation-sparring")

    def test_eviction_coach_cards_complete_the_same_learning_flow(self):
        source = SOURCE + (
            "MAX_SESSIONS = 100\n"
            "if len(_sessions) >= MAX_SESSIONS:\n"
            "    del _sessions[next(iter(_sessions))]\n"
        )
        store = CardCoachStore(source_reader=lambda: source, cards=True)
        first = payload(store.start("builder"))["root"]
        self.assertEqual(first["title"], "Predict session eviction")
        self.assertIn("100 stored sessions", json.dumps(first))
        reply = store.handle("builder", "yes")
        self.assertEqual(payload(reply)["root"]["title"], "Try a fresh case")
        self.assertIn("Correct. Now try a fresh case below.", reply.text)
        self.assertEqual(payload(store.handle("builder", "no"))["root"]["title"], "Defend the design")
        store.handle("builder", "the oldest inserted session")
        recap = payload(store.handle("builder", "allow new interviews"))
        self.assertIn("ungraded", json.dumps(recap))
        self.assertFalse(store.has_session("builder"))

    def test_menu_and_starter_buttons_work_during_an_existing_coach_session(self):
        router = AgentRouter(coach=self.store())
        router.handle("builder", "coach")
        menu = payload(router.handle("builder", "examples"))["root"]
        self.assertEqual(menu["title"], "Know what your code actually does")
        self.assertTrue(router.coach.has_session("builder"))
        switched = payload(router.handle("builder", "coach evict"))["root"]
        self.assertEqual(switched["title"], "Predict session eviction")
        self.assertFalse(router.coach.has_session("builder"))
        restarted = payload(router.handle("builder", "coach"))["root"]
        self.assertEqual(restarted["title"], "Predict the boundary")
        self.assertFalse(router.card_coach.has_session("builder"))


if __name__ == "__main__":
    unittest.main()

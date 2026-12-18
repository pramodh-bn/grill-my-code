import unittest

from card_coach import CardCoachStore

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


class CardCoachTests(unittest.TestCase):
    def setUp(self):
        self.store = CardCoachStore(source_reader=lambda: SOURCE)

    def test_wrong_prediction_hint_then_retry_transfer_reflections_debrief(self):
        first = self.store.start("s")
        self.assertIn("Demo coach (dogfooding)", first)
        self.assertIn("100 stored sessions", first)
        self.assertIn("server.py:5", first)
        hint = self.store.handle("s", "No, nothing is evicted")
        self.assertIn("When the count equals MAX_SESSIONS", hint)
        corrected = self.store.handle("s", "yes, equality triggers")
        self.assertIn("Corrected.", corrected)
        self.assertIn("evicted user tries to grade", corrected)
        transfer = self.store.handle("s", "no, grading fails")
        self.assertIn("Correct:", transfer)
        self.assertIn("Reflection:", transfer)
        second_reflection = self.store.handle("s", "the oldest one")
        self.assertIn("Why evict the oldest session", second_reflection)
        debrief = self.store.handle("s", "because rejecting new users is worse")
        self.assertIn("initial prediction corrected with hint", debrief)
        self.assertIn("equality retry correct", debrief)
        self.assertIn("transfer correct", debrief)
        self.assertFalse(self.store.has_session("s"))

    def test_correct_prediction_skips_hint(self):
        self.store.start("s")
        transfer = self.store.handle("s", "Yes, the oldest is evicted")
        self.assertIn("evicted user tries to grade", transfer)
        self.assertNotIn("When the count equals", transfer)

    def test_unclear_prediction_asks_yes_or_no(self):
        self.store.start("s")
        reply = self.store.handle("s", "maybe")
        self.assertIn("Unclear answer", reply)
        self.assertIn("At exactly 100 stored sessions", reply)

    def test_mention_prefix_is_stripped(self):
        self.store.start("s")
        reply = self.store.handle("s", "@grillmycode yes")
        self.assertIn("evicted user tries to grade", reply)

    def test_repeated_unclear_answers_move_on_instead_of_looping(self):
        self.store.start("s")
        self.assertIn("Unclear answer", self.store.handle("s", "maybe"))
        moved = self.store.handle("s", "hmm")
        self.assertIn("Moving on.", moved)
        self.assertIn("evicted user tries to grade", moved)


if __name__ == '__main__':
    unittest.main()

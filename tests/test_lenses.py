import unittest
from unittest.mock import patch

from grill import (Fact, GateError, Question, file_priority, find_candidates, question_prompt,
                   run_with_evidence, score_answers)


LENS_SOURCES = {
    "server/config.py": "MAX_RETRIES = 3\n",
    "ui/input.tsx": "const debounceMs = 250;\n",
    "auth/session.py": "TOKEN_TTL = 3600\n",
    "misc/colors.py": "DEFAULT_COLOR = 'blue'\n",
}


class LensSelectionTests(unittest.TestCase):
    def test_lens_filters_candidate_facts_by_relevance(self):
        backend = find_candidates(LENS_SOURCES, lens="backend")
        frontend = find_candidates(LENS_SOURCES, lens="frontend")
        security = find_candidates(LENS_SOURCES, lens="security")

        self.assertIn("server/config.py", {fact.path for fact in backend})
        self.assertIn("auth/session.py", {fact.path for fact in backend})
        self.assertNotIn("misc/colors.py", {fact.path for fact in backend})

        self.assertEqual({fact.path for fact in frontend}, {"ui/input.tsx"})
        self.assertEqual({fact.path for fact in security}, {"auth/session.py"})

        general = find_candidates(LENS_SOURCES, lens="general")
        self.assertIn("misc/colors.py", {fact.path for fact in general})

    def test_file_priority_prefers_lens_relevant_files(self):
        component = {"path": "ui/input.tsx", "type": "blob", "size": 100}
        server = {"path": "server/config.py", "type": "blob", "size": 100}
        self.assertLess(file_priority(component, "frontend")[1], file_priority(server, "frontend")[1])
        self.assertLess(file_priority(server, "backend")[1], file_priority(component, "backend")[1])

    def test_invalid_lens_fails_closed(self):
        with self.assertRaisesRegex(GateError, "Select general, backend"):
            find_candidates(LENS_SOURCES, lens="database")

    def test_security_lens_mines_secret_env_names_and_http_boundaries(self):
        sources = {
            "app/server.py": (
                'raise HTTPException(status_code=404, detail="unknown session")\n'
                'raise HTTPException(status_code=422, detail="text must not be empty")\n'
                'role="img"\n'
            ),
            "app/client.py": (
                'key = os.environ.get("API_KEY", "")\n'
                'other = os.environ.get("API_KEY")\n'
                'max_retries=0\n'
            ),
        }
        facts = find_candidates(sources, lens="security")
        values = [fact.value for fact in facts]
        self.assertIn('"API_KEY"', values)
        self.assertIn("404", values)
        self.assertIn("422", values)
        self.assertEqual(values.count('"API_KEY"'), 1)
        self.assertNotIn('"img"', values)
        self.assertNotIn("0", values)


class LensPromptTests(unittest.TestCase):
    def test_security_prompt_never_asks_for_vulnerability_inference(self):
        fact = Fact("F1", "auth/session.py", 1, "3600", "TOKEN_TTL = 3600", "named setting")
        prompt = question_prompt([fact], lens="security")
        self.assertIn("verified controls only", prompt)
        self.assertIn("Never infer or label a vulnerability", prompt)

    def test_system_design_prompt_requests_four_facts_and_one_reflection(self):
        fact = Fact("F1", "core/pipeline.py", 1, "10", "PIPELINE_LIMIT = 10", "named setting")
        prompt = question_prompt([fact], lens="system-design")
        self.assertIn("exactly four items", prompt)
        self.assertIn("exactly one item", prompt)
        self.assertIn("never scored", prompt)


class LensPipelineTests(unittest.TestCase):
    def _sources(self, prefix):
        return {"core/config.py": "\n".join(f"{prefix}_{i} = {i}" for i in range(1, 6))}

    def _proposals(self, reflection=False):
        items = [{"id": f"F{i}", "question": f"What is {i}?"} for i in range(1, 6)]
        if reflection:
            items[-1]["kind"] = "reflection"
            items[-1]["question"] = "How does this limit affect the design?"
        return items

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "fireworks"})
    @patch("grill.ask_fireworks")
    @patch("grill.fetch_sources")
    def test_backend_lens_uses_relevant_facts_and_prompt(self, fetch, fireworks):
        sources = self._sources("MAX_RETRIES")
        fetch.return_value = ("a" * 40, sources, False)
        fireworks.return_value = self._proposals()
        result, _ = run_with_evidence("https://github.com/example/project", lens="backend")

        self.assertEqual(result["lens"], "backend")
        self.assertEqual(len(result["questions"]), 5)
        self.assertTrue(all(item["kind"] == "fact" for item in result["questions"]))
        fetch.assert_called_once_with("example", "project", prefix="", lens="backend")
        fireworks.assert_called_once_with(fireworks.call_args.args[0], "backend")

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "fireworks"})
    @patch("grill.ask_fireworks")
    @patch("grill.fetch_sources")
    def test_system_design_lens_returns_four_scored_questions_and_one_reflection(self, fetch, fireworks):
        sources = self._sources("PIPELINE_LIMIT")
        fetch.return_value = ("a" * 40, sources, False)
        fireworks.return_value = self._proposals(reflection=True)
        result, _ = run_with_evidence("https://github.com/example/project", lens="system-design")

        kinds = [item["kind"] for item in result["questions"]]
        self.assertEqual(kinds.count("fact"), 4)
        self.assertEqual(kinds.count("reflection"), 1)

        questions = []
        for item in result["questions"]:
            source_line = sources[item["path"]].splitlines()[item["line"] - 1]
            fact = Fact(item["id"], item["path"], item["line"], item["value"], source_line, "named setting")
            questions.append(Question(item["question"], fact, item["citation"], item["kind"]))
        graded = score_answers(questions, {f"F{i}": str(i) for i in range(1, 5)}, sources)
        self.assertEqual((graded["surfaced"], graded["asked"], graded["score"]), (4, 4, 1))

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "fireworks"})
    @patch("grill.ask_fireworks")
    @patch("grill.fetch_sources")
    def test_lens_fails_closed_when_relevant_facts_are_insufficient(self, fetch, fireworks):
        fetch.return_value = ("a" * 40, {"ui/input.tsx": "const debounceMs = 250;\n"}, False)
        with self.assertRaisesRegex(GateError, "Only 0 verified backend candidate facts"):
            run_with_evidence("https://github.com/example/project", lens="backend")
        fireworks.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch
from io import BytesIO
from urllib.error import HTTPError

from grill import (Fact, GateError, Question, ask_fireworks, ask_nebius, fetch_sources, find_candidates,
                    code_snippet, http_error_detail, interview_cli, is_code_file, normalize_provider,
                    non_code_lines, parse_question_reply, parse_repo_scope, run, score_answers,
                    select_files, verify_fact)


class FactVerifierTests(unittest.TestCase):
    def test_accepts_exact_value_on_cited_line(self):
        sources = {"app/config.py": "TIMEOUT = 12\nother = 30\n"}
        fact = Fact("F1", "app/config.py", 1, "12", "TIMEOUT = 12", "named setting")
        self.assertTrue(verify_fact(fact, sources))

    def test_rejects_wrong_line_stale_source_and_partial_number(self):
        sources = {"app/config.py": "TIMEOUT = 12\nother = 30\n"}
        for line, value, source in [(2, "12", "other = 30"), (1, "12", "TIMEOUT = 13"), (1, "2", "TIMEOUT = 12")]:
            with self.subTest(line=line, value=value, source=source):
                self.assertFalse(verify_fact(Fact("F1", "app/config.py", line, value, source, "named setting"), sources))

    def test_finds_default_and_named_setting(self):
        sources = {"config.py": "timeout = 8\ncount = payload.get('retries', 3)\n"}
        facts = find_candidates(sources)
        self.assertEqual([(f.line, f.value) for f in facts], [(1, "8"), (2, "3")])

    def test_code_snippet_clamps_bounds_and_truncates_long_lines(self):
        source = "\n".join(f"line {i}" for i in range(1, 7)) + "\n"
        self.assertEqual(code_snippet(source, 1), [(1, "line 1"), (2, "line 2"), (3, "line 3")])
        self.assertEqual(code_snippet(source, 6), [(4, "line 4"), (5, "line 5"), (6, "line 6")])
        self.assertEqual(code_snippet(source, 3, context=1), [(2, "line 2"), (3, "line 3"), (4, "line 4")])
        self.assertEqual(code_snippet(source, 0), [])
        self.assertEqual(code_snippet(source, 7), [])
        long_line = "x" * 200
        self.assertEqual(code_snippet(long_line, 1), [(1, "x" * 119 + "…")])


    def test_finds_min_and_max_named_settings(self):
        facts = find_candidates({"graph.py": "MIN_MEANING_GATED_NODES = 2\n_MAX_PHRASE_WORDS = 6\n"})
        self.assertEqual([(f.line, f.value) for f in facts], [(1, "2"), (2, "6")])

    def test_ignores_docstrings_inline_comments_and_duplicate_defaults(self):
        sources = {"app/session.py": (
            '"""A gate accepts \'open\' or \'meaning\'."""\n'
            'timeout = 30 # or 90 in the old design\n'
            'count = data.get("count", 0) or 0\n'
            'count = data.get("count", 0) or 0\n'
            '"""One-line docstring: or 17"""\n'
        )}
        facts = find_candidates(sources)
        self.assertEqual([(f.line, f.value) for f in facts], [(2, "30"), (3, "0")])


class ScorerTests(unittest.TestCase):
    def setUp(self):
        self.sources = {"app/config.py": "TIMEOUT = 12\nTHRESHOLD = 0.7\n"}
        self.questions = [
            Question("What timeout applies?", Fact("F1", "app/config.py", 1, "12", "TIMEOUT = 12", "named setting"), "https://example.test/1"),
            Question("What threshold applies?", Fact("F2", "app/config.py", 2, "0.7", "THRESHOLD = 0.7", "named setting"), "https://example.test/2"),
        ]

    def test_scores_fact_count_not_model_opinion(self):
        result = score_answers(self.questions, {"F1": "It times out after 12 seconds.", "F2": "I do not know"}, self.sources)
        self.assertEqual((result["surfaced"], result["asked"], result["score"]), (1, 2, 0.5))
        self.assertEqual(result["details"][0]["citation"], "https://example.test/1")

    def test_partial_numeric_answer_does_not_score(self):
        result = score_answers(self.questions, {"F1": "112", "F2": "10.7"}, self.sources)
        self.assertEqual(result["score"], 0)

    def test_numeric_guess_lists_and_uncertainty_do_not_earn_literal_credit(self):
        sources = {"config.py": "TIMEOUT = 30.0\nMAX_RETRIES = 0\n"}
        questions = [
            Question("What timeout?", Fact("F1", "config.py", 1, "30.0", "TIMEOUT = 30.0", "named setting"), "https://example.test/1"),
            Question("How many retries?", Fact("F2", "config.py", 2, "0", "MAX_RETRIES = 0", "named setting"), "https://example.test/2"),
        ]
        for answer in ("0, 2, 6, 30", "Maybe 30 or 60", "Definitely not 30; it is 60", "I don't know whether it is 30"):
            with self.subTest(answer=answer):
                self.assertEqual(score_answers(questions, {"F1": answer, "F2": answer}, sources)["surfaced"], 0)
    def test_numeric_literals_accept_equivalent_decimal_answers(self):
        sources = {"app/client.py": "TIMEOUT = 30.0\n"}
        questions = [Question("What timeout?", Fact("F1", "app/client.py", 1, "30.0", "TIMEOUT = 30.0", "named setting"), "https://example.test/1")]
        self.assertEqual(score_answers(questions, {"F1": "30 seconds"}, sources)["score"], 1)
        self.assertEqual(score_answers(questions, {"F1": "30.00"}, sources)["score"], 1)
        for answer in ("130", "30.1", "0.30", "300", "version 1.30"):
            with self.subTest(answer=answer):
                self.assertEqual(score_answers(questions, {"F1": answer}, sources)["score"], 0)

    def test_numeric_looking_string_still_needs_exact_literal(self):
        sources = {"app/client.py": "VERSION = '30.0'\n"}
        questions = [Question("What version?", Fact("F1", "app/client.py", 1, "'30.0'", "VERSION = '30.0'", "named setting"), "https://example.test/1")]
        self.assertEqual(score_answers(questions, {"F1": "30"}, sources)["score"], 0)
        self.assertEqual(score_answers(questions, {"F1": "30.0"}, sources)["score"], 1)

    def test_unverified_fact_blocks_score(self):
        stale = dict(self.sources)
        stale["app/config.py"] = "TIMEOUT = 13\nTHRESHOLD = 0.7\n"
        with self.assertRaises(GateError):
            score_answers(self.questions, {"F1": "12"}, stale)

    def test_zero_denominator_blocks_score(self):
        with self.assertRaises(GateError):
            score_answers([], {}, self.sources)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        # Chat-shaped fixtures must run in chat mode even when a developer's
        # .env or shell exports NEBIUS_API_STYLE=responses.
        patcher = patch.dict("grill.os.environ", {"NEBIUS_API_STYLE": "chat"})
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "fireworks"})
    @patch("grill.ask_fireworks")
    @patch("grill.fetch_sources")
    def test_five_verified_questions_and_stage_times(self, fetch, fireworks):
        fetch.return_value = ("a" * 40, {"config.py": "\n".join(f"TIMEOUT_{i} = {i}" for i in range(1, 6))}, False)
        fireworks.return_value = [{"id": f"F{i}", "question": f"What happens at timeout {i}?"} for i in range(1, 6)]
        result = run("https://github.com/example/project")
        self.assertEqual(len(result["questions"]), 5)
        self.assertEqual(result["rejected_proposals"], 0)
        self.assertEqual(set(result["seconds"]), {"fetch", "scan", "model", "verify", "total"})
        self.assertTrue(all(q["citation"].endswith(f"#L{i}") for i, q in enumerate(result["questions"], 1)))

    def test_provider_aliases_normalize_to_supported_providers(self):
        self.assertEqual(normalize_provider('shipmas'), 'nebius')
        self.assertEqual(normalize_provider('nexus'), 'fireworks')
        self.assertEqual(normalize_provider('nebius'), 'nebius')
        self.assertEqual(normalize_provider('fireworks'), 'fireworks')
        with self.assertRaises(GateError):
            normalize_provider('openai')

    @patch("grill.urlopen", side_effect=HTTPError("https://api.tokenfactory.us-north1.nebius.com/v1/chat/completions", 404, "Not found", {}, BytesIO(b'{"error":{"message":"Model not found"}}')))
    def test_regional_nebius_error_is_labeled_nebius(self, urlopen):
        from grill import get_json
        with self.assertRaisesRegex(GateError, "Nebius returned HTTP 404.*Model not found"):
            get_json("https://api.tokenfactory.us-north1.nebius.com/v1/chat/completions", payload={}, key="test-key")

    @patch("grill.get_json", return_value={"choices": [{"message": {"content": "[]"}, "finish_reason": "stop"}]})
    @patch.dict("grill.os.environ", {"FIREWORKS_API_KEY": "test-key"})
    def test_model_request_disables_thinking(self, get_json):
        fact = Fact("F1", "graph.py", 1, "2", "MIN_NODES = 2", "named setting")
        self.assertEqual(ask_fireworks([fact]), [])
        self.assertEqual(get_json.call_args.kwargs["payload"]["reasoning_effort"], "none")


    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model"})
    @patch("grill.get_json")
    def test_nebius_uses_selected_model_and_real_response_usage(self, get_json):
        get_json.return_value = {"choices": [{"message": {"content": "[]"}}],
                                 "model": "served/model", "usage": {"completion_tokens": 17}}
        fact = Fact("F1", "config.py", 1, "8", "TIMEOUT = 8", "named setting")
        proposals, proof = ask_nebius([fact])
        self.assertEqual(proposals, [])
        self.assertEqual((proof["model"], proof["completionTokens"]), ("served/model", 17))
        self.assertGreaterEqual(proof["latencyMs"], 0)
        self.assertEqual(get_json.call_args.kwargs["payload"]["model"], "account/model")
        self.assertEqual(get_json.call_args.kwargs["payload"]["max_tokens"], 8192)
        self.assertEqual(get_json.call_args.kwargs["key"], "test-key")

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "deepseek-ai/DeepSeek-V4.1-Flash-1017"})
    @patch("grill.get_json", return_value={"choices": [{"message": {"content": None}, "finish_reason": "length"}]})
    def test_nebius_length_error_names_active_model_and_budget(self, get_json):
        fact = Fact("F1", "config.py", 1, "8", "TIMEOUT = 8", "named setting")
        with self.assertRaises(GateError) as raised:
            ask_nebius([fact])
        self.assertIn("deepseek-ai/DeepSeek-V4.1-Flash-1017 used its 8192-token budget", str(raised.exception))
        self.assertIn("No grade was issued", str(raised.exception))

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model"})
    @patch("grill.get_json", return_value={"choices": [{"message": {"content": "[]"}}], "model": "account/model", "usage": {"completion_tokens": 1}})
    def test_nebius_prompt_limits_candidates_and_spreads_files(self, get_json):
        facts = [Fact(f"F{i}", path, i, str(i), f"TIMEOUT = {i}", "named setting")
                 for i, path in enumerate((["a.py"] * 20) + (["b.py"] * 4) + (["c.py"] * 4), 1)]
        ask_nebius(facts)
        selected = __import__("json").loads(get_json.call_args.kwargs["payload"]["messages"][0]["content"].split("\n", 1)[1])
        self.assertEqual(len(selected), 12)
        self.assertEqual({fact["path"] for fact in selected}, {"a.py", "b.py", "c.py"})

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model", "NEBIUS_API_STYLE": "responses"})
    @patch("grill.get_json")
    def test_nebius_responses_reads_only_answer_and_proves_usage(self, get_json):
        get_json.return_value = {"status": "completed", "model": "served/model", "output": [
            {"type": "reasoning", "content": [{"type": "reasoning_text", "text": "ignore me"}]},
            {"type": "message", "content": [{"type": "output_text", "text": '[{"id":"F1","question":"Which timeout?"}]'}]}],
            "usage": {"output_tokens": 11, "output_tokens_details": {"reasoning_tokens": 5}}}
        proposals, proof = ask_nebius([Fact("F1", "code.py", 1, "5", "TIMEOUT = 5", "named setting")])
        self.assertEqual(proposals, [{"id": "F1", "question": "Which timeout?"}])
        self.assertEqual((proof["apiStyle"], proof["completionTokens"], proof["reasoningTokens"]), ("responses", 11, 5))
        self.assertEqual(get_json.call_args.args[0], "https://api.tokenfactory.nebius.com/v1/responses")
        self.assertEqual(get_json.call_args.kwargs["payload"]["max_output_tokens"], 8192)

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model", "NEBIUS_API_STYLE": "responses"})
    @patch("grill.get_json", return_value={"status": "incomplete", "output": [{"type": "message", "content": [{"type": "output_text", "text": "[]"}]}]})
    def test_nebius_responses_incomplete_cannot_grade(self, get_json):
        with self.assertRaisesRegex(GateError, "did not complete"):
            ask_nebius([])

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model", "NEBIUS_API_STYLE": "unknown"})
    def test_nebius_unknown_api_style_fails_before_request(self):
        with self.assertRaisesRegex(GateError, "NEBIUS_API_STYLE must be"):
            ask_nebius([])

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "", "NEBIUS_MODEL_ID": ""})
    def test_nebius_requires_server_credentials(self):
        with self.assertRaisesRegex(GateError, "NEBIUS_API_KEY and NEBIUS_MODEL_ID"):
            ask_nebius([])

    @patch.dict("grill.os.environ", {"NEBIUS_API_KEY": "test-key", "NEBIUS_MODEL_ID": "account/model"})
    @patch("grill.get_json", return_value={"choices": [{"message": {"content": "[]"}}]})
    def test_nebius_refuses_unproven_usage(self, get_json):
        with self.assertRaisesRegex(GateError, "no model ID or completion token usage"):
            ask_nebius([])

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "nebius"})
    @patch("grill.ask_nebius")
    @patch("grill.ask_fireworks")
    @patch("grill.fetch_sources")
    def test_nebius_path_keeps_fact_verification(self, fetch, fireworks, nebius):
        fetch.return_value = ("a" * 40, {"config.py": "\n".join(f"TIMEOUT_{i} = {i}" for i in range(1, 6))}, False)
        nebius.return_value = ([{"id": f"F{i}", "question": f"What is timeout {i}?"} for i in range(1, 6)],
                               {"provider": "Nebius Token Factory", "model": "served/model", "latencyMs": 99, "completionTokens": 17})
        result = run("https://github.com/example/project")
        self.assertEqual(len(result["questions"]), 5)
        self.assertEqual(result["model_run"]["model"], "served/model")
        fireworks.assert_not_called()

    def test_reasoning_only_reply_reports_length_instead_of_crashing(self):
        reply = {"choices": [{"message": {"content": None, "reasoning_content": "private thoughts"}, "finish_reason": "length"}]}
        with self.assertRaisesRegex(GateError, "finish_reason=length") as raised:
            parse_question_reply(reply)
        self.assertNotIn("private thoughts", str(raised.exception))

    @patch.dict("grill.os.environ", {"GRILL_MODEL_PROVIDER": "fireworks"})
    @patch("grill.ask_fireworks", side_effect=GateError("Fireworks returned no answer text."))
    @patch("grill.fetch_sources")
    def test_model_failure_preserves_stage_times(self, fetch, fireworks):
        fetch.return_value = ("a" * 40, {"config.py": "\n".join(f"TIMEOUT_{i} = {i}" for i in range(1, 6))}, False)
        with self.assertRaises(GateError) as raised:
            run("https://github.com/example/project")
        self.assertEqual(set(raised.exception.seconds), {"fetch", "scan", "model", "total"})

    @patch("grill.fetch_sources")
    @patch("grill.run_with_evidence")
    def test_terminal_interview_scores_only_after_pinned_recheck(self, run_with_evidence, fetch_sources):
        commit = "a" * 40
        source = "TIMEOUT = 12\n" * 5
        result = {"commit": commit, "seconds": {"fetch": 0.05, "scan": 0.01, "model": 0.14, "verify": 0.0, "total": 0.2}, "questions": [
            {"id": f"F{i}", "path": "config.py", "line": i, "value": "12",
             "question": "Which timeout applies?", "citation": f"https://github.com/a/b/blob/{commit}/config.py#L{i}"}
            for i in range(1, 6)]}
        run_with_evidence.return_value = (result, {"config.py": source})
        fetch_sources.return_value = (commit, {"config.py": source}, False)
        printed = []
        replies = iter(["12 seconds", "30", "", "unsure", "12 or 13"])
        def answer(prompt):
            self.assertNotIn("expected", "\n".join(printed))
            self.assertNotIn(" | ", "\n".join(printed))
            return next(replies)
        graded = interview_cli("https://github.com/a/b", input_fn=answer, output_fn=printed.append)
        self.assertEqual((graded["surfaced"], graded["asked"]), (1, 5))
        self.assertIn("Score: 1/5", "\n".join(printed))
        self.assertIn("Generation stages: fetch 0.050s, scan 0.010s, model 0.140s, verify 0.000s", "\n".join(printed))
        self.assertIn("Machine timing (excludes answering):", "\n".join(printed))
        self.assertIn("✓ 1. correct · expected 12 · config.py:1", printed)
        self.assertIn("    you answered: 12 seconds", printed)
        self.assertIn("✗ 2. incorrect · expected 12 · config.py:2", printed)
        self.assertIn("    you answered: 30", printed)
        self.assertIn("✗ 3. no answer · expected 12 · config.py:3", printed)
        self.assertIn("    you answered: (blank)", printed)
        self.assertIn("✗ 4. unclear · expected 12 · config.py:4", printed)
        self.assertIn("    you answered: unsure", printed)
        self.assertIn("✗ 5. unclear · expected 12 · config.py:5", printed)
        self.assertIn("    you answered: 12 or 13", printed)
        self.assertIn("  > 1 | TIMEOUT = 12", printed)
        self.assertIn("  > 5 | TIMEOUT = 12", printed)
        self.assertIn("    4 | TIMEOUT = 12", printed)
        fetch_sources.assert_called_once_with("a", "b", pinned_commit=commit, lens="general")

    @patch("grill.fetch_sources")
    @patch("grill.run_with_evidence")
    def test_terminal_interview_refuses_changed_evidence(self, run_with_evidence, fetch_sources):
        commit = "a" * 40
        result = {"commit": commit, "seconds": {"fetch": 0.05, "scan": 0.01, "model": 0.14, "verify": 0.0, "total": 0.2}, "questions": [
            {"id": f"F{i}", "path": "config.py", "line": 1, "value": "12",
             "question": "Which timeout applies?", "citation": f"https://github.com/a/b/blob/{commit}/config.py#L1"}
            for i in range(1, 6)]}
        run_with_evidence.return_value = (result, {"config.py": "TIMEOUT = 12\n"})
        fetch_sources.return_value = (commit, {"config.py": "TIMEOUT = 13\n"}, False)
        printed = []
        with self.assertRaisesRegex(GateError, "without verified facts"):
            interview_cli("https://github.com/a/b", input_fn=lambda _: "12", output_fn=printed.append)
        self.assertNotIn("Score:", "\n".join(printed))

    def test_provider_error_detail_redacts_key(self):
        key = "fw_secret123"
        body = b'{"error":{"message":"Account cannot use key fw_secret123 for auto"}}'
        error = HTTPError("https://api.fireworks.ai", 403, "Forbidden", {}, BytesIO(body))
        try:
            self.assertEqual(http_error_detail(error, key), " Detail: Account cannot use key [redacted] for auto")
        finally:
            error.close()


if __name__ == "__main__":
    unittest.main()


class UrlTests(unittest.TestCase):
    def test_rejects_query_and_fragment_on_repo_url(self):
        from grill import parse_repo_url
        for url in ("https://github.com/a/b?tab=readme", "https://github.com/a/b#secret"):
            with self.subTest(url=url), self.assertRaises(GateError):
                parse_repo_url(url)

    def test_repo_scope_accepts_subdirectory_tree_url(self):
        self.assertEqual(parse_repo_scope("https://github.com/openai/codex"),
                         ("openai", "codex", ""))
        self.assertEqual(parse_repo_scope("https://github.com/openai/codex/tree/main/codex-rs/core"),
                         ("openai", "codex", "codex-rs/core"))
        for url in ("https://github.com/a/b/blob/main/x.py",
                    "https://github.com/a/b/tree/main",
                    "https://github.com/a/b/tree/main/../x"):
            with self.subTest(url=url), self.assertRaises(GateError):
                parse_repo_scope(url)


class RepoSelectionTests(unittest.TestCase):
    def test_excludes_generated_vendor_and_test_files(self):
        for path in (".github/scripts/release.py", "dist/app.js", "vendor/x.go", "tests/test_a.py",
                     "src/a.min.js", "src/a.test.ts", "src/a_tests.rs", "src/a_test.go", "node_modules/x.js"):
            with self.subTest(path=path):
                self.assertFalse(is_code_file({"path": path, "type": "blob", "size": 100}))
        for path in ("codex-rs/core/src/config.rs", "app/session.py", "src/index.ts", "cmd/main.go"):
            with self.subTest(path=path):
                self.assertTrue(is_code_file({"path": path, "type": "blob", "size": 100}))

    def test_ranking_prefers_core_and_spreads_across_packages(self):
        files = [
            {"path": "scripts/tool.py", "type": "blob", "size": 100},
            {"path": "codex-rs/alpha/src/config.rs", "type": "blob", "size": 100},
            {"path": "codex-rs/alpha/src/other.rs", "type": "blob", "size": 100},
            {"path": "codex-rs/alpha/src/third.rs", "type": "blob", "size": 100},
            {"path": "codex-rs/alpha/src/fourth.rs", "type": "blob", "size": 100},
            {"path": "codex-rs/beta/src/client.rs", "type": "blob", "size": 100},
            {"path": "codex-rs/beta/src/config_fixture.rs", "type": "blob", "size": 100},
        ]
        picked = [item["path"] for item in select_files(files, limit=4)]
        self.assertEqual(picked[0], "codex-rs/alpha/src/config.rs")
        self.assertNotIn("codex-rs/alpha/src/third.rs", picked)
        self.assertIn("codex-rs/beta/src/client.rs", picked)
        self.assertNotIn("codex-rs/beta/src/config_fixture.rs", picked)
        self.assertNotIn("scripts/tool.py", picked)

    def test_single_package_repo_fills_all_slots(self):
        files = [{"path": f"app/module_{i}.py", "type": "blob", "size": 100} for i in range(6)]
        picked = select_files(files, limit=5)
        self.assertEqual(len(picked), 5)

    def test_c_style_comment_stripping(self):
        source = (
            "// whole line comment timeout = 5\n"
            "const url = \"https://example.test\";\n"
            "const timeout = 30; // trailing 99\n"
            "/* block start limit = 9\n"
            "   still comment */\n"
            "const retries = 3;\n"
        )
        excluded, comments = non_code_lines("src/client.ts", source)
        self.assertIn(1, excluded)
        self.assertIn(4, excluded)
        self.assertIn(5, excluded)
        self.assertNotIn(2, excluded)
        self.assertEqual(comments[3], source.splitlines()[2].index("//"))

    @patch("grill.urlopen")
    @patch("grill.get_json")
    def test_fetch_sources_filters_to_subdirectory(self, get_json, urlopen):
        tree = {"tree": [
            {"path": "README.md", "type": "blob", "size": 10},
            {"path": "other/a.py", "type": "blob", "size": 10},
            {"path": "sub/b.py", "type": "blob", "size": 10},
            {"path": "sub/deep/c.py", "type": "blob", "size": 10},
        ], "truncated": False}

        def fake_get(url, **kwargs):
            if url.endswith("/repos/o/r"):
                return {"default_branch": "main"}
            if "/commits/" in url:
                return {"sha": "a" * 40}
            return tree

        class Response:
            def __init__(self, data):
                self.data = data

            def read(self, n=-1):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        get_json.side_effect = fake_get
        urlopen.side_effect = lambda req, timeout=7: Response(b"value = 1\n")
        commit, sources, partial = fetch_sources("o", "r", prefix="sub")
        self.assertEqual(commit, "a" * 40)
        self.assertEqual(set(sources), {"sub/b.py", "sub/deep/c.py"})
        self.assertFalse(partial)


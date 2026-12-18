"""Stateful, Nebius-backed five-question interview used by the Fetch.ai agent.

A repository URL runs the shared grill pipeline (GitHub fetch -> model selection
-> line verification) and returns five verified questions. The next message is
graded by deterministic code against the pinned commit. A sender can also ask
for a Luxor Sandbox check of the pinned repository.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import quote
from urllib.request import Request, urlopen

import luxor_sandbox
from fetch_job import PUBLIC_REPO, repository_from_message
from grill import (
    Fact, GateError, Question, fetch_sources, parse_repo_scope, run_with_evidence, score_answers,
)

SESSION_TTL_SECONDS = 3600
MAX_SESSIONS = 500
START_HINT = (
    "Send one public GitHub repository URL to get five source-verified interview questions, such as "
    "https://github.com/pramodh-bn/conversation-sparring"
)
SANDBOX_COMMANDS = {"sandbox", "run sandbox", "run in sandbox", "run tests", "run the tests", "test", "run check"}
LINKS_COMMANDS = {"links", "sources", "citations", "source links"}
SHORTENER = "https://is.gd/create.php?format=simple&url="
_short_cache: dict[str, str] = {}


def shorten(url: str) -> str:
    """Return a short link that redirects to the GitHub blob line, or '' on failure."""
    if url in _short_cache:
        return _short_cache[url]
    try:
        request = Request(SHORTENER + quote(url, safe=""), headers={"User-Agent": "grill-me-on-my-code/0.1"})
        with urlopen(request, timeout=3) as response:
            short = response.read(200).decode("utf-8", "replace").strip()
        if short.startswith("https://is.gd/"):
            _short_cache[url] = short
            return short
    except Exception:
        pass
    return ""
MENTION = re.compile(r"(?i)(?:^|\s)@\w+\b")
LEADING_HANDLE = re.compile(r"(?i)^\s*grillmycode\b[\s,:-]*")
ANSWER_MARK = re.compile(r"(?:^|\s)([1-9])\s*[\).:\-]\s+")


def strip_mentions(text: str) -> str:
    """ASI:One includes the @handle mention in the message text; remove it."""
    text = re.sub(r"[\u200b\u200c\u200d\ufeff\u00a0\u2060]", " ", text)
    text = MENTION.sub(" ", text)
    text = LEADING_HANDLE.sub("", text)
    return text.strip().lstrip(":;,.-–— ").strip()


def parse_numbered_answers(message: str, count: int) -> dict[int, str]:
    """Map 1-based answer numbers to the text that follows each marker."""
    marks = list(ANSWER_MARK.finditer(message))
    answers: dict[int, str] = {}
    for index, mark in enumerate(marks):
        number = int(mark.group(1))
        if not 1 <= number <= count or number in answers:
            continue
        end = marks[index + 1].start() if index + 1 < len(marks) else len(message)
        answers[number] = message[mark.end():end].strip()
    return answers


@dataclass
class Session:
    url: str
    owner: str
    repo: str
    commit: str
    sources: dict[str, str]
    questions: list[Question]
    prefix: str = ""
    updated: float = field(default_factory=time.monotonic)


class InterviewStore:
    """In-memory per-sender interview state for the mailbox agent."""

    def __init__(self, *, ttl_seconds: float = SESSION_TTL_SECONDS, max_sessions: int = MAX_SESSIONS,
                 run_fn=run_with_evidence, fetch_fn=fetch_sources, sandbox_fn=None, shorten_fn=shorten):
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._run = run_fn
        self._fetch = fetch_fn
        self._sandbox = sandbox_fn or luxor_sandbox.run_pinned_check
        self._shorten = shorten_fn
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def handle(self, sender: str, message: str) -> str:
        with self._lock:
            self._prune()
            clean = strip_mentions(message)
            if PUBLIC_REPO.search(clean):
                return self._start(sender, repository_from_message(clean))
            session = self._sessions.get(sender)
            if session is None:
                return START_HINT
            session.updated = time.monotonic()
            if clean.lower().strip(" .!") in SANDBOX_COMMANDS:
                return luxor_sandbox.format_result(
                    self._sandbox(session.owner, session.repo, session.commit, session.sources)
                )
            if clean.lower().strip(" .!") in LINKS_COMMANDS:
                return self._links(session)
            return self._grade(sender, session, clean)

    def has_session(self, sender: str) -> bool:
        with self._lock:
            self._prune()
            return sender in self._sessions

    def clear(self, sender: str) -> None:
        with self._lock:
            self._sessions.pop(sender, None)

    def _prune(self) -> None:
        now = time.monotonic()
        for key in [k for k, s in self._sessions.items() if now - s.updated > self._ttl]:
            del self._sessions[key]
        while len(self._sessions) >= self._max:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].updated)
            del self._sessions[oldest]

    def _start(self, sender: str, url: str) -> str:
        result, sources = self._run(url)
        owner, repo, prefix = parse_repo_scope(url)
        questions: list[Question] = []
        for item in result["questions"]:
            source_line = sources[item["path"]].splitlines()[item["line"] - 1]
            fact = Fact(item["id"], item["path"], item["line"], item["value"], source_line, "")
            questions.append(Question(item["question"], fact, item["citation"]))
        self._sessions[sender] = Session(
            url=url, owner=owner, repo=repo, commit=result["commit"], sources=sources, questions=questions,
            prefix=prefix,
        )
        model_run = result.get("model_run") or {}
        if model_run:
            model_line = (
                f"Model: {model_run.get('provider', 'Nebius')} {model_run.get('model', result.get('model'))} "
                f"({model_run.get('latencyMs', 0) / 1000:.2f}s, "
                f"{model_run.get('completionTokens', '?')} completion tokens)."
            )
        else:
            model_line = f"Model: {result.get('model', 'unknown')}."
        scope = f"{owner}/{repo}" + (f"/{prefix}" if prefix else "")
        lines = [
            f"Grill Me on My Code checked {scope} at commit {result['commit'][:7]}.",
            f"{model_line} Five source-verified questions in {result['seconds']['total']:.2f}s.",
            "Reply with numbered answers, e.g. \"1) 30 seconds 2) ...\". Each Evidence line has a short link to the highlighted line. "
            "Send \"links\" for full GitHub links, or \"sandbox\" for a Luxor Sandbox check.",
        ]
        with ThreadPoolExecutor(max_workers=5) as pool:
            shorts = list(pool.map(self._shorten, [item["citation"] for item in result["questions"]]))
        for index, (item, short) in enumerate(zip(result["questions"], shorts), start=1):
            link = f" — {short}" if short else ""
            lines.append(f"{index}. {item['question']}\n   Evidence: {item['path']}:{item['line']}{link}")
        return "\n\n".join(lines[:3]) + "\n\n" + "\n".join(lines[3:])

    def _links(self, session: Session) -> str:
        lines = [f"Source links at commit {session.commit[:7]}:"]
        for index, question in enumerate(session.questions, start=1):
            lines.append(f"{index}. {question.fact.path}:{question.fact.line}\n{question.url}")
        return "\n\n".join(lines)

    def _grade(self, sender: str, session: Session, message: str) -> str:
        numbered = parse_numbered_answers(message, len(session.questions))
        if not numbered:
            return ("Please reply with numbered answers, e.g. \"1) 30 seconds 2) ...\", "
                    "or send \"sandbox\" to run the pinned repository check in a Luxor Sandbox.")
        answers = {session.questions[number - 1].fact.id: text for number, text in numbered.items()}
        del self._sessions[sender]
        if session.prefix:
            pinned_commit, latest_sources, _ = self._fetch(
                session.owner, session.repo, pinned_commit=session.commit, prefix=session.prefix,
            )
        else:
            pinned_commit, latest_sources, _ = self._fetch(session.owner, session.repo, pinned_commit=session.commit)
        if pinned_commit != session.commit:
            raise GateError("Pinned commit changed; cannot score.")
        graded = score_answers(session.questions, answers, latest_sources)
        lines = [
            f"Score: {graded['surfaced']}/{graded['asked']} ({graded['score']:.0%}) "
            f"for {session.owner}/{session.repo} at {session.commit[:7]}."
        ]
        for index, (question, detail) in enumerate(zip(session.questions, graded["details"]), start=1):
            state = "surfaced" if detail["surfaced"] else "missing"
            lines.append(f"{index}. {state}: expected {question.fact.value} — {question.fact.path}:{question.fact.line}")
        lines.append(
            "Grading checks literal values on pinned source lines; free-text reasoning is not graded. "
            "Send another public GitHub repository URL to start a new interview."
        )
        return lines[0] + "\n\n" + "\n".join(lines[1:-1]) + "\n\n" + lines[-1]

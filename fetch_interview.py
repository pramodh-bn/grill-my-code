"""Stateful, Nebius-backed five-question interview used by the Fetch.ai agent.

A repository URL runs the shared grill pipeline (GitHub fetch -> model selection
-> line verification) and returns five verified questions. The next message is
graded by deterministic code against the pinned commit. A sender can also ask
for a Luxor Sandbox check of the pinned repository.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

import luxor_sandbox
from fetch_job import PUBLIC_REPO, repository_from_message
from grill import (
    Fact, GateError, LENS_IDS, PROVIDER_LABELS, Question, fetch_sources, normalize_provider,
    parse_repo_scope, run_with_evidence, score_answers,
)

SESSION_TTL_SECONDS = 3600
MAX_SESSIONS = 500
START_HINT = (
    "Send one public GitHub repository URL to get five source-verified interview questions."
)
SANDBOX_COMMANDS = {"sandbox", "run sandbox", "run in sandbox", "run tests", "run the tests", "test", "run check"}
LINKS_COMMANDS = {"links", "sources", "citations", "source links"}
CODE_COMMANDS = {"code", "snippet", "snippets", "show code"}
PROOF_COMMANDS = {"proof", "about", "details", "model"}
SHORTENER = "https://is.gd/create.php?format=simple&url="
_short_cache: dict[str, str] = {}
LENS_WORDS = {
    "general": "general",
    "backend": "backend",
    "frontend": "frontend",
    "security": "security",
    "design": "system-design",
    "system-design": "system-design",
}
PROVIDER_WORDS = {
    "nebius": "nebius",
    "fireworks": "fireworks",
    "shipmas": "nebius",
    "nexus": "fireworks",
}


def interview_request_from_message(message: str) -> tuple[str, str, str | None]:
    """Extract one repository URL plus optional lens and provider prefixes."""
    clean = strip_mentions(message)
    match = PUBLIC_REPO.search(clean)
    if match is None:
        raise GateError("Send one public GitHub repository URL to get five source-verified interview questions.")
    url = repository_from_message(clean)
    prefix = clean[:match.start()].lower()
    words = re.findall(r"[a-z-]+", prefix)
    lens = next((LENS_WORDS[word] for word in reversed(words) if word in LENS_WORDS), "general")
    provider = next((PROVIDER_WORDS[word] for word in reversed(words) if word in PROVIDER_WORDS), None)
    return url, lens, provider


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


@dataclass
class CardReply:
    text: str
    cards: list[dict]


def _card_metadata(kind: str, payload: dict, card_id: str) -> dict:
    return {
        "card_protocol_version": "1",
        "requires_card_interaction": "true",
        "card_kind": kind,
        "card_payload": json.dumps(payload),
        "card_id": card_id,
    }


def questions_card(scope: str, items: list[dict], card_id: str) -> dict:
    """Use the protocol's form submission contract to collect answer values."""
    fields: list[dict] = []
    for index, item in enumerate(items, start=1):
        reflection = " (reflection, not scored)" if item.get("kind") == "reflection" else ""
        fields.append({
            "name": f"q{index}", "kind": "text",
            "label": f"{index}. {item['question']}{reflection}\n{item['path']}:{item['line']}",
            "required": False, "placeholder": "Your answer, or leave blank if unsure",
        })
    payload = {
        "title": f"5 questions on {scope}", "fields": fields,
        "submit_cta": {"label": "Grade answers", "primary": True, "selection": {"action": "grade"}},
    }
    return _card_metadata("form", payload, card_id)


def card_selection_text(selection: dict, fallback: str = "") -> str:
    """Normalize submitted fields; a bare Grade action must never invent answers."""
    answers = []
    for index in range(1, 6):
        if f"q{index}" in selection:
            value = str(selection[f"q{index}"] or "").strip()
            # Explicitly blank form answers remain unanswered; keep every marker parseable.
            answers.append(f"{index}) {value or 'I do not know'}")
    if answers:
        return "\n".join(answers)
    if parse_numbered_answers(fallback, 5):
        return fallback
    action = selection.get("action")
    return action if isinstance(action, str) else fallback


def result_card(scope: str, rows: list[dict], card_id: str) -> dict:
    """Build a CustomCard showing the score and one ✓/✗ row per question."""
    children: list[dict] = []
    for index, row in enumerate(rows, start=1):
        mark = "✓" if row["surfaced"] else "✗"
        children.append({"type": "text", "value": f"{index}. {mark} {row['question']}", "style": "body"})
        children.append({
            "type": "text", "style": "muted",
            "value": f"Expected {row['value']} · {row['path']}:{row['line']}",
        })
        if row.get("code"):
            children.append({"type": "text", "style": "muted", "value": row["code"]})
    children.append({"type": "divider"})
    children.append({
        "type": "text", "style": "muted",
        "value": "Send another public repo URL to start a new interview.",
    })
    surfaced = sum(1 for row in rows if row["surfaced"])
    payload = {"root": {
        "type": "section",
        "title": f"Score: {surfaced}/{len(rows)} ({surfaced / len(rows):.0%}) on {scope}",
        "children": children,
    }}
    return _card_metadata("custom", payload, card_id)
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
    model_run: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    lens: str = "general"
    provider: str = "nebius"
    updated: float = field(default_factory=time.monotonic)


class InterviewStore:
    """In-memory per-sender interview state for the mailbox agent."""

    def __init__(self, *, ttl_seconds: float = SESSION_TTL_SECONDS, max_sessions: int = MAX_SESSIONS,
                 run_fn=run_with_evidence, fetch_fn=fetch_sources, sandbox_fn=None, shorten_fn=shorten,
                 cards: bool = True, default_provider: str | None = None):
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._run = run_fn
        self._fetch = fetch_fn
        self._sandbox = sandbox_fn or luxor_sandbox.run_pinned_check
        self._shorten = shorten_fn
        self._cards = cards
        self._default_provider = normalize_provider(default_provider)
        self._providers: dict[str, str] = {}
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def set_provider(self, sender: str, provider: str | None) -> str:
        provider = normalize_provider(provider)
        with self._lock:
            self._providers[sender] = provider
        return provider

    def provider_for(self, sender: str) -> str:
        with self._lock:
            return self._providers.get(sender, self._default_provider)

    def handle(self, sender: str, message: str) -> str:
        with self._lock:
            self._prune()
            clean = strip_mentions(message)
            if PUBLIC_REPO.search(clean):
                url, lens, provider = interview_request_from_message(message)
                if provider is not None:
                    self._providers[sender] = provider
                provider = self._providers.get(sender, self._default_provider)
                return self._start(sender, url, lens, provider)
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
            if clean.lower().strip(" .!") in CODE_COMMANDS:
                return self._code(session)
            if clean.lower().strip(" .!") in PROOF_COMMANDS:
                return self._proof(session)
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
        for key in [k for k, s in self._sessions.items() if now - s.updated >= self._ttl]:
            del self._sessions[key]
        while len(self._sessions) >= self._max:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].updated)
            del self._sessions[oldest]

    def _start(self, sender: str, url: str, lens: str = "general", provider: str | None = None) -> str:
        if lens not in LENS_IDS:
            raise GateError("Select general, backend, frontend, security, or system-design.")
        provider = normalize_provider(provider)
        result, sources = self._run(url, lens, provider)
        owner, repo, prefix = parse_repo_scope(url)
        model_run = result.get("model_run") or {}
        questions: list[Question] = []
        for item in result["questions"]:
            source_line = sources[item["path"]].splitlines()[item["line"] - 1]
            fact = Fact(item["id"], item["path"], item["line"], item["value"], source_line, "")
            questions.append(Question(item["question"], fact, item["citation"], item.get("kind", "fact")))
        self._sessions[sender] = Session(
            url=url, owner=owner, repo=repo, commit=result["commit"], sources=sources, questions=questions,
            prefix=prefix, model_run=model_run,
            stats={"files_scanned": result.get("files_scanned"), "candidates": result.get("candidates"),
                   "partial_scan": result.get("partial_scan"), "seconds": result.get("seconds", {})},
            lens=lens, provider=provider,
        )
        scope = f"{owner}/{repo}" + (f"/{prefix}" if prefix else "")
        header = ("4 scored questions and 1 ungraded design reflection on "
                  f"{scope}.") if lens == "system-design" else f"5 questions on {scope}."
        lines = [header]
        for index, item in enumerate(result["questions"], start=1):
            lines.append(f"{index}. {item['question']}\n   {item['path']}:{item['line']}")
        footer = "Reply like \"1) 30 seconds 2) ...\". Send \"links\" for clickable sources. Commands: links · sandbox · proof."
        if self._cards:
            card = questions_card(scope, result["questions"], str(uuid4()))
            text = ('Answer in the form and press Grade answers. You can also reply "1) ... 2) ...". '
                    'Type code, links, sandbox, or proof for more detail.')
            return CardReply(text=text, cards=[card])
        return "\n\n".join(lines[:1]) + "\n\n" + "\n".join(lines[1:]) + "\n\n" + footer

    def _links(self, session: Session) -> str:
        urls = [question.url for question in session.questions]
        with ThreadPoolExecutor(max_workers=5) as pool:
            shorts = list(pool.map(self._shorten, urls))
        lines = [f"Source links at commit {session.commit[:7]}:"]
        for index, (question, short) in enumerate(zip(session.questions, shorts), start=1):
            lines.append(f"{index}. {question.fact.path}:{question.fact.line}\n{short or question.url}")
        return "\n\n".join(lines)

    def _code(self, session: Session) -> str:
        lines = [f"Cited lines at commit {session.commit[:7]}:"]
        for index, question in enumerate(session.questions, start=1):
            path, number = question.fact.path, question.fact.line
            source_lines = session.sources.get(path, "").splitlines()
            snippet = source_lines[number - 1].strip() if 0 < number <= len(source_lines) else ""
            lines.append(f"{index}. {path}:{number}\n   {snippet}")
        return "\n".join(lines)

    def _proof(self, session: Session) -> str:
        lines = [f"Proof for {session.owner}/{session.repo}"]
        lines.append(f"Provider: {PROVIDER_LABELS[session.provider]}")
        model_run = session.model_run
        if model_run:
            lines.append(f"Model: {model_run.get('provider', '')} {model_run.get('model', '')}".strip())
            latency = model_run.get("latencyMs", 0) / 1000
            style = f" · {model_run['apiStyle']}" if model_run.get("apiStyle") else ""
            lines.append(f"Latency: {latency:.2f}s · {model_run.get('completionTokens', '?')} completion tokens{style}")
        lines.append(f"Commit: {session.commit}")
        stats = session.stats
        if stats:
            total = stats.get("seconds", {}).get("total", "?")
            lines.append(f"Scan: {stats.get('files_scanned', '?')} files · {stats.get('candidates', '?')} "
                         f"candidates · {total}s total")
        return "\n".join(lines)

    def _grade(self, sender: str, session: Session, message: str) -> str:
        numbered = parse_numbered_answers(message, len(session.questions))
        if not numbered:
            if self._cards and message.lower().strip(" .!") == "grade":
                # A custom button can arrive as plain text with no field values.
                # Issue a fresh, usable form without refetching or spending model tokens.
                scope = f"{session.owner}/{session.repo}" + (f"/{session.prefix}" if session.prefix else "")
                items = [{"question": q.text, "path": q.fact.path, "line": q.fact.line, "kind": q.kind}
                         for q in session.questions]
                return CardReply(
                    text=("No answer fields reached the agent, so nothing was graded. "
                          "Try this fresh form, or reply with numbered answers."),
                    cards=[questions_card(scope, items, str(uuid4()))],
                )
            return ("Fill the answer boxes in the card and press Grade answers, "
                    "or reply with numbered answers like \"1) 30 seconds 2) ...\".")
        answers = {session.questions[number - 1].fact.id: text for number, text in numbered.items()}
        del self._sessions[sender]
        if session.prefix:
            pinned_commit, latest_sources, _ = self._fetch(
                session.owner, session.repo, pinned_commit=session.commit, prefix=session.prefix, lens=session.lens,
            )
        else:
            pinned_commit, latest_sources, _ = self._fetch(
                session.owner, session.repo, pinned_commit=session.commit, lens=session.lens,
            )
        if pinned_commit != session.commit:
            raise GateError("Pinned commit changed; cannot score.")
        graded = score_answers(session.questions, answers, latest_sources)
        fact_questions = [question for question in session.questions if question.kind == "fact"]
        if self._cards:
            rows = [
                {"question": question.text, "value": question.fact.value, "path": question.fact.path,
                 "line": question.fact.line, "surfaced": detail["surfaced"],
                 "code": (session.sources.get(question.fact.path, "").splitlines()[question.fact.line - 1].strip()
                          if 0 < question.fact.line <= len(session.sources.get(question.fact.path, "").splitlines())
                          else "")}
                for question, detail in zip(fact_questions, graded["details"])
            ]
            scope = f"{session.owner}/{session.repo}" + (f"/{session.prefix}" if session.prefix else "")
            return CardReply(text="Graded. Details below.", cards=[result_card(scope, rows, str(uuid4()))])
        lines = [f"Score: {graded['surfaced']}/{graded['asked']} ({graded['score']:.0%}) · {session.owner}/{session.repo}"]
        for index, (question, detail) in enumerate(zip(fact_questions, graded["details"]), start=1):
            if detail["surfaced"]:
                lines.append(f"{index}. ✓ {question.fact.value} — {question.fact.path}:{question.fact.line}")
            else:
                lines.append(f"{index}. ✗ expected {question.fact.value} — {question.fact.path}:{question.fact.line}")
        lines.append(
            "Send another public repo URL to start again, or \"proof\" for model and commit details."
        )
        return lines[0] + "\n\n" + "\n".join(lines[1:-1]) + "\n\n" + lines[-1]

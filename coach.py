"""Branch-prediction coach for the Fetch.ai agent.

First worked example: the session-expiry branch in this prototype's server.py.
The coach asks for a prediction, adapts the next question to the builder's
answer, then asks a fresh case without a hint and a design reflection. Nebius
phrases the prediction turns from the builder's last message and the verified
source lines; deterministic code verifies citations, classifies yes/no answers,
and owns the outcome. A Luxor Sandbox can run the real server.py boundary cases.
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic

import luxor_sandbox
from behavior_demo import read_choice
from fetch_interview import CardReply, SANDBOX_COMMANDS, strip_mentions
from coach_presentation import coach_reply
from grill import NEBIUS_API, NEBIUS_RESPONSES_API, GateError, get_json

COACH_START_COMMANDS = {"coach", "coach demo", "demo", "practice", "practice session", "session"}
COACH_TTL_SECONDS = 3600
COACH_MAX_SESSIONS = 500
PROTOTYPE_DIR = Path(__file__).resolve().parent
# server.py and everything it imports from this project.
PROTOTYPE_FILES = ("server.py", "grill.py", "limits.py", "luxor_sandbox.py")
DEMO_NOTE = (
    "Demo coach (dogfooding): this branch comes from Grill Me on My Code's own prototype server.py, not your repository. "
    "To interview your own code, send a public GitHub repository URL instead."
)


def with_reply_hint(text: str) -> str:
    if "yes or no" in text.lower():
        return text
    return text + "\n\nReply yes or no, then explain."


def collapse_repeated_question(text: str) -> str:
    """Drop a duplicated trailing question produced by the model."""
    parts = [part.strip() for part in re.split(r"(?<=\?)", text) if part.strip()]
    if len(parts) >= 2:
        previous, last = parts[-2].lower(), parts[-1].lower()
        if previous == last or previous.endswith(last):
            parts.pop()
    return " ".join(parts)


def strip_markdown(text: str) -> str:
    """ASI:One shows markdown markers literally; send plain text."""
    return text.replace("`", "").replace("**", "")


def verified_session_lines(source: str) -> dict[str, tuple[int, str]]:
    """Find and verify the exact session-expiry lines cited by the coach."""
    lines = source.splitlines()
    needles = {
        "ttl": "SESSION_TTL = 60 * 60",
        "cleanup": "if now - session.created >= SESSION_TTL:",
        "grade": "if session is None or monotonic() - session.created >= SESSION_TTL:",
    }
    found: dict[str, tuple[int, str]] = {}
    for key, needle in needles.items():
        for number, line in enumerate(lines, 1):
            if needle in line:
                found[key] = (number, line.strip())
                break
        else:
            raise GateError("The session-expiry branch changed; the coach cannot cite it.")
    return found


def ask_nebius_coach(prompt: str) -> tuple[str, dict]:
    """Phrase one coach turn with Nebius and return the proof from the response."""
    key = os.environ.get("NEBIUS_API_KEY")
    model = os.environ.get("NEBIUS_MODEL_ID")
    if not key or not model:
        raise GateError("Set NEBIUS_API_KEY and NEBIUS_MODEL_ID to use Nebius coach phrasing.")
    style = os.environ.get("NEBIUS_API_STYLE", "chat").lower()
    started = monotonic()
    if style == "responses":
        reply = get_json(NEBIUS_RESPONSES_API, payload={
            "model": model, "max_output_tokens": 2048,
            "instructions": "You are a concise code-review coach. Use only the verified source lines. Never invent behavior.",
            "input": prompt,
        }, key=key, timeout=12)
        if reply.get("status") != "completed":
            raise GateError(f"Nebius Responses did not complete (status={reply.get('status', 'unknown')}).")
        text = "".join(
            part.get("text", "") for item in reply.get("output", [])
            if isinstance(item, dict) and item.get("type") == "message"
            for part in item.get("content", [])
            if isinstance(part, dict) and part.get("type") == "output_text"
        )
        usage = reply.get("usage") if isinstance(reply.get("usage"), dict) else {}
        tokens = usage.get("output_tokens")
    elif style == "chat":
        reply = get_json(NEBIUS_API, payload={
            "model": model, "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}],
        }, key=key, timeout=12)
        choices = reply.get("choices") or []
        message = choices[0].get("message", {}) if choices and isinstance(choices[0], dict) else {}
        text = message.get("content") or ""
        usage = reply.get("usage") if isinstance(reply.get("usage"), dict) else {}
        tokens = usage.get("completion_tokens")
    else:
        raise GateError("NEBIUS_API_STYLE must be chat or responses.")
    actual = reply.get("model")
    if not isinstance(actual, str) or not actual or not isinstance(tokens, int) or isinstance(tokens, bool) or tokens <= 0:
        raise GateError("Nebius response has no model ID or completion token usage.")
    return text.strip(), {"provider": "Nebius Token Factory", "model": actual,
                          "latencyMs": round((monotonic() - started) * 1000), "completionTokens": tokens}


@dataclass
class CoachSession:
    lines: dict[str, tuple[int, str]]
    stage: str = "predict_expiry"
    initial_status: str = "unanswered"
    retry_status: str = "not asked"
    fresh_status: str = "not asked"
    unclear_attempts: int = 0
    updated: float = field(default_factory=time.monotonic)
    sandbox_result: dict | None = None


class CoachStore:
    """In-memory per-sender coach state for the mailbox agent."""

    def __init__(self, *, ttl_seconds: float = COACH_TTL_SECONDS, max_sessions: int = COACH_MAX_SESSIONS,
                 phrase_fn=ask_nebius_coach, sandbox_fn=None, source_reader=None, cards: bool = False):
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._phrase_fn = phrase_fn
        self._sandbox = sandbox_fn or luxor_sandbox.run_session_boundary_check
        self._read_source = source_reader or (lambda: (PROTOTYPE_DIR / "server.py").read_text(encoding="utf-8"))
        self._cards = cards
        self._sessions: dict[str, CoachSession] = {}
        self._lock = threading.RLock()

    def has_session(self, sender: str) -> bool:
        with self._lock:
            self._prune()
            return sender in self._sessions

    def clear(self, sender: str) -> None:
        with self._lock:
            self._sessions.pop(sender, None)

    def start(self, sender: str) -> str | CardReply:
        with self._lock:
            self._prune()
            lines = verified_session_lines(self._read_source())
            session = CoachSession(lines=lines)
            self._sessions[sender] = session
            reply, proof = self._phrase_move(session, "predict_expiry", last_message="")
            reply = with_reply_hint(reply)
            plain = (f"{DEMO_NOTE}\n\n{reply}\n\n"
                     "Send \"sandbox\" to verify the boundary cases in a real Luxor VM.")
            return coach_reply(session, plain, first=True) if self._cards else plain

    def handle(self, sender: str, message: str) -> str | CardReply:
        with self._lock:
            self._prune()
            session = self._sessions.get(sender)
            if session is None:
                return self.start(sender)
            clean = strip_mentions(message)
            session.updated = time.monotonic()
            session.sandbox_result = None
            if clean.lower().strip(" .!") in SANDBOX_COMMANDS:
                plain = self._run_sandbox(session)
                return (coach_reply(session, plain, result=session.sandbox_result, sandbox_only=True)
                        if self._cards else plain)
            if not clean:
                return "Send a short answer to continue."
            plain = self._advance(sender, session, clean)
            return (coach_reply(session, plain, result=session.sandbox_result)
                    if self._cards else plain)

    def _prune(self) -> None:
        now = time.monotonic()
        for key in [k for k, s in self._sessions.items() if now - s.updated > self._ttl]:
            del self._sessions[key]
        while len(self._sessions) >= self._max:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].updated)
            del self._sessions[oldest]

    @staticmethod
    def _evidence(session: CoachSession, key: str) -> str:
        number, text = session.lines[key]
        return f"server.py:{number} — {text}"

    def _templates(self, session: CoachSession) -> dict[str, str]:
        grade = self._evidence(session, "grade")
        return {
            "predict_expiry": (
                "Question: Your session still exists. You submit at exactly 3,600 seconds. Does grading begin?\n\n"
                f"Evidence: {grade}"
            ),
            "retry_equality": (
                f"Look at {grade}.\n\nWhat happens at equality? Does equality count as expired? "
                "Start with yes or no, then explain."
            ),
            "retry_unclear": (
                "Question: Answer yes or no: at exactly 3,600 seconds, does grading begin?\n\n"
                f"Evidence: {grade}"
            ),
            "fresh_case": (
                "Fresh case: Now the session is only ten seconds old, but its ID is missing. Does grading begin?\n\n"
                f"Evidence: {grade}"
            ),
        }

    def _phrase_move(self, session: CoachSession, move: str, last_message: str) -> tuple[str, dict | None]:
        template = self._templates(session)[move]
        if self._phrase_fn is None:
            return template, None
        ttl = self._evidence(session, "ttl")
        cleanup = self._evidence(session, "cleanup")
        grade = self._evidence(session, "grade")
        grade_ref = f"server.py:{session.lines['grade'][0]}"
        instructions = {
            "predict_expiry": "Ask whether grading begins when the session still exists and the submission arrives at exactly 3,600 seconds. End with 'Does grading begin?' and include the verified line.",
            "retry_equality": "The builder predicted wrong. Point to the comparison in the verified grade line and ask whether equality counts as expired. End with a yes/no question and include the verified line.",
            "retry_unclear": "The builder did not give a clear yes or no. Ask again whether grading begins at exactly 3,600 seconds, start with yes or no, and include the verified line.",
            "fresh_case": "The builder is ready for a fresh case without a hint. Ask whether grading begins when the session is only ten seconds old but its ID is missing. End with 'Does grading begin?' and include the verified line.",
        }[move]
        required = {
            "predict_expiry": ("grading begin", grade_ref),
            "retry_equality": ("equality", grade_ref),
            "retry_unclear": ("grading", grade_ref),
            "fresh_case": ("missing", grade_ref),
        }[move]
        prompt = (
            "You are the coach in Grill Me on My Code. Rephrase the coach turn below in 1-3 short sentences. "
            "Use only these verified lines from the prototype server.py:\n"
            f"- {ttl}\n- {cleanup}\n- {grade}\n"
            f"{instructions}\n"
            f"Include the verified grade line {grade_ref} in your message.\n"
            f"The builder's last message was: {last_message!r}\n"
            "Do not reveal the answer. Do not invent behavior. Return only the coach message."
        )
        try:
            text, proof = self._phrase_fn(prompt)
        except Exception:
            return template + "\n(Nebius phrasing unavailable; verified template used.)", None
        text = " ".join(text.split())
        text = strip_markdown(collapse_repeated_question(text))
        if not text or len(text) > 700 or any(token.lower() not in text.lower() for token in required):
            return template, None
        return text, proof

    def _advance(self, sender: str, session: CoachSession, message: str) -> str:
        choice = read_choice(message)
        if session.stage == "predict_expiry":
            if choice is None:
                session.initial_status = "unclear"
                session.stage = "retry_unclear"
                session.unclear_attempts = 1
                return with_reply_hint(self._phrase_move(session, "retry_unclear", message)[0])
            if choice is False:
                session.initial_status = "initially correct"
                session.stage = "fresh_case"
                return with_reply_hint(self._phrase_move(session, "fresh_case", message)[0])
            session.initial_status = "incorrect"
            session.stage = "retry_equality"
            reply = with_reply_hint(self._phrase_move(session, "retry_equality", message)[0])
            return reply + self._auto_sandbox(session)
        if session.stage == "retry_unclear":
            if choice is None:
                session.unclear_attempts += 1
                if session.unclear_attempts >= 2:
                    session.initial_status = "not yet corrected"
                    session.stage = "fresh_case"
                    return "Moving on. " + with_reply_hint(self._phrase_move(session, "fresh_case", message)[0])
                return with_reply_hint(self._phrase_move(session, "retry_unclear", message)[0])
            if choice is False:
                session.initial_status = "clarified after an unclear answer"
                session.stage = "fresh_case"
                return with_reply_hint(self._phrase_move(session, "fresh_case", message)[0])
            session.initial_status = "incorrect"
            session.stage = "retry_equality"
            return with_reply_hint(self._phrase_move(session, "retry_equality", message)[0])
        if session.stage == "retry_equality":
            session.retry_status = "correct" if choice is True else "unclear" if choice is None else "not yet corrected"
            session.initial_status = "corrected with hint" if choice is True else "not yet corrected"
            session.stage = "fresh_case"
            return with_reply_hint(self._phrase_move(session, "fresh_case", message)[0])
        if session.stage == "fresh_case":
            session.fresh_status = "correct" if choice is False else "unclear" if choice is None else "incorrect"
            session.stage = "check_question"
            grade = self._evidence(session, "grade")
            verdict = ("Correct" if session.fresh_status == "correct"
                       else "Unclear" if session.fresh_status == "unclear" else "Not quite")
            return (
                f"{verdict}: when the ID is missing, the session is None check is true before elapsed is compared, "
                f"so grading raises the expired error ({grade}).\n\n"
                "What would you check before predicting the result?"
            )
        if session.stage == "check_question":
            session.stage = "design"
            return (
                "Why does grading check expiry on the server at read time instead of trusting the client's timer? "
                "(Reflection, not auto-graded.)"
            )
        reply = self._debrief(session)
        session.stage = "complete"
        del self._sessions[sender]
        return reply

    def _debrief(self, session: CoachSession) -> str:
        grade = self._evidence(session, "grade")
        cleanup = self._evidence(session, "cleanup")
        retry = session.retry_status if session.retry_status != "not asked" else "not needed"
        return (
            f"Debrief: initial prediction {session.initial_status}; equality retry {retry}; "
            f"fresh case (missing ID) {session.fresh_status}.\n\n"
            f"Verified code: {grade} raises 'This interview has expired. Start a new one.' when the session is "
            f"missing or elapsed >= 3,600 seconds; {cleanup} clears expired sessions on start.\n\n"
            "Your explanations and design reflections are not auto-graded. "
            "Send \"coach\" to practice again, or a public GitHub repository URL for the five-question interview."
        )

    def _prototype_files(self) -> dict[str, str]:
        files: dict[str, str] = {}
        for name in PROTOTYPE_FILES:
            path = PROTOTYPE_DIR / name
            if path.is_file():
                files[name] = path.read_text(encoding="utf-8")
        return files

    def _auto_sandbox(self, session: CoachSession) -> str:
        """After a wrong prediction, run the real boundary cases in Luxor automatically."""
        files = self._prototype_files()
        if "server.py" not in files:
            return ""
        result = self._sandbox(files)
        session.sandbox_result = result
        if not result.get("ran"):
            return ""
        return "\n" + luxor_sandbox.format_result(result)

    def _run_sandbox(self, session: CoachSession) -> str:
        files = self._prototype_files()
        if "server.py" not in files:
            session.sandbox_result = {"ran": False, "reason": "Prototype server.py not found."}
            return "Luxor sandbox: not run (prototype server.py not found)."
        session.sandbox_result = self._sandbox(files)
        return luxor_sandbox.format_result(session.sandbox_result) + "\n\nThe coach session continues."

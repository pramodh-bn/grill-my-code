"""Card-driven branch coach built from answer_key.BranchSet.

The flow is deterministic: predict -> hint/equality retry when wrong -> fresh
transfer case -> reflections -> debrief. Code classifies yes/no answers and owns
the expected outcomes; free-text reflections stay ungraded.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from answer_key import BranchSet, server_branches
from behavior_demo import read_choice
from fetch_interview import CardReply, strip_mentions
from coach_presentation import branch_reply

CARD_TTL_SECONDS = 3600
CARD_MAX_SESSIONS = 500
PROTOTYPE_DIR = Path(__file__).resolve().parent
DEMO_NOTE = (
    "Demo coach (dogfooding): this branch comes from Grill Me on My Code's own prototype server.py, not your repository. "
    "To interview your own code, send a public GitHub repository URL instead."
)
CARD_START_COMMANDS = {"coach evict", "coach eviction", "evict", "coach 2"}


@dataclass
class CardSession:
    branch: BranchSet
    stage: str = "predict"
    reflection_index: int = 0
    initial_status: str = "unanswered"
    retry_status: str = "not asked"
    transfer_status: str = "not asked"
    unclear_attempts: int = 0
    updated: float = field(default_factory=time.monotonic)


class CardCoachStore:
    """In-memory per-sender coach driven by a verified BranchSet."""

    def __init__(self, *, ttl_seconds: float = CARD_TTL_SECONDS, max_sessions: int = CARD_MAX_SESSIONS,
                 source_reader=None, cards: bool = False):
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._read_source = source_reader or (lambda: (PROTOTYPE_DIR / "server.py").read_text(encoding="utf-8"))
        self._cards = cards
        self._sessions: dict[str, CardSession] = {}
        self._lock = threading.RLock()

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

    def start(self, sender: str, branch_key: str = "evict") -> str | CardReply:
        with self._lock:
            self._prune()
            branch = server_branches(self._read_source()).get(branch_key)
            if branch is None:
                raise KeyError(branch_key)
            session = CardSession(branch=branch)
            self._sessions[sender] = session
            card = branch.predict
            if self._cards:
                return branch_reply(session, first=True)
            return (f"{DEMO_NOTE}\n\n{branch.title}.\n\nQuestion: {card.prompt}\n\nEvidence: {card.evidence}\n\n"
                    "Reply yes or no, then explain.")

    def handle(self, sender: str, message: str) -> str | CardReply:
        with self._lock:
            self._prune()
            session = self._sessions.get(sender)
            if session is None:
                return self.start(sender)
            clean = strip_mentions(message)
            session.updated = time.monotonic()
            if not clean:
                return "Send a short answer to continue."
            plain = self._advance(sender, session, clean)
            return branch_reply(session) if self._cards else plain

    def _transfer_prompt(self, branch: BranchSet) -> str:
        card = branch.transfer
        return f"Fresh case: {card.prompt}\n\nEvidence: {card.evidence}\n\nReply yes or no, then explain."

    def _advance(self, sender: str, session: CardSession, message: str) -> str:
        branch = session.branch
        choice = read_choice(message)
        if session.stage == "predict":
            if choice is None:
                session.initial_status = "unclear"
                session.stage = "retry"
                session.unclear_attempts = 1
                return (f"Unclear answer. Answer yes or no: {branch.retry.prompt}\n\n"
                        f"Evidence: {branch.retry.evidence}")
            if choice == branch.predict.expected:
                session.initial_status = "initially correct"
                session.stage = "transfer"
                return self._transfer_prompt(branch)
            session.initial_status = "incorrect"
            session.stage = "retry"
            return f"{branch.predict.hint}\n\nEvidence: {branch.retry.evidence}"
        if session.stage == "retry":
            if choice is None:
                session.unclear_attempts += 1
                if session.unclear_attempts >= 2:
                    session.retry_status = "unclear"
                    session.initial_status = "not yet corrected"
                    session.stage = "transfer"
                    return "Moving on. " + self._transfer_prompt(branch)
                return (f"Still unclear. Answer yes or no: {branch.retry.prompt}\n\n"
                        f"Evidence: {branch.retry.evidence}")
            if choice == branch.retry.expected:
                session.retry_status = "correct"
                session.initial_status = ("clarified after an unclear answer"
                                          if session.initial_status == "unclear" else "corrected with hint")
                session.stage = "transfer"
                return "Corrected. " + self._transfer_prompt(branch)
            session.retry_status = "not yet corrected"
            session.initial_status = "not yet corrected"
            session.stage = "transfer"
            return "Still not right. " + branch.retry.hint + "\n" + self._transfer_prompt(branch)
        if session.stage == "transfer":
            session.transfer_status = ("unclear" if choice is None
                                       else "correct" if choice == branch.transfer.expected else "incorrect")
            verdict = {"correct": "Correct", "incorrect": "Not quite", "unclear": "Unclear"}[session.transfer_status]
            session.stage = "reflect"
            session.reflection_index = 0
            return f"{verdict}: {branch.transfer.hint}\n\nReflection: {branch.reflections[0]}"
        session.reflection_index += 1
        if session.reflection_index < len(branch.reflections):
            return f"Reflection: {branch.reflections[session.reflection_index]}"
        reply = self._debrief(session)
        session.stage = "complete"
        del self._sessions[sender]
        return reply

    def _debrief(self, session: CardSession) -> str:
        branch = session.branch
        retry = session.retry_status if session.retry_status != "not asked" else "not needed"
        return (
            f"Debrief: initial prediction {session.initial_status}; equality retry {retry}; "
            f"transfer {session.transfer_status}.\n\n{branch.debrief}\n\n"
            "Your explanations and reflections are not auto-graded. "
            "Send \"coach\" for the session-expiry branch, \"coach evict\" for this branch, or a public GitHub repository URL."
        )

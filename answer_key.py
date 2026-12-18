"""Answer-key branch cards for behavior-based understanding checks.

Each branch set is built from verified lines in the prototype's server.py. The
coach asks a prediction, offers a hint and equality retry when wrong, then asks a
fresh transfer case and reflection prompts. Code owns the expected answers and
the cited lines; no model opinion is used for correctness.
"""

from __future__ import annotations

from dataclasses import dataclass

from grill import GateError

SOURCE_NAME = "server.py"


@dataclass(frozen=True)
class Card:
    prompt: str
    evidence: str
    expected: bool
    hint: str


@dataclass(frozen=True)
class BranchSet:
    key: str
    title: str
    predict: Card
    retry: Card
    transfer: Card
    reflections: tuple[str, ...]
    debrief: str


def verify_lines(source: str, needles: dict[str, str]) -> dict[str, tuple[int, str]]:
    """Locate exact source lines; refuse to cite a branch whose shape changed."""
    lines = source.splitlines()
    found: dict[str, tuple[int, str]] = {}
    for key, needle in needles.items():
        for number, line in enumerate(lines, 1):
            if needle in line:
                found[key] = (number, line.strip())
                break
        else:
            raise GateError(f"The cited line for '{key}' changed; the coach cannot verify it.")
    return found


def evidence(lines: dict[str, tuple[int, str]], key: str) -> str:
    number, text = lines[key]
    return f"{SOURCE_NAME}:{number} — {text}"


def session_expiry_branch(source: str) -> BranchSet:
    lines = verify_lines(source, {
        "ttl": "SESSION_TTL = 60 * 60",
        "cleanup": "if now - session.created >= SESSION_TTL:",
        "grade": "if session is None or monotonic() - session.created >= SESSION_TTL:",
    })
    grade = evidence(lines, "grade")
    return BranchSet(
        key="session",
        title="Session expiry at grading time",
        predict=Card(
            "Your session still exists. You submit at exactly 3,600 seconds. Does grading begin?",
            grade, False,
            f"Look at {grade}. What happens at equality? Does equality count as expired? Start with yes or no, then explain.",
        ),
        retry=Card(
            "Does equality count as expired at the grading check? Start with yes or no, then explain.",
            grade, True,
            f"Inspect {grade}; the comparison uses >=, not >.",
        ),
        transfer=Card(
            "Now the session is only ten seconds old, but its ID is missing. Does grading begin?",
            grade, False,
            f"Inspect {grade}: session is None short-circuits before elapsed is compared.",
        ),
        reflections=(
            "What would you check before predicting the result?",
            "Why does grading check expiry on the server at read time instead of trusting the client's timer? (Reflection, not auto-graded.)",
        ),
        debrief=(
            f"Verified code: {grade} raises 'This interview has expired. Start a new one.' when the session is "
            f"missing or elapsed >= 3,600 seconds; {evidence(lines, 'cleanup')} clears expired sessions on start."
        ),
    )


def eviction_branch(source: str) -> BranchSet:
    lines = verify_lines(source, {
        "max": "MAX_SESSIONS = 100",
        "evict": "if len(_sessions) >= MAX_SESSIONS:",
        "delete": "del _sessions[next(iter(_sessions))]",
        "grade": "if session is None or monotonic() - session.created >= SESSION_TTL:",
    })
    evict = evidence(lines, "evict")
    delete = evidence(lines, "delete")
    grade = evidence(lines, "grade")
    return BranchSet(
        key="evict",
        title="Session store eviction at MAX_SESSIONS",
        predict=Card(
            "There are already 100 stored sessions. A new interview starts. Does the oldest session get evicted?",
            f"{evict} and {delete}", True,
            f"Look at {evict} and the delete on the next line ({delete}). When the count equals MAX_SESSIONS, does the condition hold?",
        ),
        retry=Card(
            "At exactly 100 stored sessions, does the eviction condition trigger? Start with yes or no, then explain.",
            evict, True,
            f"Inspect {evict}; the comparison uses >=, so equality triggers eviction.",
        ),
        transfer=Card(
            "After that eviction, the evicted user tries to grade their interview. Does grading succeed?",
            grade, False,
            f"Inspect {grade}: the evicted session is None, so grading raises the expired error.",
        ),
        reflections=(
            f"Which session gets deleted first: the oldest or the newest? Check {delete}.",
            "Why evict the oldest session instead of rejecting the new interview? (Reflection, not auto-graded.)",
        ),
        debrief=(
            f"Verified code: {evict} triggers when the store reaches {evidence(lines, 'max')}, and {delete} "
            f"removes the first-inserted session. After eviction, {grade} sees session is None and raises the expired error."
        ),
    )


def server_branches(source: str) -> dict[str, BranchSet]:
    return {"session": session_expiry_branch(source), "evict": eviction_branch(source)}

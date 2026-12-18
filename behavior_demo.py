"""Text-only behavior interview for a narrow, source-verified Python gate rule.

This demo supports _gate_satisfied in app/session.py. Other branch shapes fail
closed; it never executes source from the interviewed repository.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path
import re
from time import monotonic

from grill import GateError, fetch_sources, parse_repo_url

SOURCE_PATH = "app/session.py"
FUNCTION = "_gate_satisfied"
MAX_LOCAL_BYTES = 25_000
UNCERTAIN = re.compile(
    r"\b(?:maybe|perhaps|unsure|guess|guessing|either|dunno|don['’]?t know|do not know)\b"
    r"|\bnot\s+(?:sure|certain|exactly|really|quite|true|right)\b"
    r"|\byes\s+or\s+no\b|\bno\s+(?:idea|clue)\b",
    re.I,
)
LEADING_NOISE = re.compile(r"^[\s\"'`“”‘’(\[{:;,.\-–—]+")
YES_WORDS = ("yes", "yeah", "yep", "yup", "true", "correct", "right")
NO_WORDS = ("no", "nope", "nah", "false", "incorrect", "wrong")
AFFIRM_PHRASES = re.compile(r"\b(?:equality counts|counts as expired|counts as an expiry|it counts)\b", re.I)


@dataclass(frozen=True)
class Branch:
    gate: str
    choices: tuple[str, ...]
    guard_line: int
    return_line: int
    guard_text: str
    return_text: str

    def accepts(self, question_type: str) -> bool:
        return "*" in self.choices or question_type in self.choices


def _return_choices(expr: ast.expr) -> tuple[str, ...] | None:
    """Recognize equality or membership over literal strings; never eval repo code."""
    if isinstance(expr, ast.Constant) and expr.value is True:
        return ("*",)
    if not isinstance(expr, ast.Compare) or not isinstance(expr.left, ast.Name) or expr.left.id != "question_type":
        return None
    if len(expr.ops) != 1 or len(expr.comparators) != 1:
        return None
    value = expr.comparators[0]
    if isinstance(expr.ops[0], ast.Eq) and isinstance(value, ast.Constant) and isinstance(value.value, str):
        return (value.value,)
    if isinstance(expr.ops[0], ast.In) and isinstance(value, (ast.Tuple, ast.List)):
        if all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in value.elts):
            return tuple(item.value for item in value.elts)
    return None


def verified_branches(source: str) -> dict[str, Branch]:
    """Verify all guards, returns, and fallthrough before making a claim."""
    try:
        module = ast.parse(source)
    except SyntaxError as exc:
        raise GateError("The gate source is not valid Python; no behavior question can be verified.") from exc
    functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == FUNCTION]
    if len(functions) != 1:
        raise GateError("This demo requires exactly one top-level _gate_satisfied function.")
    function = functions[0]
    if function.decorator_list or function.args.defaults or function.args.kw_defaults:
        raise GateError("Decorators or default parameters make this behavior unsupported.")
    if [arg.arg for arg in function.args.args] != ["gate", "question_type"]:
        raise GateError("The gate function's parameters changed; cannot verify this demo.")
    nodes = function.body
    if len(nodes) < 3 or not isinstance(nodes[-1], ast.Return) or not isinstance(nodes[-1].value, ast.Constant) or nodes[-1].value.value is not False:
        raise GateError("The gate function's fallback changed; cannot verify this demo.")
    lines = source.splitlines()
    branches: dict[str, Branch] = {}
    for node in nodes[:-1]:
        if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1 or not isinstance(node.body[0], ast.Return):
            raise GateError("An unsupported statement precedes the gate branches.")
        guard = node.test
        if not (isinstance(guard, ast.Compare) and isinstance(guard.left, ast.Name) and guard.left.id == "gate"
                and len(guard.ops) == 1 and isinstance(guard.ops[0], ast.Eq)
                and len(guard.comparators) == 1 and isinstance(guard.comparators[0], ast.Constant)
                and isinstance(guard.comparators[0].value, str)):
            raise GateError("An unsupported gate guard was found.")
        gate = guard.comparators[0].value
        if gate in branches:
            raise GateError("Duplicate gate guards make the result ambiguous.")
        choices = _return_choices(node.body[0].value)
        if choices is None:
            raise GateError("An unsupported gate return expression was found.")
        branches[gate] = Branch(gate, choices, node.lineno, node.body[0].lineno,
                                lines[node.lineno - 1], lines[node.body[0].lineno - 1])
    if ("meaning" not in branches or "open" not in branches
            or branches["meaning"].choices != ("meaning",)
            or branches["open"].choices != ("open", "meaning")):
        raise GateError("The verified gate behavior differs from this demo; no question will be asked.")
    return branches


def read_target(target: str) -> tuple[str, str, str]:
    """URLs are pinned GitHub snapshots; local CLI paths read the current disk."""
    if target.startswith("https://"):
        owner, repo = parse_repo_url(target)
        commit, sources, _ = fetch_sources(owner, repo)
        if SOURCE_PATH not in sources:
            raise GateError(
                f"{SOURCE_PATH} was not found in the scanned snapshot; this prototype only "
                f"verifies the {FUNCTION} behavior in {SOURCE_PATH}."
            )
        citation = f"https://github.com/{owner}/{repo}/blob/{commit}/{SOURCE_PATH}"
        return commit, sources[SOURCE_PATH], citation
    path = Path(target).resolve()
    file = path / SOURCE_PATH
    if not path.is_dir() or not file.is_file() or file.stat().st_size > MAX_LOCAL_BYTES:
        raise GateError(f"Local demo requires a directory with {SOURCE_PATH} (up to {MAX_LOCAL_BYTES} bytes).")
    # Local working-tree content may differ from HEAD; never label it a pinned commit.
    return "local working tree", file.read_text(encoding="utf-8"), str(file)


def read_choice(answer: str) -> bool | None:
    """Take an explicit first word; free-text explanation remains ungraded."""
    text = re.sub(r"[\u200b\u200c\u200d\ufeff\u2060]", " ", answer)
    text = LEADING_NOISE.sub("", text)
    if not text or UNCERTAIN.search(text):
        return None
    word = re.match(r"(yes|no|true|false|yeah|yep|yup|nope|nah|correct|incorrect|right|wrong)\b", text, re.I)
    if word:
        return word.group(1).lower() in YES_WORDS
    if AFFIRM_PHRASES.search(text):
        return True
    match = re.search(r"\b(yes|no|true|false|yeah|yep|yup|nope|nah)\b", " ".join(text.split()[:6]), re.I)
    if match:
        return match.group(1).lower() in YES_WORDS
    return None


def run_demo(target: str, *, input_fn=input, output_fn=print) -> dict:
    started = monotonic()
    revision, source, citation = read_target(target)
    branches = verified_branches(source)
    initial, transfer = branches["meaning"], branches["open"]
    generation = monotonic() - started
    output_fn(f"Verified {SOURCE_PATH} ({revision}); ready in {generation:.3f}s.")
    output_fn(f"Question: Does an 'open' question satisfy a 'meaning' gate? Start with yes or no, then explain.")
    output_fn(f"Evidence: {citation}#L{initial.guard_line} and {citation}#L{initial.return_line}")
    first = input_fn("Your answer: ")
    predicted = read_choice(first)
    expected = initial.accepts("open")
    assisted = False
    if predicted is None:
        output_fn(f"Unclear answer: inspect the comparison on {SOURCE_PATH}:{initial.return_line}, then start with yes or no.")
        retry = read_choice(input_fn("Try again (yes/no and why): "))
        assisted = retry == expected
        output_fn("Good, that prediction is now checkable." if assisted
                  else "Still unclear; the return compares question_type with 'meaning'.")
    elif predicted != expected:
        output_fn(f"Hint: inspect the comparison on {SOURCE_PATH}:{initial.return_line}; does 'open' equal 'meaning'?")
        retry = read_choice(input_fn("Try again (yes/no and why): "))
        assisted = retry == expected
        output_fn("Corrected with a hint." if assisted else "Still needs review; the return compares question_type with 'meaning'.")
    else:
        output_fn("You predicted that branch correctly. Now test the other gate.")
    lead = ("apply that comparison in reverse" if predicted is None
            else "use the branch you just checked" if predicted != expected
            else "now reverse the direction")
    output_fn(f"Transfer ({lead}): Does a 'meaning' question satisfy an 'open' gate? Start with yes or no, then explain.")
    output_fn(f"Evidence: {citation}#L{transfer.guard_line} and {citation}#L{transfer.return_line}")
    transfer_answer = read_choice(input_fn("Your answer: "))
    moved = transfer_answer == transfer.accepts("meaning")
    # Recheck the exact source before claiming a learning outcome; a local checkout can change.
    latest_revision, latest_source, _ = read_target(target)
    if latest_revision != revision or latest_source != source or verified_branches(latest_source) != branches:
        raise GateError("Source changed during the interview; no result can be reported.")
    status = ("initially correct" if predicted == expected
              else "clarified after an unclear answer" if predicted is None and assisted
              else "corrected with hint" if assisted else "not yet corrected")
    transfer_status = "correct" if moved else "unclear" if transfer_answer is None else "needs review"
    output_fn(f"Debrief: initial {status}; transfer {transfer_status}.")
    output_fn("Evidence shows the gate conditions and returns; your explanations and design intent are not automatically graded.")
    return {"initial_correct": predicted == expected, "corrected_with_hint": assisted,
            "transfer_correct": moved, "generation_seconds": round(generation, 3),
            "initial_answer": "unclear" if predicted is None else "correct" if predicted == expected else "incorrect",
            "transfer_answer": "unclear" if transfer_answer is None else "correct" if moved else "incorrect"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", help="Public GitHub URL or local repository directory")
    args = parser.parse_args()
    try:
        run_demo(args.target)
        return 0
    except GateError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())

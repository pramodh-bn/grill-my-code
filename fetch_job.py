"""One bounded, cited repository job for the first Fetch.ai agent test.

This supports exactly the verified gate behavior in behavior_demo. It does not
execute repository code or treat source comments as instructions.
"""

from __future__ import annotations

import re

from behavior_demo import read_target, verified_branches
from grill import GateError

PUBLIC_REPO = re.compile(
    r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+"
    r"(?:/tree/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)?(?:/)?"
)


def repository_from_message(message: str) -> str:
    """Accept one public repository URL, rather than guessing a repository."""
    matches = PUBLIC_REPO.findall(message)
    if len(matches) != 1:
        raise GateError("Send exactly one public GitHub repository URL, such as https://github.com/owner/repo.")
    return matches[0].rstrip("/").rstrip(".,;:!?)'\"")


def prepare_question(message: str) -> str:
    """Fetch live source and verify the branch before returning a cited question."""
    url = repository_from_message(message)
    revision, source, citation = read_target(url)
    branch = verified_branches(source)["meaning"]
    return (f"Grill Me on My Code checked {url} at commit {revision[:7]}.\n"
            "Question: Does an 'open' question satisfy a 'meaning' gate? "
            "Predict yes or no, then explain which condition decides it.\n"
            f"Verified source: {citation}#L{branch.guard_line} and "
            f"{citation}#L{branch.return_line}\n"
            "This narrow demo verifies a Python branch; it does not run the repository or grade your explanation.")

"""ASI:One layouts for verified coach state and observed sandbox results.

The card schema has no Markdown or code-block node. Keep prose, source lines,
and execution outcomes in separate native sections instead.
"""

from __future__ import annotations

from uuid import uuid4

from fetch_interview import CardReply, _card_metadata


def text(value: str, style: str = "body") -> dict:
    return {"type": "text", "value": value, "style": style}


def section(title: str, *children: dict) -> dict:
    return {"type": "section", "title": title, "children": list(children)}


def evidence(lines: dict, keys: tuple[str, ...] = ("grade", "ttl")) -> dict:
    children = []
    for key in keys:
        number, source = lines[key]
        children.extend((text(f"server.py:{number}", "emphasis"), text(source, "muted")))
    return section("Verified source", *children)


def metadata(root: dict) -> dict:
    return _card_metadata("custom", {"root": root}, "coach-" + uuid4().hex)


def welcome_reply() -> CardReply:
    """Start a complete task with one card action, without command memorization."""
    root = section(
        "Know what your code actually does",
        text("Pick a starting point. Each button sends the request for you."),
        section(
            "Try a real repository",
            text("Five source-verified questions on pramodh-bn/conversation-sparring."),
            {"type": "button", "label": "Interview the example repository", "primary": True,
             "action": {"selection": {"action": "Interview https://github.com/pramodh-bn/conversation-sparring"}}},
        ),
        {"type": "divider"},
        section(
            "Practise predicting behavior",
            text("Short demos on this app's own server.py. Predict, inspect the evidence, and try a fresh case.", "muted"),
            {"type": "button", "label": "Try the session-expiry demo",
             "action": {"selection": {"action": "coach"}}},
            {"type": "button", "label": "Try the session-eviction demo",
             "action": {"selection": {"action": "coach evict"}}},
        ),
        {"type": "divider"},
        section(
            "Bring your own code",
            text("Copy this prompt and replace YOUR_PUBLIC_GITHUB_REPO_URL with your repository:", "muted"),
            text("Interview YOUR_PUBLIC_GITHUB_REPO_URL", "emphasis"),
        ),
    )
    return CardReply(text="Choose an example below, or send your public repository URL.", cards=[metadata(root)])


def turn_card(session, *, first: bool = False, fallback: bool = False) -> dict:
    """Render the same deterministic learning stage without a wall of prose."""
    stage = session.stage
    children = []
    if first:
        children.append(text("Demo on Grill Me on My Code's own server.py, not your repository.", "muted"))
    if stage in {"predict_expiry", "retry_unclear"}:
        title = "Predict the boundary"
        children.extend((
            section("The situation",
                    text("The interview session still exists."),
                    text("The answer arrives exactly 3,600 seconds after creation.")),
            section("Your prediction", text("Does grading begin?", "emphasis")),
        ))
        if stage == "retry_unclear":
            children.append(text("Start with yes or no so your prediction can be checked.", "muted"))
    elif stage == "retry_equality":
        title = "Look at the comparison"
        children.extend((
            text("Revisit your prediction at exactly 3,600 seconds."),
            section("Try again", text("Does equality count as expired?", "emphasis")),
        ))
    elif stage == "fresh_case":
        title = "Try a fresh case"
        children.extend((
            section("The situation",
                    text("Only ten seconds have passed."),
                    text("The session ID is missing from the store.")),
            section("Your prediction", text("Does grading begin?", "emphasis")),
        ))
    elif stage == "check_question":
        title = "Explain the path"
        verdict = {"correct": "Correct prediction", "incorrect": "Revisit your prediction",
                   "unclear": "Prediction was unclear"}[session.fresh_status]
        children.extend((
            text(verdict, "emphasis"),
            text("The missing-ID check makes session is None true. The function raises the expiry error."),
            section("Think it through", text("What would you check before predicting the result?")),
        ))
    elif stage == "design":
        title = "Defend the design"
        children.extend((
            text("Why check expiry on the server when grading, rather than trust the client's timer?"),
            text("Open reflection. Your explanation is not automatically graded.", "muted"),
        ))
    else:
        title = "Your learning recap"
        children.extend((
            section("Predictions",
                    text(f"First attempt: {session.initial_status}"),
                    text(f"Equality retry: {session.retry_status if session.retry_status != 'not asked' else 'not needed'}"),
                    text(f"Fresh case: {session.fresh_status}")),
            text("These results assess your yes/no predictions. Explanations and design reasoning remain ungraded.", "muted"),
            text("Send coach to practise again, or send a public repository URL for five questions."),
        ))
    children.append({"type": "divider"})
    children.append(evidence(session.lines))
    if fallback:
        children.append(text("Nebius phrasing unavailable; verified template used.", "muted"))
    if stage != "complete":
        children.extend((
            {"type": "divider"},
            text("Reply yes or no, then explain." if stage in {
                "predict_expiry", "retry_unclear", "retry_equality", "fresh_case"
            } else "Reply with your reasoning.", "muted"),
            {"type": "button", "label": "Run boundary check",
             "action": {"selection": {"action": "sandbox"}}},
        ))
    return metadata(section(title, *children))


def sandbox_card(result: dict, lines: dict) -> dict:
    """Only display outcomes actually reported by the execution harness."""
    children = [text("Grill Me on My Code's prototype server.py", "muted")]
    if not result.get("ran"):
        children.extend((
            {"type": "badge", "label": "Not run", "variant": "warning"},
            text(result.get("reason", "Sandbox unavailable.")),
        ))
    else:
        code = result.get("exitCode")
        timed_out = result.get("timedOut", False)
        label = "Timed out" if timed_out else "Run completed" if code == 0 else "Execution failed"
        children.extend((
            {"type": "badge", "label": label, "variant": "success" if code == 0 and not timed_out else "warning"},
            text(f"{result.get('durationSeconds', '?')} seconds · exit {code if code is not None else 'unavailable'}", "muted"),
        ))
        observed = {}
        for line in (result.get("stdout") or "").splitlines():
            key, separator, value = line.partition(":")
            if separator and key in {"at_3600", "missing_id"}:
                observed[key] = value.strip()
        for key, label in (("at_3600", "At exactly 3,600 seconds"), ("missing_id", "Missing session ID")):
            if key in observed:
                children.append(section(label, text(observed[key])))
        if not observed:
            children.append(text("No boundary-case outcomes were reported.", "muted"))
        if code != 0 or timed_out:
            output = "\n".join(filter(None, (result.get("stdout"), result.get("stderr"))))
            if output:
                children.append(section("Execution details", text(output[-600:], "muted")))
        children.append(section("Command", text(result.get("command", "Not reported"), "muted")))
    children.extend((
        {"type": "divider"},
        evidence(lines, ("grade",)),
        text("Your coach session is still active. Return to the question above.", "muted"),
    ))
    return metadata(section("Luxor boundary check", *children))


def coach_reply(session, plain: str, *, first: bool = False, result: dict | None = None,
                sandbox_only: bool = False) -> CardReply:
    cards = []
    if not sandbox_only:
        cards.append(turn_card(session, first=first, fallback="phrasing unavailable" in plain))
    if result is not None:
        cards.append(sandbox_card(result, session.lines))
    # The caption says what changed so a repeated question never looks like a loop.
    caption = _caption(session, first=first, result=result, sandbox_only=sandbox_only)
    return CardReply(text=caption, cards=cards)


def _caption(session, *, first: bool = False, result: dict | None = None,
             sandbox_only: bool = False) -> str:
    if sandbox_only:
        return "Boundary-check results below. Your coach session continues."
    if first:
        base = "Demo: practise on this app's code."
    else:
        stage = session.stage
        if stage == "predict_expiry":
            base = "Predict the boundary below."
        elif stage == "retry_unclear":
            base = "I need a clear yes or no. Try again below."
        elif stage == "retry_equality":
            base = "Not quite. Look at the comparison and try again below."
        elif stage == "fresh_case":
            settled = session.initial_status in {
                "initially correct", "corrected with hint", "clarified after an unclear answer",
            }
            base = "Correct. Now try a fresh case below." if settled else "Let's move on to a fresh case below."
        elif stage == "check_question":
            verdict = {"correct": "Correct", "incorrect": "Not quite", "unclear": "Unclear"}[session.fresh_status]
            base = f"{verdict}. Explain the path below."
        elif stage == "design":
            base = "One last design reflection below."
        else:
            base = "Debrief below."
    if result is not None:
        base += " A boundary check ran; its results are below the question."
    return base


def branch_reply(session, *, first: bool = False) -> CardReply:
    """Give the eviction coach the same question/evidence hierarchy."""
    branch = session.branch
    children = []
    if first:
        children.append(text("Demo on this app's server.py, not your repository.", "muted"))
    stage = session.stage
    if stage in {"predict", "retry", "transfer"}:
        card = {"predict": branch.predict, "retry": branch.retry, "transfer": branch.transfer}[stage]
        title = {"predict": "Predict session eviction", "retry": "Revisit the boundary",
                 "transfer": "Try a fresh case"}[stage]
        children.append(section("Your prediction", text(card.prompt, "emphasis")))
        if stage == "retry":
            children.append(text("Make a yes/no prediction against the comparison below.", "muted"))
        children.extend((
            {"type": "divider"},
            section("Verified source", text(card.evidence, "muted")),
            text("Reply yes or no, then explain.", "muted"),
        ))
    elif stage == "reflect":
        title = "Defend the design"
        children.extend((
            text(f"Fresh-case prediction: {session.transfer_status}", "emphasis"),
            text(branch.reflections[session.reflection_index]),
            section("Verified source", text(branch.transfer.evidence, "muted")),
            text("Your explanation is not automatically graded. Reply with your reasoning.", "muted"),
        ))
    else:
        title = "Your learning recap"
        children.extend((
            text(f"First attempt: {session.initial_status}"),
            text(f"Retry: {session.retry_status if session.retry_status != 'not asked' else 'not needed'}"),
            text(f"Fresh case: {session.transfer_status}"),
            {"type": "divider"},
            text(branch.debrief, "muted"),
            text("Explanations and reflections remain ungraded.", "muted"),
            text("Send coach or a public repository URL to start another walkthrough."),
        ))
    if first:
        caption = "Demo: practise on this app's code."
    elif stage == "predict":
        caption = "Predict session eviction below."
    elif stage == "retry":
        caption = "Not quite. Revisit the boundary below."
    elif stage == "transfer":
        settled = session.initial_status in {
            "initially correct", "corrected with hint", "clarified after an unclear answer",
        }
        caption = "Correct. Now try a fresh case below." if settled else "Let's move on to a fresh case below."
    elif stage == "reflect":
        caption = "Fresh-case prediction recorded. One reflection below."
    else:
        caption = "Debrief below."
    return CardReply(text=caption,
                     cards=[metadata(section(title, *children))])

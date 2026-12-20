# Merry Shipmas submission draft

Shipmas project record: `all-vibes` (keep this existing project association).

## Project name

Grill Me on My Code

## One-line pitch

Turn a public GitHub repository into a five-question code defense check, with every question and result backed by a verified line of code.

## What it does

AI makes it easy to ship code. It does not guarantee that the person shipping it can explain the decisions hidden inside it. Grill Me on My Code helps builders practice that responsibility. Paste a public GitHub repository URL, answer five focused questions about its actual behavior, and get a report showing which facts you understood and where the code supports them.

The questions target details that matter during reviews and interviews: defaults used when data is missing, thresholds, tolerances, timeouts, and fallback paths. The service verifies each cited value against the source line before it shows a question. It calculates the score in code from the facts surfaced in the answers, rather than asking a model for an opinion.

## Who it is for

Solo builders preparing to demo or defend AI-assisted code, developers preparing for interviews, and teammates getting up to speed on an unfamiliar repository.

## Why it is different

Many tools answer questions about a codebase. This one asks whether *you* can answer them. Each assessment is tied to a specific repository revision and gives you evidence you can inspect yourself.

## Demo flow

1. Open https://ui-production-116b5bb2.up.railway.app (no login) and choose **Shipmas · Nebius**.
2. Paste a public GitHub repository URL.
3. Review five cited questions, answer them, and submit.
4. See the score, the facts you surfaced or missed, and the supporting file and line for each.

## Honest current status

The web app is live at https://ui-production-116b5bb2.up.railway.app and the chat agent at https://asi1.ai/ai/grillmycode. Choose **Shipmas · Nebius** in the web app, or send `shipmas` in chat (the hosted agent starts there). On December 19 the hosted web app returned five verified questions with Nebius and ran the test repository's 163 tests in a Luxor sandbox. The browser click-through of the hosted page has not been checked. See `README.md` for provider switching and usage limits.

## Submission proof

Repository: https://github.com/pramodh-bn/grill-my-code
Web app: https://ui-production-116b5bb2.up.railway.app

### Fetch.ai

- Direct ASI:One link: https://asi1.ai/ai/grillmycode
- Agentverse address: `agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp`
- Request to try: `shipmas https://github.com/pramodh-bn/conversation-sparring`

### Nebius

- Code: [`grill.py`](grill.py), function `ask_nebius`
- Model ID: `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`
- Live result from the hosted app (December 20, 2026, 02:46 UTC): model time 4.35s, 5.14s in total, 2,838 completion tokens (2,734 of them reasoning)
- The web app shows the model name and response time above the questions. In chat, send `proof`.

### Luxor

- Code: [`luxor_sandbox.py`](luxor_sandbox.py)
- Task: run the test suite of the pinned repository in a fresh sandbox
- Live result from the hosted app (December 19, 2026): `python3 -m pytest -q`, 163 passed, exit 0, 6.87s including dependency install, commit `f06aa89`
- To try it: choose the sandbox run in the web app, or send `sandbox` in chat after the questions arrive.

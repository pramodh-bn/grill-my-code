# Retrospective — Grill Me on My Code

December 21, 2026

This retrospective covers the seven-day build of **Grill Me on My Code** for the **Fireworks Ultra-fast Buildathon** and **Merry Shipmas** (December 14–21, 2026). It records what we learned, what did not go well, and what we would do differently.

## What we built

Grill Me on My Code is an evidence-backed code interview. A user supplies a public GitHub repository; the app pins a commit, scans capped source files, asks five questions, verifies every cited value against its source line in Python, and grades answers deterministically. It also includes a narrow branch-prediction coach on the project's own `server.py`, with optional real boundary checks in a Luxor Sandbox.

It shipped as:

- a dependency-free Python CLI (`grill.py`)
- a Next.js web app backed by a Python API, hosted on Railway
- a Fetch.ai mailbox agent (`@grillmycode`) in ASI:One
- a Fireworks/Nexus and Nebius Token Factory model-provider path
- a Luxor Sandbox integration for disposable VM checks
- a card-based experience for ASI:One

Final local verification passed **143 tests**. The project was submitted to Merry Shipmas (`all-vibes`, v9, submitted December 19 at 16:13 local). The Fireworks submission was handled in the final hours; the submission page deadline was Sunday, December 20 at 8:59 PM PST / 11:59 PM ET.

## What went well

### 1. The core idea held up

The strongest decision was to separate **wording from truth**. The model phrases questions; Python verifies that the cited value exists on the cited line; grading checks answers in code. A pinned-commit refetch before grading prevents a score if the evidence changed.

That made the product trustworthy in a way a pure LLM quiz would not be. It also made failures legible: fewer than five verified facts means no questions, not fabricated ones.

### 2. We shipped end to end, not just a prototype in one file

In one week the project went from a local CLI to:

- a public web app,
- a live ASI:One agent,
- a CLI with an interactive interview mode,
- a behavior coach with answer-dependent follow-up and transfer cases,
- real Luxor VM execution,
- two model providers,
- usage limits, telemetry hooks, and a test suite.

That breadth was valuable for a hackathon. It proved the idea could work in multiple surfaces and gave us real feedback to react to.

### 3. Fireworks Nexus changed iteration speed

Using Codex CLI routed through Fireworks Nexus (`nexus codex on`, Nexus Auto) removed provider friction. One build session recorded **420 calls, 4.79M input tokens, and 455K output tokens** across `deepseek-v4p1-flash-1214-ultrafast`, `nexus/auto`, and `glm-5p3` without manual provider switching.

The runtime path also used Fireworks' Ultra-fast router (`accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast`), generating five verified questions on `conversation-sparring` in about 1.25 seconds. Nexus Auto was the right default for a fast-moving build.

### 4. Feedback changed the product

Real tester feedback produced concrete improvements:

- One tester was confused that `coach` ran on the prototype's own code without saying so. We labeled it as a dogfooding demo and added starter prompts.
- Feedback about getting stuck in unclear-answer loops led to better answer parsing and a limit on repeated retries.
- Feedback about card density and confusing transitions led to the FormCard layout cleanup and clearer coach captions.

The loop from feedback to a shipped change was fast, and it made the product easier to understand.

### 5. Testing discipline paid off

The test suite grew from a handful of tests to 143. It covered evidence verification, scoring rules, provider selection, card payloads, coach state transitions, sandbox outcomes, and failure paths. Mocked external calls kept most tests fast and free.

The suite caught real regressions, including the small-repository scanning regression and the coach sandbox import regression. The `VERIFICATION_REPORT.md` practice of recording what was actually observed — not what we hoped — was also valuable.

### 6. We handled real-world codebases

The first scanner was too naive for large repositories. Ranking files by core directories, config-like names, and depth; excluding generated/vendor/test files; and spreading picks across packages made a difference. Live runs against `openai/codex` returned five real questions from ranked `codex-rs` files in about 2.3 seconds.

### 7. Security and honesty were treated as features

Secrets stayed out of Git. Staged diffs were scanned against `.env` values before commits. The agent used mailbox attestation and never passed credentials into a Luxor guest. We did not invent user counts or sender identities, and we kept explaining that a finished sandbox command is not proof that every behavior is correct.

## What did not go well

### 1. Too many surfaces for one week

We built a CLI, a web app, an ASI:One agent, two model providers, two coaches, Luxor sandbox checks, telemetry, usage limits, and a card system in seven days. The breadth was impressive, but it spread attention thin. The core behavior interview stayed narrow — one supported branch on the project's own `server.py` — while a lot of effort went into presentation, providers, and hosting.

The Fetch agent also briefly drifted into a deterministic single-branch demo that used neither Nebius nor Luxor. Realigning it with the shared five-question pipeline took time that could have gone into depth.

### 2. Platform behavior was discovered too late

ASI:One's real rendering differed from our assumptions in several ways:

- GitHub URLs auto-unfurled into large preview cards, forcing us to remove URLs from default replies and later add opt-in links.
- Markdown markers rendered literally, so we switched to plain text and then to native cards.
- The old custom card's Grade click arrived as plain `grade` without the input values, leaving the user in a loop. The SDK's dedicated `FormCardPayload` fixed the contract, but only after a live failure.
- Sending two cards in one reply (Luxor boundary check first, retry question second) made the coach look like it was repeating itself.
- Every card had the same generic caption, so progress was invisible.
- The Agentverse marketplace status showed **Stopped/Inactive** while Almanac reported active. The uagents troubleshooting utility exposed the mismatch. It eventually refreshed after real interactions.

The common thread: unit tests validated payloads against the SDK, but not the actual client's behavior. We needed a real end-to-end card test much earlier.

### 3. Deployment had a manual step that caused drift

Railway connected to GitHub source, but trigger creation was rejected because no project member was recognized as having repository access. Pushes did not deploy. We had to redeploy explicitly with `railway service redeploy --service agent --commit <SHA> --yes`.

That created two problems:

- The live agent lagged behind local fixes until someone remembered to redeploy.
- The `ui`, `api`, and `agent` services ended up on different commits (`ui` on `81dd8a6`, `api` on `56a6621`, `agent` later on newer commits).

A push was briefly described as if it would deploy automatically; that was wrong and had to be corrected in the journal and handover.

### 4. Submission and proof work was left too late

The Merry Shipmas submission was completed early, but the **award evidence** for the three joined challenges (`fetch-hired`, `nebius-open`, `luxor-sandbox`) was still showing missing after submission. Those proof links live on the web and were not filled in during the initial submission. The optional launch proof was also missing.

For the Fireworks Buildathon, submission started in the final hours. The form deadline was 8:59 PM PST / 11:59 PM ET, and final proof screenshots, the demo video, and the write-up were still being assembled close to the cutoff. Submission logistics should have been treated as a deliverable from day one, not as an afterthought.

### 5. Verification had gaps that only live use exposed

- A hosted browser interview failed with a non-JSON HTTP 500 after about 32 seconds. Logs showed `ECONNRESET` while the UI proxied to the API; the API later logged HTTP 200. The root cause was never fully isolated.
- The hosted browser-to-sandbox button flow was not verified end to end.
- Telemetry ingestion and the outside-user count were not confirmed after configuring the ingest key.
- Live ASI:One end-to-end timing and separate-visitor limits were not measured.
- The real ASI:One FormCard flow was verified only after deployment, through user screenshots.

The local suite was strong, but it could not substitute for a small number of real end-to-end checks.

### 6. Environment friction consumed time

Several issues were environmental rather than product-related:

- Windows Application Control blocked `grpcio` 1.86.1's `cygrpc` DLL; pinning `grpcio==1.72.1` fixed the agent environment.
- Later, the workspace `.venv` launchers pointed at a Python path that was not available in the shell, and `uv` hit cache-permission and sandbox issues.
- The sandbox blocked the loopback server test, so the full suite sometimes had to run outside it.
- Console encoding (cp1252) broke unicode output from the uagents troubleshooting utility until UTF-8 was forced.
- A spare `.venv-fetch` could not be deleted under policy, and untracked files such as `uagents_core.log` accumulated.

None of these were fatal, but together they cost debugging time that should have gone to the product.

### 7. UI polish came late

The first card layouts were dense: field labels carried both the question and a separate path line, every card used the same caption, and multi-card replies buried the question. The fixes were relatively small (move the path to the placeholder, put the question card first, write transition-specific captions), but they were discovered through live screenshots rather than early design review.

### 8. Documentation drifted

Some README and journal statements became outdated as the implementation moved: upload-only deployment became GitHub source deployment, telemetry went from absent to configured, and early Nexus descriptions changed once Nexus was clarified as the coding-agent connection rather than the app's runtime router. The journal handled this well by marking older entries as historical, but the README needed more frequent pruning.

## What could have been different

### 1. Pick one vertical slice and prove it live first

The first milestone should have been a single real ASI:One exchange: send a repo URL, receive a real FormCard, submit answers, get a deterministic result. Only after that worked end to end should we have added the CLI, web UI, second provider, eviction coach, and extra card types.

### 2. Build a real-client test harness early

We should have captured representative ASI:One messages — text replies, mentions, card selections, FormCard responses, multi-card replies, and blank submissions — and replayed them in tests. Even a small smoke-test checklist run after every deployment would have caught the FormCard bug, the multi-card confusion, and the stale caption problem before users did.

### 3. Design cards for the client, not for the schema

Rules we would adopt from the start:

- one card per turn when possible;
- put the question before supporting evidence;
- give every card a specific caption that says what changed;
- keep labels short and move citation detail into placeholders or secondary text;
- never put raw URLs in default ASI:One replies;
- validate every payload with the installed SDK and then check it in the real client.

### 4. Automate deployment and verify the deployed SHA

A small deployment script should run tests, push, redeploy each changed service explicitly, wait for SUCCESS, print the deployed commit SHA, and check startup logs. The team should never have to wonder which commit is live. If Railway triggers are unavailable, that limitation should be written at the top of the runbook, not discovered mid-release.

### 5. Reserve the final quarter for submission and proof

For a seven-day event, days 1–5 should be build and live testing; day 6 should be demo video, proof screenshots, README cleanup, and submission forms; day 7 should be buffer. We would:

- fill in all challenge proof links at the same time as the main submission;
- take redacted Nexus dashboard screenshots as soon as meaningful usage exists;
- record the demo video before the final day;
- run a dry run of each submission page and keep a checklist with timestamps.

### 6. Configure telemetry and external testing earlier

The ingest key should be configured before launch, and a real message from a second machine or account should verify delivery immediately. Testers should be recruited early, and their feedback should be captured with the exact input and output that triggered it.

### 7. Keep the scope honest and the copy current

The product is a proof of concept, not a finished app. Framing it that way from the start would have set better expectations for testers and judges. The README should be trimmed to the current state, with historical details left in the journal.

### 8. Reduce the number of moving parts

Two providers, two coaches, a CLI, a web UI, an agent, telemetry, and a sandbox is a lot for one week. A smaller version with one provider, one coach, one surface, and rock-solid live verification would have been a stronger submission and a calmer build. Additional surfaces could follow after the core loop is proven.

## Concrete lessons to carry forward

1. **Verify with the real client, not only with mocks.** SDK validation is necessary, not sufficient.
2. **A push is not a deploy.** Always confirm the running commit SHA and startup logs.
3. **Every user-visible transition needs a clear caption.** If a card asks a similar question in a new stage, say so.
4. **Put the question before the evidence.** Extra cards and generic labels create the feeling of a loop even when state is advancing.
5. **Submission proof is part of the product.** Budget time for forms, screenshots, videos, and proof links.
6. **One narrow slice, end to end, beats five half-verified surfaces.**
7. **Keep secrets out of Git and verify staged diffs before committing.** This worked and should remain non-negotiable.
8. **Write down what was actually verified.** `VERIFICATION_REPORT.md` was one of the most useful documents in the repo.
9. **Clean up environment and repo drift continuously.** Pin versions, keep one working venv, and remove stray artifacts.
10. **Frame early work as a POC.** Honest positioning invites useful feedback instead of setting expectations the product cannot yet meet.

## Final note

The project met its central technical bet: a model can phrase questions, but code should verify the evidence and own the score. It also produced a working live agent, a hosted web app, real sandbox execution, and a feedback loop that changed the product.

The main regret is not the technical work — it is that the final hours went into fixing presentation and chasing proof requirements instead of validating the live experience earlier. The next build should optimize for a smaller, live-verified core and treat submission logistics as a first-class deliverable.

# Grill Me on My Code

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

## Submission links

- Live ASI:One agent: https://asi1.ai/ai/grillmycode (`@grillmycode`)
- Agentverse chat: https://agentverse.ai/agents/details/agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp/playground/chat
- Fetch.ai demo video: https://youtu.be/wYMSEqwT1hI
- Web app: https://ui-production-116b5bb2.up.railway.app
- Agentverse address: `agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp`
- Try this prompt: `shipmas https://github.com/pramodh-bn/conversation-sparring`
- Nebius Token Factory model: `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`
- Luxor Sandbox: [`luxor_sandbox.py`](luxor_sandbox.py), or send `sandbox` in chat after the questions arrive

Started December 14, 2026 for the Fireworks Ultra-fast Buildathon and Merry Shipmas. This is a new project; no code was copied from an earlier repository.

Gate 1 began as a command-line assessment generator. It fetches capped code files from a public GitHub repository, finds literal defaults and settings, asks a Fireworks model to choose and word five questions, then verifies every selected value against its cited source line. It prints stage timings and whether the full run finished in under 20 seconds. See [DECISIONS.md](DECISIONS.md) for the failure and scoring rules.

The measured Gate 1 result is five verified questions in 0.994 seconds from the network-enabled runner; see [TIMING_REPORT.md](TIMING_REPORT.md) for each stage and limitations.

## Live demo

- Web app (hosted on Railway, no login): https://ui-production-116b5bb2.up.railway.app
- Chat agent: https://asi1.ai/ai/grillmycode (`@grillmycode` in ASI:One, also hosted on Railway)
- Agentverse chat: https://agentverse.ai/agents/details/agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp/playground/chat
- Fetch.ai demo video: https://youtu.be/wYMSEqwT1hI

### Switching providers

Both providers run the same verification and scoring. Only the model that selects and words the questions changes.

| Where | Nebius (Shipmas) | Fireworks (Nexus) |
|---|---|---|
| Web app | Choose **Shipmas · Nebius** before starting | Choose **Nexus · Fireworks** before starting |
| ASI:One chat | Send `shipmas` or `nebius` | Send `nexus` or `fireworks` |
| CLI | `--provider nebius` or `--provider shipmas` | `--provider fireworks` or `--provider nexus` |

The hosted chat agent starts on Nebius. A prefix on a chat request also switches, for example `nexus backend https://github.com/owner/repo`.

The hosted web app limits usage: 10 interviews and 5 sandbox runs per visitor per hour, and 100 interviews and 25 sandbox runs per day for the whole site.

## Run on Windows PowerShell

Requires Python 3.10+ and a Fireworks API key in the environment. No Python packages are needed.

```powershell
$env:FIREWORKS_API_KEY = '<your key>'
python grill.py https://github.com/pramodh-bn/conversation-sparring
python -m unittest discover -s tests -v
```

Do not put the key in a file committed to the repository. The key is sent to Fireworks by the Python process. GitHub fetches are public and unauthenticated. GitHub can rate limit those requests.

The default model is the Ultra-fast router ID supplied for this project: `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast`. Set `FIREWORKS_MODEL` to a different Fireworks model ID if needed. The request uses a non-streaming response with reasoning disabled and a 2,048-token output budget so the program can verify all five questions before it prints them. A response without answer text produces a clear error with the finish reason and completed-stage timings. Nexus is the coding-agent connection required by the Buildathon; this app's inference call is a separate Fireworks API call.

Current interview questions focus on code defaults, limits, and thresholds. This proves the cited-fact workflow but is too narrow for full code-defense interviews; behavior questions need verified evidence from branches and paths, and design reflections must be marked ungraded until supported by checkable facts. See [PRODUCT_VISION.md](PRODUCT_VISION.md) for the interview progression and the lessons from the motivating HackerRank interview and feedback.

The CLI exits with a clear error if fewer than five questions survive verification. The printed `partial_scan` field reports when the file cap or GitHub's tree limit prevented full coverage. The scorer is a Python function: numeric literals compare by decimal value (so `30` matches `30.0`), while strings still require exact literal text. The extracted Vercel UI now talks to a local Python API; it does not expose expected facts to the browser. Each interview is held in memory for up to one hour and scoring re-fetches the source at the pinned commit before counting facts.

## Narrow behavior interview demo (text only)

Run `python behavior_demo.py https://github.com/pramodh-bn/conversation-sparring` or `python behavior_demo.py D:\path\to\local-repository`. This independently verifies one supported Python function's gate guards and return expressions with AST parsing, cites the relevant source lines, asks a prediction, then adapts the next step to the answer: a correct prediction moves straight to the reverse-direction transfer question, a wrong one gets a comparison-specific hint and retry, and an unclear one is asked to make a checkable yes/no prediction before the transfer. A local path is read from the working tree and labeled accordingly; source changes during the session withhold the result. Unsupported code produces an explicit error. No repository code is executed. This proves only branch prediction for this narrow function; it cannot grade the builder's explanation or design choices. The original five-question CLI and browser UI remain the literal-fact flow.

The literal scorer conservatively refuses ambiguous number lists, negation, and uncertainty such as `0, 2, 6, 30`; its percentage is not a measure of behavioral understanding.

## Fetch.ai agent local preparation

This Windows installation has Python 3.15 as the default and Python 3.12 installed separately. Fetch.ai's supported local uAgents path uses Python 3.10 to 3.13. Keep the system default unchanged and create a separate environment: `uv venv --python 3.12 .venv-agent`, then `uv pip install --python .venv-agent/Scripts/python.exe 'uagents==0.26.1' 'grpcio==1.72.1'`. Pin `grpcio==1.72.1`: the latest `grpcio` 1.86.1 wheel's `cygrpc` DLL is blocked by this machine's Application Control policy, while 1.72.1 loads normally. The environment is ignored by Git. Local tests verified uAgents 0.26.1 and AgentChatProtocol 0.3.0.

To keep the registered mailbox agent (`agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp`, handle `@grillmycode`) reachable in ASI:One, the process must stay running. Load `.env` into the shell, then run `.venv-agent\Scripts\python.exe fetch_agent.py`; wait for `Starting mailbox client`, `Agent registration status updated to active`, and `Manifest published successfully: AgentChatProtocol`. If the process is stopped, ASI:One shows "Could not reach the agent, please try again."

`fetch_agent.py` acknowledges a ChatMessage first, then runs `fetch_interview.py` with an 18-second job guard. A message containing one public GitHub repository URL runs the shared five-question pipeline: GitHub fetch at a pinned commit, the selected provider chooses and phrases questions, and Python verifies every cited line. Prefix the URL with a lens (`backend`, `frontend`, `security`, `design`) to match the CLI and UI. Send `shipmas` / `nexus` (or `nebius` / `fireworks`) to switch the model provider; a provider prefix on the URL also works. The reply lists the questions with source lines, and `proof` shows the active provider, model details when available, commit, and scan stats. The agent keeps in-memory per-sender state (1 hour TTL, at most 500 sessions): the next message is parsed as numbered answers (`1) ... 5) ...`), the pinned commit is refetched, and `score_answers` returns the score and each expected value. Sending `sandbox` while a session is active runs one bounded check command on the pinned archive inside a fresh Luxor Sandbox (`luxor_sandbox.py`) and returns the command, exit code, duration, and output; it needs `LUXOR_API_KEY` (starts with `lx_` or `tk_`) in the server environment and never passes credentials into the guest. It still does not support hashed outside-user telemetry or persistent sessions. A real agent needs a stable private `AGENT_SEED` in the server environment; the registered agent is `agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp` (`@grillmycode`, direct link `https://asi1.ai/ai/grillmycode`) and only answers while `fetch_agent.py` is running.

Repository scanning is built for large codebases. Files are ranked rather than taken alphabetically: core source directories and config/settings files come first, generated, vendor, minified, fixture, and test files are excluded, and picks spread across packages or crates (at most three per package). A `/tree/<branch>/<path>` URL scopes the scan to one subdirectory, for example `https://github.com/openai/codex/tree/main/codex-rs/core`. Comment stripping handles `//` and `/* */` for C-style languages, typed assignments such as Rust `const X: u32 = 60;` are mined, and the Luxor sandbox command is chosen from the detected stack (Python unittest or compileall, `cargo test`, `npm test`, or `go test`). Live checks on `openai/codex` returned five real settings questions from ranked `codex-rs` files in 2.28 seconds, and a scoped `codex-rs/core` run also returned five.

Sending `coach` (or `demo`) starts the branch-prediction coach in `coach.py`, matching the peer-review example on this prototype's own `server.py` session logic. The first message labels it as a dogfooding demo on the prototype's own code, not the tester's repository, and unknown messages return ready-to-send example prompts (`Interview <repo URL>` or `coach`). It asks whether grading begins at exactly 3,600 seconds, points to the verified `>= SESSION_TTL` line after a wrong prediction, asks a fresh missing-ID case without a hint, then asks what to check first and why expiry is enforced server-side at read time. Nebius phrases the prediction turns from the builder's last message and the verified lines (with model and latency shown on the first turn, and a clear template fallback if phrasing fails); deterministic code verifies the cited lines, classifies yes/no answers, and owns the outcome. Sending `sandbox` during a coach session uploads the real `server.py` and `grill.py` into a Luxor VM and runs the 3,600-second and missing-ID boundary cases through `grade_interview`; this was verified live in 4.69s with exit 0. `agent_router.py` routes each message to the active interview, the active coach, or a new one.

## Live URL plan for Merry Shipmas

The web app and the mailbox agent run on Railway (see [Live demo](#live-demo)). The `Dockerfile` builds the Python API and agent services; set `APP_ENTRY=fetch_agent.py` for the agent. The UI service builds from `ui/` with `GRILL_API_URL` pointing at the API. Run only one copy of the agent at a time. Repository code is executed only in a disposable Luxor sandbox, never in the hosting service.

All three Railway services have GitHub source `pramodh-bn/grill-my-code`, branch `main`. The UI uses root directory `/ui` and watches `/ui/**`. The API and agent use the repository root and `Dockerfile`, watching root Python files, `Dockerfile`, `pyproject.toml`, and `uv.lock`. Automatic push triggers are not yet enabled: Railway rejected their creation because no connected project member was recognized as having repository access. Connect the contributor GitHub account in Railway and grant the Railway GitHub App access to this repository before enabling automatic deployment. Until then, deploy an approved commit explicitly, for example `railway service redeploy --service agent --commit <SHA> --yes`. Existing Railway environment variables remain configured per service.

### ASI:One starter and coach cards

Send `hello`, `menu`, or `examples` to see buttons for the example repository and the two behavior demos. Each button sends a complete request; the welcome card also includes a copyable prompt for your own public repository. The coach separates predictions, verified source, reflections, and observed Luxor outcomes into native ASI:One cards. A completed command is not a correctness score, and explanations remain ungraded. [Local layout preview](COACH_CARD_PREVIEW.html) illustrates the payloads with synthetic execution data; ASI:One controls the final rendering.

## Nebius Token Factory path (Shipmas)

The Python server can use Nebius Token Factory for the same five verified questions. Nebius only selects and words facts; the existing Python verifier and scorer still decide what is valid. Its API is called at `https://api.tokenfactory.nebius.com/v1/chat/completions` with a bearer key read from the server environment. Choose a model ID available in your account; the app does not guess one. Set these values in the same PowerShell window before starting the server or CLI:

```powershell
$env:GRILL_MODEL_PROVIDER = 'nebius'
$env:NEBIUS_API_KEY = '<your private key>'
$env:NEBIUS_MODEL_ID = 'deepseek-ai/DeepSeek-V4.1-Flash-1017-fast'
python grill.py https://github.com/pramodh-bn/conversation-sparring
```

Keep the key outside the repository and browser. For the web app, start `python server.py` in the window with those variables. The UI shows a Nebius model and measured inference time only after a response contains its actual model ID and positive completion token usage. Missing credentials or incomplete usage fail clearly; there is no automatic provider fallback. A live Nebius call on December 16 with the catalog-listed `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` returned five verified questions in 4.906 seconds (model 4.182 seconds, 2,000 completion tokens). Two calls using the non-fast variant timed out at 7 and 15 seconds, so choose the tested fast variant for the 20-second target. Live web UI display of the Nebius proof badge remains untested. The existing Fireworks path remains the default for the Buildathon. The OpenAI SDK example supplied for the `us-north1` Nebius endpoint targets the regular model. In local bounded tests on December 16, 2026, that regional endpoint did not complete a regular-model question request within 15 seconds, and it returned HTTP 404 for the `-fast` model. The default global endpoint with the fast model completed the five-question CLI path. SDK choice does not change the model's token budget; keep the tested endpoint as the default. The HTTP error handler labels regional Nebius responses correctly.

### Optional Nebius Responses API (shared endpoint)

Your Nebius example uses the Responses API rather than chat completions. The Python prototype supports that path without installing the OpenAI SDK: set `NEBIUS_API_STYLE=responses` in `.env` (or in PowerShell), keeping `NEBIUS_MODEL_ID=deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`. It calls the default Nebius shared hostname rather than a region-specific one, reads only `output_text` from a completed response, and records the actual model, output token count, measured latency, and reported reasoning tokens. Reasoning text is never a question or a grade; the same file:line verifier and pinned-commit scorer run after the model returns. `chat` remains the default.

A live run on December 16, 2026 using the default hostname generated five verified questions in 1.479 seconds, then rechecked the pinned commit and scored five blank test answers. A separate EU regional test took 2.870 seconds and returned five verified proposals, but Nebius warns that region-specific shared URLs may change without notice, so the app does not rely on one. Shared inference is suitable for testing; its availability and processing region may change. These runs do not guarantee every request will meet 20 seconds or establish a production SLA. No dedicated endpoint has been provisioned.

## uv and terminal interview

`pyproject.toml` defines a dependency-free uv application; the Python files remain runnable directly. Copy `.env.example` to an ignored `.env` and fill in the provider key locally. `uv run --env-file .env` loads it for the **Python process**; it does not automatically load that file into an `npm run dev` process. Variables already present in the shell take precedence over `.env`, including `NEBIUS_MODEL_ID`.

If an old PowerShell session has the regular Nebius model in its environment, clear that one override before the interview so the tested fast model in `.env` is selected:

```powershell
Remove-Item Env:NEBIUS_MODEL_ID -ErrorAction SilentlyContinue
uv run --env-file .env python grill.py https://github.com/pramodh-bn/conversation-sparring --interview
```

Nebius may return `finish_reason=length` and no answer even with the fast model. The request now sends at most 12 verified candidates, spread across files, and allows 4,096 output tokens; it still requires five verified questions and never grades an incomplete response. A live terminal interview with the fast model generated five cited questions in 3.877 seconds on December 16, 2026, then completed a pinned-commit grading check. The request cap is 15 seconds, so completion under 20 seconds is measured, not guaranteed. Check the active model with `uv run --env-file .env python -c "import os; print(os.getenv('NEBIUS_MODEL_ID'))"` (this prints only the model ID, never the key).

```powershell
Copy-Item .env.example .env  # only if .env does not already exist; edit .env privately
uv run --env-file .env python grill.py https://github.com/pramodh-bn/conversation-sparring --interview
uv run --env-file .env python grill.py https://github.com/pramodh-bn/conversation-sparring --lens backend --interview
uv run --env-file .env python grill.py https://github.com/pramodh-bn/conversation-sparring --provider nexus --interview
uv run --env-file .env python -m unittest discover -s tests -q
uv run --env-file .env python server.py
```

`--interview` asks each of the five questions in the terminal, shows its pinned citation, and reveals expected facts only after all answers. It refetches the same pinned commit before grading and refuses a score if any cited evidence fails. The CLI prints generation stage times and machine time for the evidence recheck and scoring, excluding the time spent typing answers. Press Ctrl+C to stop without a score. Running without `--interview` keeps the JSON output for scripts. No model call is made to judge answers.

`--lens` selects **general**, **backend**, **frontend**, **security**, or **system-design**. The lens changes file ranking, candidate filtering, and the model's question wording, but every scored answer is still tied to one verified source line. Security asks only for control values visible in code and never infers a vulnerability. System-design returns four line-verified facts plus one ungraded reflection prompt, so the score denominator is four.

`--provider` selects **nebius** or **fireworks**, or a demo alias: **shipmas** maps to Nebius and **nexus** maps to Fireworks. Without the flag, `GRILL_MODEL_PROVIDER` decides. The provider only phrases the questions; Python still verifies the cited lines and grades deterministically.

## Run the local web app

Requires Node.js and npm in addition to the Python and Fireworks key above. In two PowerShell windows at the workspace root:

```powershell
# Window 1: the Python API (only binds to your own computer)
python server.py
```

```powershell
# Window 2: the Next.js UI
cd ui
npm install --no-package-lock
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000`, paste a public `https://github.com/owner/repo` URL, and select a lens plus a demo provider: **Shipmas · Nebius** or **Nexus · Fireworks**. The Next server proxies `/api` to Python at `http://127.0.0.1:8000` by default; set `GRILL_API_URL` on the Next process to point it at another trusted backend. Keep provider keys only in the Python process. On Windows, the exported pnpm command might not be available; npm install works with the provided package manifest and does not create a lockfile when run as shown. Run `npx tsc --noEmit` and `npm run build` in `ui` for frontend checks.

The local API uses in-memory sessions and a loopback bind, so this is a **local integration**, not a production deployment recipe. A public deployment needs a persistent or stateless session strategy, separate backend hosting, abuse controls, and explicit approval before publishing or pushing a remote. The hosted deployment is described under [Live demo](#live-demo).

## Fireworks Nexus (Ultra-fast Buildathon)

The Fireworks Buildathon path uses Fireworks Nexus for the coding agent (`nexus codex on`, Nexus Auto) and can also use the Fireworks router at runtime: set `GRILL_MODEL_PROVIDER=fireworks` with `FIREWORKS_API_KEY`; the default router is `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast` (verified live: five verified questions in 1.255s on `conversation-sparring`). See [NEXUS_SUBMISSION.md](NEXUS_SUBMISSION.md) for the 163-character description, Nexus proof steps, and the demo video script.


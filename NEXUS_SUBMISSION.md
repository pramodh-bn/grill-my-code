# Fireworks Ultra-fast Buildathon submission (Fireworks Nexus)

Deadline: **Sun Dec 20, 11:59 PM PST / Mon Dec 21, 2:59 AM ET / Mon Dec 21, 04:59 UTC**. Submissions are open from the HackerSquad dashboard.

## Project description (152 characters, limit 180)

```
Grill Me on My Code: paste a public repo, get five cited questions, graded answers, a branch coach, and real sandbox checks. Built with Fireworks Nexus.
```

## Links

- Public repository: https://github.com/pramodh-bn/grill-my-code
- Live demo: https://asi1.ai/ai/grillmycode (`@grillmycode` in ASI:One)
- Agentverse profile: https://agentverse.ai/agents/details/agent1q2trel9sp570t26zhmc99u467qksvwg5ruhkx8fndgms66as3erxg48tusp/profile

## How Nexus was used

- Codex CLI was routed through Fireworks Nexus for the whole build: `nexus codex on` shows Connection on, Provider Fireworks, Model `auto` (Nexus Auto).
- `nexus codex usage` for this build session (`01a285f9`): 420 calls, 4.79M input / 455K output tokens, across `deepseek-v4p1-flash-1214-ultrafast` (405 calls), `nexus/auto` (3 calls), and `glm-5p3` (12 calls).
- The app also runs on Fireworks at runtime: set `GRILL_MODEL_PROVIDER=fireworks` with `FIREWORKS_API_KEY`; default router `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast`. Verified live on `conversation-sparring`: five verified questions in 1.255s.

## Required Nexus proof (from the builder's account)

1. `nexus status` and `nexus codex status` confirm Codex is on Fireworks with model `auto`.
2. Capture two redacted screenshots from the Nexus dashboard: **Analytics → Usage**, then **Savings**.
3. Explain how Nexus was used (above) and select "I'm ready to submit" on the dashboard.

## Demo video script (human speaker; no AI voiceover)

1. **The problem.** After a 24-hour AI-assisted build, a HackerRank AI interview asked about tolerances, missing-data defaults, and who reviews warnings in code my agents wrote, and I could not explain it. Builders ship code they cannot defend.
2. **Walkthrough.** I built Grill Me on My Code with Codex CLI routed through Fireworks Nexus (`nexus codex on`, Nexus Auto). A public GitHub repo is pinned to a commit, scanned locally for settings and defaults, and the model phrases five questions; Python verifies every cited line. The ASI:One agent presents them as an interactive card, grades numbered answers or form inputs, and runs a branch coach plus real Luxor sandbox checks.
3. **Working demo.** Send `https://github.com/pramodh-bn/conversation-sparring` to `@grillmycode` in ASI:One, fill the answer boxes or reply `1) 30 seconds 2) ...`, show the result card, then send `coach` and answer wrong to show the hint and real Luxor sandbox output. CLI alternative: `uv run --env-file .env python grill.py https://github.com/pramodh-bn/conversation-sparring --interview`.
4. **Favorite Nexus feature.** "My favorite feature about Fireworks Nexus is Nexus Auto: I ran `nexus codex on`, kept working in the same CLI, and 420 calls in one session were routed across fast models without configuring a provider."

## Pre-submit checklist

- [ ] Public repo URL added on HackerSquad
- [ ] 152-character description pasted
- [ ] Demo video recorded with a human speaker covering the four sections
- [ ] Two redacted Nexus screenshots uploaded (Analytics → Usage, Savings)
- [ ] "I'm ready to submit" confirmed, then submit before Mon Dec 21, 04:59 UTC

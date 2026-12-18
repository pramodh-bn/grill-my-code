# Grill Me on My Code — frontend notes

The local Python server in `../../server.py` owns GitHub fetching, fact discovery,
question wording, source-line verification, and scoring. The UI now uses its live
API adapter and the Next rewrite proxies `/api` to `127.0.0.1:8000`. The Fireworks
key remains only in the Python environment. Demo fixtures remain in the source
only for UI labels; preview fixtures and scoring code have been removed.

## Component map

```
app/page.tsx                        → <InterviewApp />
components/grill/
  interview-app.tsx                 state machine: setup → interview → results
  app-header.tsx                    wordmark + global "Demo mode" badge
  session-bar.tsx                   repo · lens · pinned commit · elapsed time
  setup-screen.tsx                  hero, form, side panel (how-it-works / progress / error)
    repo-url-field.tsx              https://github.com/owner/repo input + inline validation
    lens-picker.tsx                 five live lens cards
    provider-picker.tsx             Shipmas/Nebius and Nexus/Fireworks selector
    generation-progress.tsx         fetch / scan / select / verify steps, aria-live
    error-panel.tsx                 one panel per InterviewErrorCode, retry where useful
  interview-screen.tsx              one question at a time, 1/5 bar, Back/Next/Submit
  results-screen.tsx                surfaced / asked, server %, per-question breakdown
  source-citation.tsx               path:line @ commit, redacted until graded
  demo-badge.tsx                    DemoBadge
lib/interview/
  types.ts                          browser ↔ server contract (the source of truth)
  adapter.ts                        startInterview / gradeInterview — the ONLY data entry point
  github.ts                         URL parsing/validation, permalink builder
  lenses.ts                         lens copy + `matchesCli` flag
  providers.ts                      provider copy for demo profiles
```

## Connecting the two backend operations

Both calls live in `lib/interview/adapter.ts` and `server.py` implements them locally:

### `POST /api/interviews`

Request: `StartInterviewRequest` — `{ repoUrl, lens, provider, questionCount: 5 }`

Response: `StartInterviewResponse` —
`{ sessionId, commit, elapsedSeconds, provider, partialScan, questions: [{ id, text, citation, path, line, kind? }] }`

- Must **not** include fact values or scoring keys.
- `lens` is live for `general`, `backend`, `frontend`, `security`, and
  `system-design`. Lens relevance is determined server-side; if a repository has
  fewer than five verified lens facts, return `insufficient_facts` rather than
  silently falling back to general.
- `kind: "reflection"` is optional, ungraded, and only used for Design defense.
- `provider` is `nebius` or `fireworks`; the UI presents them as Shipmas and Nexus demo profiles.
- Live generation is one request. The UI displays an elapsed timer and spinner;
  per-stage progress requires a future event stream. The CLI reports stage timings.

### `POST /api/interviews/:sessionId/grade`

Request body: `{ answers: [{ questionId, text }] }` (reflections are not sent)

Response: `GradeInterviewResponse` — `{ surfaced, asked, score, details: [{ questionId, surfaced, fact, citation }] }`

- Re-fetch source at the pinned commit and recheck every fact before scoring.
- Compute `score` in code; the browser displays it and never recomputes it.

### Errors

Return a non-2xx status with `{ code, message, retryAfterSeconds? }`.
`code` is one of: `invalid_repo`, `rate_limited`, `no_supported_files`,
`insufficient_facts`, `provider_failure`, `session_expired`.
A partially scanned repo is **not** an error: set `partialScan: true`.

### Production boundary

The Python adapter binds only to loopback and holds sessions in memory for an hour.
A hosted deployment must provide shared or stateless session state and rate limiting.
Preview fixtures have been removed from the live app.

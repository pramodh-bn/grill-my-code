"""Local HTTP adapter for the Next UI; the Fireworks key stays in this process."""

from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from grill import Fact, GateError, Question, fetch_sources, parse_repo_scope, run_with_evidence, score_answers

SESSION_TTL = 60 * 60
MAX_SESSIONS = 100
MAX_BODY = 32_768
_sessions: dict[str, "Session"] = {}
_lock = Lock()


@dataclass(frozen=True)
class Session:
    owner: str
    repo: str
    commit: str
    questions: tuple[Question, ...]
    created: float
    prefix: str = ""


def error_for(exc: GateError) -> tuple[int, str]:
    text = str(exc).lower()
    if "rate limit" in text:
        return 429, "rate_limited"
    if "not found" in text or "not public" in text or "repository url" in text or "enter a" in text:
        return 400, "invalid_repo"
    if "no supported" in text:
        return 422, "no_supported_files"
    if "only " in text and ("facts" in text or "questions" in text):
        return 422, "insufficient_facts"
    return 502, "provider_failure"


def start_interview(body: dict) -> dict:
    repo_url = body.get("repoUrl")
    if not isinstance(repo_url, str) or len(repo_url) > 300 or body.get("lens") != "general" or body.get("questionCount") != 5:
        raise ValueError("Enter a public repository URL and select the General lens (five questions).")
    owner, repo, prefix = parse_repo_scope(repo_url)
    result, sources = run_with_evidence(repo_url)
    questions = tuple(
        Question(item["question"], Fact(item["id"], item["path"], item["line"], item["value"],
                                        sources[item["path"]].splitlines()[item["line"] - 1], ""), item["citation"])
        for item in result["questions"]
    )
    session_id = secrets.token_urlsafe(32)
    now = monotonic()
    with _lock:
        for key, session in list(_sessions.items()):
            if now - session.created >= SESSION_TTL:
                del _sessions[key]
        if len(_sessions) >= MAX_SESSIONS:
            del _sessions[next(iter(_sessions))]
        _sessions[session_id] = Session(owner, repo, result["commit"], questions, now, prefix)
    return {
        "sessionId": session_id,
        "commit": result["commit"],
        "elapsedSeconds": result["seconds"]["total"],
        **({"modelRun": result["model_run"]} if "model_run" in result else {}),
        "partialScan": result["partial_scan"],
        "questions": [{"id": q.fact.id, "text": q.text, "path": q.fact.path, "line": q.fact.line,
                       "citation": {"label": f"{q.fact.path}:{q.fact.line}", "url": q.url}, "kind": "fact"} for q in questions],
    }


def grade_interview(session_id: str, body: dict) -> dict:
    with _lock:
        session = _sessions.get(session_id)
    if session is None or monotonic() - session.created >= SESSION_TTL:
        raise LookupError("This interview has expired. Start a new one.")
    answers = body.get("answers")
    if not isinstance(answers, list) or len(answers) > 5 or any(
        not isinstance(item, dict) or not isinstance(item.get("questionId"), str)
        or not isinstance(item.get("text"), str) or len(item["text"]) > 5000 for item in answers
    ):
        raise ValueError("Send up to five answers, each with a question ID and text (up to 5000 characters).")
    if len({item["questionId"] for item in answers}) != len(answers) or any(
        item["questionId"] not in {q.fact.id for q in session.questions} for item in answers
    ):
        raise ValueError("Answer IDs must be unique and belong to this interview.")
    if session.prefix:
        commit, sources, _ = fetch_sources(session.owner, session.repo, pinned_commit=session.commit, prefix=session.prefix)
    else:
        commit, sources, _ = fetch_sources(session.owner, session.repo, pinned_commit=session.commit)
    if commit != session.commit:
        raise GateError("Pinned commit changed; cannot score.")
    result = score_answers(list(session.questions), {a["questionId"]: a["text"] for a in answers}, sources)
    return {"surfaced": result["surfaced"], "asked": result["asked"], "score": result["score"],
            "details": [{"questionId": q.fact.id, "surfaced": detail["surfaced"], "fact": q.fact.value,
                         "citation": {"label": f"{q.fact.path}:{q.fact.line}", "url": q.url}}
                        for q, detail in zip(session.questions, result["details"])]}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        grade = re.fullmatch(r"/api/interviews/([A-Za-z0-9_-]{20,100})/grade", path)
        if path != "/api/interviews" and grade is None:
            self.send_json(404, {"code": "invalid_repo", "message": "Unknown endpoint."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > MAX_BODY or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Send a JSON request within 32 KB.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Send a JSON object.")
            result = grade_interview(grade.group(1), body) if grade else start_interview(body)
            self.send_json(200, result)
        except LookupError as exc:
            self.send_json(410, {"code": "session_expired", "message": str(exc)})
        except ValueError as exc:
            self.send_json(400, {"code": "invalid_repo", "message": str(exc)})
        except GateError as exc:
            status, code = error_for(exc)
            self.send_json(status, {"code": code, "message": str(exc)})
        except (OSError, KeyError, IndexError, TypeError):
            self.send_json(502, {"code": "provider_failure", "message": "Could not prepare the interview. Try again."})

    def send_json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    port = int(os.environ.get("GRILL_API_PORT", "8000"))
    print(f"Local interview API on http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

"""Local HTTP adapter for the Next UI; the Fireworks key stays in this process."""

from __future__ import annotations

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
import socket
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from grill import (Fact, GateError, LENS_IDS, Question, fetch_sources, normalize_provider,
                  parse_repo_scope, run_with_evidence, score_answers)
import limits
import luxor_sandbox

SESSION_TTL = 60 * 60
MAX_SESSIONS = 100
MAX_BODY = 32_768
_sessions: dict[str, "Session"] = {}
_lock = Lock()
_limiter = limits.Limiter()


@dataclass(frozen=True)
class Session:
    owner: str
    repo: str
    commit: str
    questions: tuple[Question, ...]
    created: float
    prefix: str = ""
    sources: dict[str, str] = field(default_factory=dict)
    lens: str = "general"
    provider: str = "nebius"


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
    lens = body.get("lens")
    provider = body.get("provider")
    if (not isinstance(repo_url, str) or len(repo_url) > 300 or lens not in LENS_IDS
            or body.get("questionCount") != 5):
        raise ValueError("Enter a public repository URL and select a supported lens (five questions).")
    try:
        provider = normalize_provider(provider)
    except GateError as exc:
        raise ValueError(str(exc)) from exc
    owner, repo, prefix = parse_repo_scope(repo_url)
    result, sources = run_with_evidence(repo_url, lens, provider)
    questions = tuple(
        Question(item["question"], Fact(item["id"], item["path"], item["line"], item["value"],
                                        sources[item["path"]].splitlines()[item["line"] - 1], ""),
                 item["citation"], item.get("kind", "fact"))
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
        _sessions[session_id] = Session(owner, repo, result["commit"], questions, now, prefix, sources, lens, provider)
    return {
        "sessionId": session_id,
        "commit": result["commit"],
        "elapsedSeconds": result["seconds"]["total"],
        **({"modelRun": result["model_run"]} if "model_run" in result else {}),
        "partialScan": result["partial_scan"],
        "provider": provider,
        "questions": [{"id": q.fact.id, "text": q.text, "path": q.fact.path, "line": q.fact.line,
                       "citation": {"label": f"{q.fact.path}:{q.fact.line}", "url": q.url}, "kind": q.kind}
                      for q in questions],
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
    fact_ids = {q.fact.id for q in session.questions if q.kind == "fact"}
    if len({item["questionId"] for item in answers}) != len(answers) or any(
        item["questionId"] not in fact_ids for item in answers
    ):
        raise ValueError("Answer IDs must be unique and belong to this interview.")
    if session.prefix:
        commit, sources, _ = fetch_sources(session.owner, session.repo, pinned_commit=session.commit,
                                           prefix=session.prefix, lens=session.lens)
    else:
        commit, sources, _ = fetch_sources(session.owner, session.repo, pinned_commit=session.commit, lens=session.lens)
    if commit != session.commit:
        raise GateError("Pinned commit changed; cannot score.")
    result = score_answers(list(session.questions), {a["questionId"]: a["text"] for a in answers}, sources)
    fact_questions = [q for q in session.questions if q.kind == "fact"]
    return {"surfaced": result["surfaced"], "asked": result["asked"], "score": result["score"],
            "details": [{"questionId": q.fact.id, "surfaced": detail["surfaced"], "fact": q.fact.value,
                         "citation": {"label": f"{q.fact.path}:{q.fact.line}", "url": q.url}}
                        for q, detail in zip(fact_questions, result["details"])]}


def run_sandbox(session_id: str) -> dict:
    """Run the pinned repository check in a fresh Luxor Sandbox VM."""
    session = _get_session(session_id)
    return luxor_sandbox.run_pinned_check(session.owner, session.repo, session.commit, {})


def _get_session(session_id: str) -> Session:
    with _lock:
        session = _sessions.get(session_id)
    if session is None or monotonic() - session.created >= SESSION_TTL:
        raise LookupError("This interview has expired. Start a new one.")
    return session


def list_files(session_id: str) -> dict:
    """List the scanned snapshot files for the in-app codebase viewer."""
    session = _get_session(session_id)
    cited: dict[str, list[int]] = {}
    for question in session.questions:
        cited.setdefault(question.fact.path, []).append(question.fact.line)
    files = [
        {"path": path, "lines": len(content.splitlines()), "citedLines": sorted(set(cited.get(path, [])))}
        for path, content in sorted(session.sources.items())
    ]
    return {"commit": session.commit, "files": files}


def read_file(session_id: str, path: str) -> dict:
    """Return one file from the pinned snapshot, with its cited lines."""
    session = _get_session(session_id)
    if path not in session.sources:
        raise ValueError("That file is not part of this interview snapshot.")
    cited = sorted({question.fact.line for question in session.questions if question.fact.path == path})
    return {"path": path, "commit": session.commit, "content": session.sources[path], "citedLines": cited}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        files = re.fullmatch(r"/api/interviews/([A-Za-z0-9_-]{20,100})/files", parsed.path)
        single = re.fullmatch(r"/api/interviews/([A-Za-z0-9_-]{20,100})/file", parsed.path)
        try:
            if files:
                self.send_json(200, list_files(files.group(1)))
            elif single:
                query = dict(part.split("=", 1) for part in parsed.query.split("&") if "=" in part)
                from urllib.parse import unquote
                self.send_json(200, read_file(single.group(1), unquote(query.get("path", ""))))
            else:
                self.send_json(404, {"code": "invalid_repo", "message": "Unknown endpoint."})
        except LookupError as exc:
            self.send_json(410, {"code": "session_expired", "message": str(exc)})
        except ValueError as exc:
            self.send_json(400, {"code": "invalid_repo", "message": str(exc)})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        grade = re.fullmatch(r"/api/interviews/([A-Za-z0-9_-]{20,100})/grade", path)
        sandbox = re.fullmatch(r"/api/interviews/([A-Za-z0-9_-]{20,100})/sandbox", path)
        if path != "/api/interviews" and grade is None and sandbox is None:
            self.send_json(404, {"code": "invalid_repo", "message": "Unknown endpoint."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if sandbox and size == 0:
                body = {}
            else:
                if size < 1 or size > MAX_BODY or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    raise ValueError("Send a JSON request within 32 KB.")
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError("Send a JSON object.")
            action = "sandbox" if sandbox else None if grade else "interview"
            if action and not _limiter.allow(limits.buckets(action, self.client_id())):
                self.send_json(429, {"code": "rate_limited",
                                     "message": "Usage limit reached for this demo. Try again later."})
                return
            result = (grade_interview(grade.group(1), body) if grade
                      else run_sandbox(sandbox.group(1)) if sandbox else start_interview(body))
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

    def client_id(self) -> str:
        # Behind the UI proxy the socket address is the proxy, so prefer forwarded headers.
        # They can be spoofed; the daily site-wide cap is the backstop.
        forwarded = self.headers.get("X-Real-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0]
        return forwarded.strip()[:64] or self.client_address[0]

    def send_json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class DualStackServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


if __name__ == "__main__":
    host = os.environ.get("GRILL_API_HOST", "127.0.0.1")
    port = int(os.environ.get("GRILL_API_PORT", "8000"))
    print(f"Interview API on {host} port {port}", flush=True)
    (DualStackServer if ":" in host else ThreadingHTTPServer)((host, port), Handler).serve_forever()

"""Optional Luxor Sandbox execution for the Fetch.ai agent.

Runs one bounded check command against a pinned public GitHub commit inside a
disposable Luxor Linux VM, returns the real command, exit status, duration, and
bounded output, and always terminates the session. No API credentials are
passed into the guest.
"""

from __future__ import annotations

import base64
import os
from time import monotonic
import zlib

MAX_OUTPUT_CHARS = 1200
SANDBOX_TIMEOUT_SECONDS = 60
COMMAND_TIMEOUT_SECONDS = 25
MAX_ARCHIVE_BYTES = 5_000_000


def configured() -> bool:
    """Luxor only accepts keys that start with lx_ or tk_."""
    return os.environ.get("LUXOR_API_KEY", "").startswith(("lx_", "tk_"))


def test_command(sources: dict[str, str]) -> str:
    """Pick one supported check for the detected stack."""
    paths = list(sources)
    if any(path.startswith("tests/") and path.endswith(".py") for path in paths):
        return "python3 -m unittest discover -s tests -q"
    if any(path.endswith(".rs") for path in paths):
        return "cargo test --quiet"
    if any(path.endswith((".ts", ".tsx", ".js", ".jsx")) for path in paths):
        return "npm test --if-present"
    if any(path.endswith(".go") for path in paths):
        return "go test ./..."
    return "python3 -m compileall -q ."


def build_script(owner: str, repo: str, commit: str, command: str) -> str:
    return (
        "set -u\n"
        f"curl -fsSL --max-filesize {MAX_ARCHIVE_BYTES} -o /tmp/repo.tar.gz "
        f"https://codeload.github.com/{owner}/{repo}/tar.gz/{commit} || exit 91\n"
        "mkdir -p /tmp/repo && tar -xzf /tmp/repo.tar.gz -C /tmp/repo --strip-components=1 || exit 92\n"
        "cd /tmp/repo || exit 93\n"
        f"timeout {COMMAND_TIMEOUT_SECONDS} {command}\n"
    )


def run_pinned_check(owner: str, repo: str, commit: str, sources: dict[str, str]) -> dict:
    """Run one bounded check in a fresh Luxor Sandbox and return real evidence."""
    if not configured():
        return {"ran": False, "reason": "LUXOR_API_KEY is not configured on this server."}
    try:
        from luxor_ai import CommandTimeoutError, Sandbox
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor SDK is unavailable: {exc}"}
    command = test_command(sources)
    script = build_script(owner, repo, commit, command)
    started = monotonic()
    try:
        with Sandbox.create(name="grill-check", cpu_cores=2, memory_mb=4096) as sb:
            result = sb.exec("bash", "-lc", script, timeout=SANDBOX_TIMEOUT_SECONDS)
    except CommandTimeoutError:
        return {
            "ran": True, "command": command, "commit": commit, "exitCode": None, "timedOut": True,
            "durationSeconds": round(monotonic() - started, 2), "stdout": "",
            "stderr": f"Luxor command exceeded {SANDBOX_TIMEOUT_SECONDS}s.",
        }
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor sandbox failed: {exc}"}
    return {
        "ran": True,
        "command": command,
        "commit": commit,
        "exitCode": result.exit_code,
        "ok": result.exit_code == 0,
        "durationSeconds": round(monotonic() - started, 2),
        "stdout": (getattr(result, "stdout_text", "") or "")[-MAX_OUTPUT_CHARS:],
        "stderr": (getattr(result, "stderr_text", "") or "")[-MAX_OUTPUT_CHARS:],
    }


def format_result(result: dict) -> str:
    if not result.get("ran"):
        return f"Luxor sandbox: not run ({result.get('reason', 'unavailable')})."
    status = "timed out" if result.get("timedOut") else f"exit {result['exitCode']}"
    where = ("on prototype server.py" if result.get("commit") == "local"
             else f"at commit {result['commit'][:7]}")
    lines = [
        f"Luxor sandbox check {where}: {status} in {result['durationSeconds']}s.",
        f"Command: {result['command']}",
    ]
    output = (result.get("stdout") or "").strip() or (result.get("stderr") or "").strip()
    if output:
        lines.append("Output: " + output[-500:].replace("\r", ""))
    return "\n".join(lines)


SESSION_HARNESS = (
    "import sys, time\n"
    "sys.path.insert(0, '/tmp/proto')\n"
    "import server\n"
    "sid = 'demo'\n"
    "server._sessions[sid] = server.Session('o', 'r', 'c' * 40, (), time.monotonic() - 3600)\n"
    "try:\n"
    "    server.grade_interview(sid, {'answers': []})\n"
    "    print('at_3600: grading_started')\n"
    "except LookupError as exc:\n"
    "    print('at_3600: expired ->', exc)\n"
    "try:\n"
    "    server.grade_interview('missing-id', {'answers': []})\n"
    "    print('missing_id: grading_started')\n"
    "except LookupError as exc:\n"
    "    print('missing_id: expired ->', exc)\n"
)


def build_files_script(files: dict[str, str], harness: str) -> str:
    """Upload compressed Python files into the guest and run the harness."""
    payload = {name: base64.b64encode(zlib.compress(content.encode("utf-8"))).decode("ascii")
               for name, content in files.items()}
    return (
        "python3 - <<'PY'\n"
        "import base64, os, zlib\n"
        "os.makedirs('/tmp/proto', exist_ok=True)\n"
        f"files = {payload!r}\n"
        "for name, data in files.items():\n"
        "    open('/tmp/proto/' + name, 'wb').write(zlib.decompress(base64.b64decode(data)))\n"
        "PY\n"
        "cd /tmp/proto && python3 - <<'PY'\n" + harness + "\nPY\n"
    )


def run_session_boundary_check(files: dict[str, str]) -> dict:
    """Run the prototype's real server.py boundary cases in a Luxor VM."""
    if not configured():
        return {"ran": False, "reason": "LUXOR_API_KEY is not configured on this server."}
    try:
        from luxor_ai import CommandTimeoutError, Sandbox
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor SDK is unavailable: {exc}"}
    script = build_files_script(files, SESSION_HARNESS)
    command = "python3 harness on real server.py (at 3600s, missing session ID)"
    started = monotonic()
    try:
        with Sandbox.create(name="grill-coach", cpu_cores=2, memory_mb=4096) as sb:
            result = sb.exec("bash", "-lc", script, timeout=SANDBOX_TIMEOUT_SECONDS)
    except CommandTimeoutError:
        return {
            "ran": True, "command": command, "commit": "local", "exitCode": None, "timedOut": True,
            "durationSeconds": round(monotonic() - started, 2), "stdout": "",
            "stderr": f"Luxor command exceeded {SANDBOX_TIMEOUT_SECONDS}s.",
        }
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor sandbox failed: {exc}"}
    return {
        "ran": True,
        "command": command,
        "commit": "local",
        "exitCode": result.exit_code,
        "ok": result.exit_code == 0,
        "durationSeconds": round(monotonic() - started, 2),
        "stdout": (getattr(result, "stdout_text", "") or "")[-MAX_OUTPUT_CHARS:],
        "stderr": (getattr(result, "stderr_text", "") or "")[-MAX_OUTPUT_CHARS:],
    }

"""Optional Luxor Sandbox execution for the Fetch.ai agent.

Runs one bounded check command against a pinned public GitHub commit inside a
disposable Luxor Linux VM, returns the real command, exit status, duration, and
bounded output, and always terminates the session. No API credentials are
passed into the guest.
"""

from __future__ import annotations

import base64
import os
import re
from time import monotonic
import zlib

MAX_OUTPUT_CHARS = 1200
SANDBOX_TIMEOUT_SECONDS = 90
COMMAND_TIMEOUT_SECONDS = 25
INSTALL_TIMEOUT_SECONDS = 45
MAX_ARCHIVE_BYTES = 25_000_000
EXIT_REASONS = {
    91: "download failed or the archive exceeded the 25 MB cap",
    92: "archive extraction failed",
    93: "repository directory was missing after extraction",
    94: "no supported build or test command was detected",
    95: "dependency install from requirements.txt failed or timed out",
    124: "command timed out after 25 seconds",
    127: "command was not found in the VM image",
}


def configured() -> bool:
    """Luxor only accepts keys that start with lx_ or tk_."""
    return os.environ.get("LUXOR_API_KEY", "").startswith(("lx_", "tk_"))


def build_pinned_script(owner: str, repo: str, commit: str) -> str:
    """Detect the stack inside the VM from the extracted archive, then run one check."""
    return (
        "set -u\n"
        f"curl -fsSL --max-filesize {MAX_ARCHIVE_BYTES} -o /tmp/repo.tar.gz "
        f"https://codeload.github.com/{owner}/{repo}/tar.gz/{commit} || exit 91\n"
        "mkdir -p /tmp/repo && tar -xzf /tmp/repo.tar.gz -C /tmp/repo --strip-components=1 || exit 92\n"
        "cd /tmp/repo || exit 93\n"
        "if [ -f requirements.txt ]; then\n"
        "  echo 'GRILL_INSTALL: pip install -r requirements.txt'\n"
        f"  timeout {INSTALL_TIMEOUT_SECONDS} python3 -m pip install -q -r requirements.txt || exit 95\n"
        "fi\n"
        "if ls tests/*.py >/dev/null 2>&1; then\n"
        "  TESTDIR=tests\n"
        "elif ls test/*.py >/dev/null 2>&1; then\n"
        "  TESTDIR=test\n"
        "fi\n"
        "if [ -n \"${TESTDIR:-}\" ]; then\n"
        "  if python3 -m pytest --version >/dev/null 2>&1; then\n"
        "    CMD='python3 -m pytest -q'\n"
        "  else\n"
        "    CMD=\"python3 -m unittest discover -s $TESTDIR -q\"\n"
        "  fi\n"
        "elif [ -f Cargo.toml ]; then\n"
        "  CMD='cargo test --quiet'\n"
        "elif [ -f package.json ]; then\n"
        "  CMD='npm test --if-present'\n"
        "elif [ -f go.mod ]; then\n"
        "  CMD='go test ./...'\n"
        "elif find . -maxdepth 4 -name '*.py' -print -quit | grep -q .; then\n"
        "  CMD='python3 -m compileall -q .'\n"
        "else\n"
        "  echo GRILL_NO_COMMAND\n"
        "  exit 94\n"
        "fi\n"
        "echo \"GRILL_COMMAND: $CMD\"\n"
        f"timeout {COMMAND_TIMEOUT_SECONDS} $CMD\n"
    )


def run_pinned_check(owner: str, repo: str, commit: str, sources: dict[str, str]) -> dict:
    """Run one bounded check in a fresh Luxor Sandbox and return real evidence."""
    if not configured():
        return {"ran": False, "reason": "LUXOR_API_KEY is not configured on this server."}
    try:
        from luxor_ai import CommandTimeoutError, Sandbox
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor SDK is unavailable: {exc}"}
    script = build_pinned_script(owner, repo, commit)
    started = monotonic()
    try:
        with Sandbox.create(name="grill-check", cpu_cores=2, memory_mb=4096) as sb:
            result = sb.exec("bash", "-lc", script, timeout=SANDBOX_TIMEOUT_SECONDS)
    except CommandTimeoutError:
        return {
            "ran": True, "command": "auto-detected in Luxor VM", "commit": commit, "exitCode": None, "timedOut": True,
            "durationSeconds": round(monotonic() - started, 2), "stdout": "",
            "stderr": f"Luxor command exceeded {SANDBOX_TIMEOUT_SECONDS}s.",
        }
    except Exception as exc:
        return {"ran": False, "reason": f"Luxor sandbox failed: {exc}"}
    stdout = (getattr(result, "stdout_text", "") or "")[-MAX_OUTPUT_CHARS:]
    command = "auto-detected in Luxor VM"
    for line in stdout.splitlines():
        if line.startswith("GRILL_COMMAND: "):
            command = line[len("GRILL_COMMAND: "):].strip()
    return {
        "ran": True,
        "command": command,
        "commit": commit,
        "exitCode": result.exit_code,
        "ok": result.exit_code == 0,
        "durationSeconds": round(monotonic() - started, 2),
        "stdout": stdout,
        "stderr": (getattr(result, "stderr_text", "") or "")[-MAX_OUTPUT_CHARS:],
    }


def format_result(result: dict) -> str:
    if not result.get("ran"):
        return f"Luxor sandbox: not run ({result.get('reason', 'unavailable')})."
    if result.get("commit") == "local":
        status = "timed out" if result.get("timedOut") else f"exit {result['exitCode']}"
        lines = [
            f"Luxor sandbox check on prototype server.py: {status} in {result['durationSeconds']}s.",
            f"Command: {result['command']}",
        ]
        stdout = "\n".join(
            line for line in (result.get("stdout") or "").splitlines() if not line.startswith("GRILL_COMMAND: ")
        ).strip()
        stderr = (result.get("stderr") or "").strip()
        output = "\n".join(part for part in (stdout, stderr) if part)
        if output:
            lines.append("Output:\n" + output[-500:].replace("\r", ""))
        return "\n".join(lines)
    return _format_pinned(result)


def _clean_output(stdout: str, stderr: str) -> str:
    lines = []
    for line in (stdout + "\n" + stderr).splitlines():
        text = line.strip()
        if not text or text.startswith("GRILL_COMMAND:") or set(text) <= {"-"}:
            continue
        if re.match(r"^\d+\.\d+\.\d+\.\d+ - - \[", text):
            continue
        lines.append(text)
    return " | ".join(lines[-6:])[:400]


def _format_pinned(result: dict) -> str:
    duration = result["durationSeconds"]
    command = result["command"]
    stdout = result.get("stdout") or ""
    stderr = result.get("stderr") or ""
    combined = stdout + "\n" + stderr
    tests = re.search(r"Ran (\d+) tests?", combined)
    where = f"at commit {result['commit'][:7]}"
    if result.get("timedOut"):
        summary = f"Luxor sandbox check timed out after {duration}s ({where})."
    elif result.get("exitCode") == 0:
        if tests:
            summary = (f"Luxor sandbox check passed: ran {tests.group(1)} repository tests in a fresh VM "
                       f"({duration}s, exit 0, {where}).")
        else:
            summary = (f"Luxor sandbox check passed: {command} completed in a fresh VM "
                       f"({duration}s, exit 0, {where}).")
    else:
        code = result.get("exitCode")
        reason = EXIT_REASONS.get(code, "")
        if "ModuleNotFoundError" in combined:
            reason = "a Python dependency is missing in the VM image"
        elif not reason:
            reason = f"{command} failed"
        summary = f"Luxor sandbox check failed (exit {code}, {duration}s, {where}): {reason}."
    lines = [summary, f"Command: {command}"]
    cleaned = _clean_output(stdout, stderr)
    if cleaned:
        lines.append(f"Output: {cleaned}")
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

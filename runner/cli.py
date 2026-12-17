"""Invoke the AI CLIs (Claude Code and Codex) and translate their events into a readable log.

They never get a shell, file reading, the user's MCP servers or personal configuration. Extra
tools are given on each call.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from system import ROOT

WAIT_SERVER = ROOT / "runner" / "wait_mcp.py"
LOGIN_CHECKS = {
    "claude": (["auth", "status"], "claude auth login"),
    "codex": (["login", "status"], "codex login"),
}


NPM_SCOPES = {"claude": "@anthropic-ai", "codex": "@openai"}


class Failure(Exception):
    """Error shown to the user as is."""


def clean_env() -> dict[str, str]:
    """If the app was started from a Claude Code session, keep the new run from being treated as
    part of it. Does not affect authentication."""
    foreign = {"CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT"}
    return {k: v for k, v in os.environ.items() if k not in foreign} | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def locate(provider: str) -> str | None:
    """Path of the program. On Windows, npm installs a `.cmd` that goes through cmd.exe, which alters
    argument quoting: the real executable behind it is looked up instead."""
    path = shutil.which(provider)
    if not path or Path(path).suffix.lower() not in (".cmd", ".bat"):
        return path
    packages = Path(path).parent / "node_modules" / NPM_SCOPES[provider]
    executable = next(packages.rglob(f"{provider}.exe"), None)
    if not executable:
        raise Failure(f"Could not find the '{provider}' executable. Install it with its Windows installer.")
    return str(executable)


def check(provider: str) -> str:
    """Path of the CLI, if it is installed and logged in."""
    if provider not in LOGIN_CHECKS:
        raise Failure(f"Unsupported provider: '{provider}'. Use claude or codex.")
    path = locate(provider)
    if not path:
        raise Failure(f"The '{provider}' CLI is not installed or is not in the PATH.")
    status, login = LOGIN_CHECKS[provider]
    r = subprocess.run([path, *status], env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if r.returncode != 0:
        raise Failure(f"The '{provider}' CLI is not logged in. Run: {login}")
    return path


def diagnose() -> dict[str, Any]:
    """Which agents are installed and whether they are logged in. Uses no quota."""
    agents = {}
    for provider, (status, _) in LOGIN_CHECKS.items():
        data: dict[str, Any] = {"version": None, "logged_in": False, "problem": None}
        agents[provider] = data
        try:
            if not (path := locate(provider)):
                continue
            options = {"env": clean_env(), "stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 30}
            version = subprocess.run([path, "--version"], check=False, **options)
            text = version.stdout.decode("utf-8", "replace")
            number = re.search(r"\d+(\.\d+)+", text)
            if version.returncode != 0 or not text.strip():
                data["problem"] = f"It is installed, but cannot be run (code {version.returncode})."
                continue
            data["version"] = number[0] if number else one_line(text).strip()[:60]
            data["logged_in"] = subprocess.run([path, *status], check=False, **options).returncode == 0
        except Failure as exc:
            data["problem"] = str(exc)
        except subprocess.TimeoutExpired:
            data["problem"] = "It does not respond. Run it once from a terminal to see what happens."
        except OSError as exc:
            data["problem"] = f"Cannot run it: {exc}"
    os_name = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    return {"os": os_name, "agents": agents}


def check_model(model: str) -> str:
    """Empty means the default of the CLI or the external AI."""
    if model and not re.fullmatch(r"[A-Za-z0-9@][\[\]A-Za-z0-9._:/@-]{0,119}", model):
        raise Failure("Invalid model name.")
    return model


# --- Web access -------------------------------------------------------------


def _web(provider: str, claude_permissions: str) -> list[str]:
    """With web access they also get `wait`, a 10 s pause for rate limits (429)."""
    if provider == "codex":
        # It cannot restrict domains: it queries an indexed copy, not the websites.
        # A JSON string is also a valid TOML string, with Windows backslashes escaped.
        return [
            "--config", "web_search=live",
            "--config", f"mcp_servers.wait.command={json.dumps(sys.executable)}",
            "--config", f"mcp_servers.wait.args={json.dumps([str(WAIT_SERVER)])}",
        ]  # fmt: skip
    # --safe-mode would disable every MCP server: equivalent options isolate it instead.
    server = {"mcpServers": {"wait": {"command": sys.executable, "args": [str(WAIT_SERVER)]}}}
    return [
        "--restricted", "--setting-sources", "", "--disable-slash-commands",
        "--mcp-config", json.dumps(server),
        "--tools", "WebSearch,WebFetch",
        "--allowedTools", f"WebSearch,mcp__wait__wait,{claude_permissions}",
        "--disallowedTools", "WebFetch(domain:localhost),WebFetch(domain:127.0.0.1)",
    ]  # fmt: skip


def limited_web(provider: str, domains: Iterable[str]) -> list[str]:
    """Claude will only be able to open these websites and their subdomains."""
    permissions = []
    for domain in domains:
        if not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}", domain):
            raise Failure(f"Invalid domain: {domain}")
        permissions += [f"WebFetch(domain:{domain})", f"WebFetch(domain:*.{domain})"]
    if not permissions:
        raise Failure("There is no portal to search.")
    return _web(provider, ",".join(permissions))


def open_web(provider: str) -> list[str]:
    """Only for tasks that receive no personal data."""
    return _web(provider, "WebFetch")


def no_web(provider: str) -> list[str]:
    return ["--config", "web_search=disabled"] if provider == "codex" else ["--safe-mode", "--tools", ""]


# --- Execution -------------------------------------------------------------------


def _command(provider: str, schema: Path, run_dir: Path, extra: list[str]) -> list[str]:
    if provider == "claude":
        return [
            "--print",
            "--strict-mcp-config", "--no-session-persistence",
            "--permission-mode", "dontAsk",
            "--output-format", "stream-json", "--verbose",
            "--json-schema", json.dumps(json.loads(schema.read_text("utf-8")), ensure_ascii=False),
            *extra,
        ]  # fmt: skip
    return [
        "exec",
        "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
        "--sandbox", "read-only",
        "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps", "--disable", "plugins",
        "--config", "approval_policy=never",
        "--output-schema", str(schema), "--output-last-message", str(run_dir / "output.json"),
        "--json", *extra, "-",
    ]  # fmt: skip


def _input_with_images(prompt: str, images: list[Path]) -> str:
    """Claude input message. Images go inside it: the agent cannot read files."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    for image in images:
        data = base64.b64encode(image.read_bytes()).decode()
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}}, ensure_ascii=False)


def run(
    provider: str,
    prompt: str,
    schema: Path,
    run_dir: Path,
    extra: list[str],
    model: str = "",
    images: list[Path] | None = None,
) -> Any:
    """Run the CLI, show its progress and return the answer, or None if it is not JSON.

    Leaves the prompt, the events and stderr in `run_dir` to diagnose failures.
    """
    path = locate(provider) or provider
    output = run_dir / "output.json"
    input_file = run_dir / "prompt.md"
    input_file.write_text(prompt, "utf-8", newline="\n")
    if model:
        extra = ["--model", model, *extra]
    if images and provider == "claude":
        input_file = run_dir / "input.jsonl"
        input_file.write_text(_input_with_images(prompt, images) + "\n", "utf-8", newline="\n")
        extra = ["--input-format", "stream-json", *extra]
    elif images:
        extra = [*(f"--image={i}" for i in images), *extra]

    version = subprocess.run(
        [path, "--version"], env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    ).stdout.strip()  # fmt: skip
    print(f"[start] Launching {version.splitlines()[0] if version else provider}, model {model or 'default'}")

    error = None
    stderr = run_dir / "stderr.log"
    with (
        open(input_file, "rb") as stdin,
        open(stderr, "wb") as failures,
        open(run_dir / "events.jsonl", "w", encoding="utf-8", newline="\n") as events,
        subprocess.Popen(
            [path, *_command(provider, schema, run_dir, extra)],
            cwd=run_dir / "workdir", env=clean_env(), stdin=stdin, stdout=subprocess.PIPE, stderr=failures,
            text=True, encoding="utf-8", errors="replace",
        ) as process,
    ):  # fmt: skip
        for line in process.stdout:  # type: ignore[union-attr]
            events.write(line)
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            try:
                for text in _LOGGERS[provider](event):
                    print(text)
            except (AttributeError, KeyError, TypeError) as exc:
                # The format changes between CLI versions: a log detail must not stop the work.
                print(f"[warning] Could not show a {provider} event: {one_line(exc)}")
            if provider == "codex" and event.get("type") == "turn.failed":
                error = event["error"]["message"]
            if provider == "claude" and event.get("type") == "result":
                if event.get("is_error") or event.get("subtype") != "success":
                    error = event.get("result") or event.get("subtype")
                if event.get("structured_output") is not None:
                    output.write_text(json.dumps(event["structured_output"], ensure_ascii=False), "utf-8")

    lines = stderr.read_text("utf-8", errors="replace").splitlines()
    for line in lines[-50:]:
        print(f"[stderr] {line}")
    if process.returncode != 0 or error:
        reason = error or (lines[-1] if lines else "")
        raise Failure(f"{provider} exited with code {process.returncode}: {one_line(reason)}")
    try:
        return json.loads(output.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def used_tool(run_dir: Path, tool: str) -> bool:
    """Whether Claude called that tool during the run and it did not fail."""
    calls, failed = set(), set()
    for line in (run_dir / "events.jsonl").read_text("utf-8").splitlines():
        try:
            content = json.loads(line)["message"]["content"]
        except (ValueError, KeyError, TypeError):
            continue
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == tool:
                calls.add(part.get("id"))
            elif part.get("type") == "tool_result" and part.get("is_error"):
                failed.add(part.get("tool_use_id"))
    return bool(calls - failed)


# --- Readable log ------------------------------------------------------------


def one_line(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text))


def _short(text: Any) -> str:
    return one_line(text or "")[:500]


def _paragraphs(text: str) -> Iterator[str]:
    return (f"[agent] {line[:1000]}" for line in text.split("\n") if line.strip())


WAITING = "[wait] The portal limits requests: pausing for 10 seconds"
CHROME = "mcp__claude-in-chrome__"
# The web UI shows a notice while this is the last line.
CHOOSE_CHROME = "[choose] Several Chrome browsers are connected: click «Connect» on the one you want to use"
_WARNING = re.compile(r"Browser extension is not|The server returned HTTP|Error|<tool_use_error>")


def _claude_log(event: dict) -> Iterator[str]:
    kind = event.get("type")
    if kind == "system" and event.get("subtype") == "init":
        yield f"[start] Claude Code, model {event.get('model')}"
        return
    if kind == "system" and event.get("subtype") == "permission_denied":
        yield f"[warning] Tool not allowed: {_short(event.get('tool_name')).removeprefix(CHROME)}"
        return
    message = event.get("message")  # a plain string in other events
    content = message.get("content") if isinstance(message, dict) else None
    if kind not in ("assistant", "user") or not isinstance(content, list):
        return
    for part in content:
        if not isinstance(part, dict):  # loose text
            continue
        part_type, name, data = part.get("type"), part.get("name", ""), part.get("input") or {}
        if kind == "user":
            if part_type == "tool_result":
                text = part.get("content") or ""
                if isinstance(text, list):
                    text = " ".join(t if isinstance(t, str) else t.get("text") or "" for t in text)
                if _WARNING.match(str(text)):
                    yield f"[warning] {_short(text)}"
        elif part_type == "text":
            yield from _paragraphs(part["text"])
        elif part_type != "tool_use":
            continue
        elif name == "WebSearch":
            yield f"[search] {_short(data.get('query'))}"
        elif name == "WebFetch":
            yield f"[open] {_short(data.get('url'))}"
        elif name == "mcp__wait__wait":
            yield WAITING
        elif name == f"{CHROME}switch_browser":
            yield CHOOSE_CHROME
        elif name.startswith(CHROME):
            detail = data.get("url") or data.get("action") or data.get("query")
            yield f"[chrome] {name.removeprefix(CHROME)} {_short(detail)}"


def _codex_log(event: dict) -> Iterator[str]:
    kind, item = event.get("type"), event.get("item") or {}
    item_type = item.get("type")
    if kind == "thread.started":
        yield "[start] Codex CLI"
    elif kind == "error":
        yield f"[warning] {_short(event.get('message'))}"
    elif kind == "item.started" and item_type == "mcp_tool_call" and item.get("tool") == "wait":
        yield WAITING
    elif kind != "item.completed":
        return
    elif item_type == "agent_message":
        if not item["text"].startswith("{"):
            yield from _paragraphs(item["text"])
    elif item_type == "error":
        yield f"[warning] {_short(item.get('message'))}"
    elif item_type == "web_search":
        action = item.get("action") or {}
        if action.get("type") == "open_page":
            yield f"[open] {_short(action.get('url') or item.get('query'))}"
        elif action.get("type") == "search":
            yield f"[search] {_short(action.get('query') or ' | '.join(action.get('queries') or []))}"
        else:
            for result in item.get("results") or []:
                if result.get("url"):
                    yield f"[open] {_short(result['url'])}"


_LOGGERS = {"claude": _claude_log, "codex": _codex_log}

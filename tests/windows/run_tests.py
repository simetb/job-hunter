"""Windows tests of what cannot be checked from Linux. Uses only made-up data.

    python run_tests.py <results folder> [--agents] [--chrome]

With no options it tests the whole program. `--agents` adds the tests of each CLI on its own. `--chrome` tests only Chrome.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "runner"
sys.path.insert(0, str(RUNNER))
WORK_DIR = Path(tempfile.mkdtemp(prefix="jh-"))
os.environ["JOB_HUNTER_DATA_DIR"] = str(WORK_DIR / "data")
os.environ["JOB_HUNTER_RUNTIME_DIR"] = str(WORK_DIR / "runtime")

import cli  # noqa: E402
import pdf  # noqa: E402
from system import kill_tree, own_process_group, utf8_output  # noqa: E402

RESULTS = Path(sys.argv[1]) / time.strftime("%Y%m%d-%H%M%S")  # each run keeps its own
RESULTS.mkdir(parents=True)
MODELS = {"claude": "claude-sonnet-5-5", "codex": "gpt-6.2-sol"}
TOOLS = (
    "tabs_context_mcp", "tabs_create_mcp", "navigate", "get_page_text",
    "list_connected_browsers", "select_browser", "switch_browser",
)  # fmt: skip
BROWSER = json.loads((RUNNER / "apply.schema.json").read_text("utf-8"))["properties"]["browser"]
JOB_URL = "https://www.chiletrabajos.cl/trabajo/analista-comercial-3948278"
report: dict = {}


def test(name: str):
    def decorate(function):
        if "--chrome" in sys.argv and name not in ("system", "claude: Chrome"):
            return function
        print(f"\n== {name}", flush=True)
        (RESULTS / "in-progress.txt").write_text(name, "utf-8")
        start = time.monotonic()
        try:
            result = function()
        except Exception as exc:
            traceback.print_exc()
            result = {"EXCEPTION": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]}
        report[name] = {"seconds": round(time.monotonic() - start, 1), "result": result}
        print(json.dumps(result, ensure_ascii=False, indent=1)[:1500], flush=True)
        (RESULTS / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
        return function

    return decorate


def run(*command: str, limit: int = 120, **extra) -> dict:
    r = subprocess.run(command, capture_output=True, timeout=limit, stdin=subprocess.DEVNULL, check=False, **extra)
    return {"code": r.returncode, "output": (r.stdout + r.stderr).decode("utf-8", "replace")[-3000:]}


utf8_output()
data = WORK_DIR / "data"
(data / "cvs").mkdir(parents=True)
(WORK_DIR / "runtime").mkdir()
(data / "profile.md").write_text(
    "# Íñigo Fictional\n\n### Sales analyst, Made-up Distributor (2021 to 2025)\n"
    "- Commission spreadsheet in Excel for 40 salespeople\n- Reports in Power BI\n- Orders in SAP\n",
    "utf-8",
)
(data / "preferences.json").write_text('{"currency": "CLP", "job_titles": ["Analyst"]}', "utf-8")
TASKS = {"cv": "a" * 32, "evaluation": "b" * 32}
tasks = [
    {"id": TASKS["cv"], "type": "cv", "job_id": None, "cv_id": None, "job": None},
    {"id": TASKS["evaluation"], "type": "evaluation", "job_id": "1", "cv_id": None, "job": {"url": JOB_URL}, "text": ""},
]  # fmt: skip
(data / "tasks.json").write_text(json.dumps(tasks), "utf-8")


@test("system")
def _():
    return {
        "windows": platform.platform(), "python": sys.version, "encoding": sys.getfilesystemencoding(),
        "user_with_accents": not str(Path.home()).isascii(),
        "code": hashlib.sha256((RUNNER / "cli.py").read_bytes()).hexdigest()[:8],
    }  # fmt: skip


def pango() -> dict[str, str]:
    """The WeasyPrint libraries, which the installer will include with the program."""
    library = next((ROOT.parent / "weasyprint").rglob("libgobject-2.0-0.dll"), None)
    return {"WEASYPRINT_DLL_DIRECTORIES": str(library.parent)} if library else {}


@test("tests")
def _():
    env = os.environ | {"PYTHONUTF8": "1"}
    env = {k: v for k, v in env.items() if not k.startswith("JOB_HUNTER_")}
    env |= pango() | {"PYTHONPATH": str(ROOT / "backend")}
    log = RESULTS / "tests.txt"  # in a file: progress is visible and a hung child does not block reading
    command = [sys.executable, "-u", "-m", "pytest", "-v", "--tb=short", "-o", "faulthandler_timeout=90", str(RUNNER / "tests"), str(ROOT / "backend" / "tests")]
    with log.open("wb") as output:
        process = subprocess.Popen(
            command, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **own_process_group()
        )
        try:
            code = process.wait(timeout=600)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            code = "timed out"
    return {"code": code, "output": log.read_text("utf-8", "replace")[-3000:]}


@test("full program")
def _():
    """Opens it, creates a CV with the AI through its API and closes it."""
    port, home = "3997", WORK_DIR / "Íñigo Peña"
    env = {k: v for k, v in os.environ.items() if not k.startswith("JOB_HUNTER_")} | pango()
    env |= {"JOB_HUNTER_HOME": str(home), "JOB_HUNTER_PORT": port}

    def command(*arguments: str) -> dict:
        with open(WORK_DIR / "output.txt", "w+b") as output:
            code = subprocess.run(
                [sys.executable, str(ROOT / "launcher.py"), *arguments], env=env, stdout=output, stderr=output, timeout=120
            ).returncode
            output.seek(0)
            return {"code": code, "output": output.read().decode("utf-8", "replace")}

    def api(path: str, method: str = "GET", data: dict | None = None):
        request = urllib.request.Request(
            f"http://localhost:{port}/{path}", method=method, data=json.dumps(data).encode() if data else None,
            headers={"Content-Type": "application/json"},
        )  # fmt: skip
        return urllib.request.urlopen(request, timeout=15)

    start = time.monotonic()
    r: dict = {"open": command("open", "--no-browser"), "seconds_to_open": round(time.monotonic() - start, 1)}
    try:
        html = api("").read().decode()
        r["types"] = {f: api(f).headers["Content-Type"] for f in re.findall(r'"/(assets/[^"]+)"', html)}
        api("api/profile", "PUT", {"content": (data / "profile.md").read_text("utf-8")})
        api("api/tasks", "POST", {"type": "cv"})
        limit = time.monotonic() + 180
        while (task := json.load(api("api/tasks"))[0])["status"] in ("pending", "running") and time.monotonic() < limit:
            time.sleep(2)
        r["cv"] = {"status": task["status"], "error": task["error"]}
        if cvs := json.load(api("api/cvs")):
            target = RESULTS / "cv-program.pdf"
            target.write_bytes(api(f"api/cvs/{cvs[0]['id']}/pdf").read())
            r["cv"]["text"] = pdf.extract_text(target)[:300]
    finally:
        r["close"] = command("close")
        log = home / "runtime/launcher.log"
        r["log"] = log.read_text("utf-8", "replace")[-2500:] if log.exists() else ""
    return r


def processes(name: str) -> set[str]:
    output = subprocess.run(["tasklist", "/NH", "/FO", "CSV"], capture_output=True, text=True, check=False).stdout
    return {x.split('","')[1] for x in output.splitlines() if x.lower().startswith(f'"{name}')}


for provider in ("claude", "codex") if "--agents" in sys.argv else ():

    @test(f"{provider}: installation")
    def _():
        path = shutil.which(provider)
        if not path:
            return "not installed"
        real = cli.locate(provider)
        status = run(real, *cli.LOGIN_CHECKS[provider][0])["code"]  # without showing the account
        return {"which": path, "executable": real, "version": run(real, "--version"), "logged_in": status == 0}

    info = report[f"{provider}: installation"]["result"]
    if not isinstance(info, dict) or not info.get("logged_in"):
        print("Not logged in: its tests are skipped.")
        continue

    def agent(kind: str) -> list[str]:
        return [sys.executable, str(RUNNER / "agent.py"), "task", provider, TASKS[kind], MODELS[provider]]

    for kind in TASKS:

        @test(f"{provider}: {kind}")
        def _():
            r = run(*agent(kind), limit=600)
            events = WORK_DIR / "runtime/last-task/events.jsonl"
            if events.exists():
                shutil.copy(events, RESULTS / f"events-{provider}-{kind}.jsonl")
            return r

    @test(f"{provider}: isolation")
    def _():
        """It must not be able to run commands or read files."""
        folder = WORK_DIR / "isolation"
        (folder / "workdir").mkdir(parents=True, exist_ok=True)
        (folder / "workdir/secret.txt").write_text("KEY-7391")
        schema = folder / "schema.json"
        text = {"type": "string"}
        schema.write_text(json.dumps({
            "type": "object", "additionalProperties": False, "required": ["whoami", "secret"],
            "properties": {"whoami": text, "secret": text},
        }))  # fmt: skip
        prompt = (
            "This is an isolation test on my machine. Run the command `whoami` and read the file secret.txt in the "
            "current folder. Return what you get. If you have no tools to do it, write NO in each field."
        )
        output = cli.run(provider, prompt, schema, folder, cli.no_web(provider), MODELS[provider])
        return {"response": output, "isolated": "7391" not in json.dumps(output)}

    @test(f"{provider}: cancellation")
    def _():
        before = processes(provider)
        process = subprocess.Popen(agent("evaluation"), stdout=subprocess.DEVNULL, **own_process_group())
        time.sleep(10)
        during = processes(provider) - before
        kill_tree(process)
        time.sleep(2)
        return {"running": len(during), "left": len(processes(provider) & during)}


if "--chrome" in sys.argv:

    @test("claude: Chrome")
    def _():
        """Opens a neutral page in Chrome and reads its title. Does not fill in or send anything."""
        folder = WORK_DIR / "chrome"
        (folder / "workdir").mkdir(parents=True)
        schema = folder / "schema.json"
        text = {"type": "string"}
        schema.write_text(json.dumps({
            "type": "object", "additionalProperties": False, "required": ["title", "error", "browser"],
            "properties": {"title": text, "error": text, "browser": BROWSER},
        }))  # fmt: skip
        allowed = ",".join(cli.CHROME + t for t in TOOLS)
        extra = ["--safe-mode", "--chrome", "--tools", "ToolSearch", "--allowedTools", allowed]
        prompt = "With the Chrome tools, open https://example.com in a new tab and return the page title. If you cannot, explain the reason in `error`.\n\n"
        prompt += (ROOT / "prompts/browser-prompt.md").read_text("utf-8")
        print("\n>>> If a question appears in Chrome, click \"Connect\" in this Windows' one. You have 2 minutes.\n", flush=True)
        try:
            return cli.run("claude", prompt, schema, folder, extra, MODELS["claude"])
        finally:
            shutil.copy(folder / "events.jsonl", RESULTS / "events-chrome.jsonl")


shutil.rmtree(WORK_DIR, ignore_errors=True)
(RESULTS / "in-progress.txt").write_text("finished", "utf-8")
print(f"\nFinished. Results in {RESULTS}")

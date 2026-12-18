#!/usr/bin/env python3
"""Run one work item with the given AI: `claude`, `codex` or `api` (the external one). Launched by `worker.py`, in its own process.

    agent.py search <ai> [model]                 generates data/results.json
    agent.py task <ai> <id> [model]              task from data/tasks.json
    agent.py apply <job id> [model]              application from data/applications.json (applies and submits)

Progress goes to stdout. On failure, the last line is "ERROR: reason" and the exit code is non-zero.
Tasks and applications end with "RESULT: {json}".
"""

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import api
import cli
import pdf
from cli import Failure
from system import DATA, ROOT, RUNTIME, utf8_output
from web import Web

PROMPTS = ROOT / "prompts"
SCHEMAS = ROOT / "runner"
LINKEDIN = "linkedin.com"
BAD_FORMAT = "{} did not return JSON in the expected format."
LANGUAGES = {"en": "English", "es": "Spanish"}


# --- Data and prompt blocks -------------------------------------------------------


def read_data(name: str, default: Any) -> Any:
    """Content of a JSON file in data/, or `default` if it does not exist or is empty."""
    path = DATA / name
    if not path.exists() or not path.stat().st_size:
        return default
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise Failure(f"Cannot read {name}.") from exc


def compact(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def only(data: dict, *keys: str) -> dict:
    return {key: data.get(key) for key in keys}


def block(tag: str, content: str, attributes: str = "") -> str:
    return f"<{tag}{attributes}>\n{content}\n</{tag}>\n"


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}-prompt.md").read_text("utf-8")


def output_language() -> str:
    """Language of the human-readable texts, from the user's preferences. English by default."""
    preferences = read_data("preferences.json", {})
    language = preferences.get("language") if isinstance(preferences, dict) else None
    return language if language in LANGUAGES else "en"


def language_note(cv: bool = False) -> str:
    """Tell the AI which language to write in. The prompts refer to it as "the output language"."""
    name = LANGUAGES[output_language()]
    note = (
        f"Output language: {name}. Write in {name} every human-readable text you return: reasons, summaries, "
        "questions, hints, profile drafts, analysis, warnings and error messages. Keep JSON keys, enum values, "
        "URLs, names of people, companies and job titles, and quotes from the sources in their original form."
    )
    if cv:
        note += (
            " The only exception is the CV itself: write it in the language of the job offer, or in that of "
            "the source CV and profile when there is no offer."
        )
    return note + "\n\n"


def preamble(cv: bool = False) -> str:
    """Separator, date and output language, which close the instructions and open the data."""
    return f"\n---\n\nToday's date: {date.today()}\n\n{language_note(cv)}"


def profile_block() -> str:
    path = DATA / "profile.md"
    content = path.read_text("utf-8").rstrip("\n") if path.exists() else ""
    return block("profile", content) if content else "There is no professional profile available.\n"


def cv_text(cv_id: str) -> str:
    """Text of the CV, or an empty string if it contains no text."""
    path = DATA / "cvs" / f"{cv_id}.pdf"
    if not re.fullmatch(r"[0-9a-f]{32}", cv_id) or not path.is_file():
        raise Failure("Cannot find the CV file.")
    try:
        text = pdf.extract_text(path)
    except Exception as exc:  # corrupted or password-protected PDF
        raise Failure("Could not read the CV.") from exc
    if not text:
        print("[warning] A CV contains no text (is it scanned?).")
    return text


def prepare_run_dir(name: str) -> Path:
    """Directory of the last run of this kind, emptied."""
    run_dir = Path(os.environ.get("JOB_HUNTER_RUN_DIR") or RUNTIME / name)
    shutil.rmtree(run_dir, ignore_errors=True)
    (run_dir / "workdir").mkdir(parents=True)
    return run_dir


def engine(provider: str) -> Any:
    """Module that runs that AI: both have the same functions."""
    return api if provider == "api" else cli


def ai_error(output: dict) -> str:
    """The `error` field of the answer, or nothing. The AI sometimes writes the null as text ("{{null}}")."""
    error = cli.one_line(output.get("error") or "")
    return "" if re.fullmatch(r"\W*(null|none)?\W*", error, re.IGNORECASE) else error


# --- Search ------------------------------------------------------------------------


def search(provider: str, model: str = "") -> None:
    """If it fails, results.json stays intact."""
    ai = engine(provider)
    ai.check(provider)
    cli.check_model(model)
    prefs = read_data("preferences.json", None)
    if not isinstance(prefs, dict):
        raise Failure("Cannot read preferences.json.")
    run_dir = prepare_run_dir("last-run")

    prefs = {"search_types": ["jobs"], "portals": [{"name": "LinkedIn", "domain": LINKEDIN}]} | prefs
    prefs.pop("models", None)
    prefs.pop("language", None)  # reaches the AI as the output language note instead
    types = prefs["search_types"]
    primary = next((cv["id"] for cv in read_data("cvs.json", []) if cv["primary"]), None)
    cv = cv_text(primary) if primary else ""
    # A skipped job goes back to the results, so the search may offer it again.
    records = [a for a in read_data("applications.json", []) if a.get("status") != "skipped"]
    applied = [only(a["job"], "title", "company", "url") for a in records[:200]]

    prompt = load_prompt("agent")
    if "posts" in types:
        prompt += "\n" + load_prompt("posts")
    prompt += preamble()
    prompt += block("preferences.json", json.dumps(prefs, ensure_ascii=False, indent=2)) + "\n"
    prompt += (block("cv.pdf", cv) if cv else "There is no CV available.\n") + "\n" + profile_block() + "\n"
    if applied:
        prompt += block("already_applied", compact(applied))

    domains = set()
    if "jobs" in types:
        domains = {p["domain"] for p in prefs["portals"]}
        # In the old format, a company is only its name.
        domains |= {c["website"] for c in prefs.get("companies") or [] if isinstance(c, dict) and c.get("website")}
    if "posts" in types:  # they are on LinkedIn, even if jobs are not searched on that portal
        domains.add(LINKEDIN)
    web = ai.limited_web(provider, sorted(domains))
    output = ai.run(provider, prompt, SCHEMAS / "results.schema.json", run_dir, web, model)

    if not isinstance(output, dict) or not isinstance(output.get("jobs"), list):
        raise Failure(BAD_FORMAT.format(provider))
    jobs = output["jobs"]
    if isinstance(web, Web):
        real = [j for j in jobs if web.has_seen(str(j.get("url")))]
        if len(real) < len(jobs):
            print(f"[warning] Jobs discarded because their link was on no page: {len(jobs) - len(real)}")
            if not real:
                raise Failure("The model returned no job with a real link. Try a more capable one.")
        jobs = real
    print(f"[summary] {cli.one_line(output.get('summary') or '')}")
    if error := ai_error(output):
        if not jobs:
            raise Failure(f"The agent could not complete the search: {error}")
        print(f"[warning] {error}")

    # Atomic replacement: the web never sees a half-written file.
    descriptor, temporary = tempfile.mkstemp(dir=DATA, prefix=".results.")
    try:
        with open(descriptor, "w", encoding="utf-8") as file:
            json.dump(jobs, file, ensure_ascii=False, indent=2)
        os.replace(temporary, DATA / "results.json")
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    print(f"[done] results.json generated with {len(jobs)} jobs")


# --- Tasks on CVs, the profile and jobs ------------------------------------------------

RECOMMEND = ("portals", "companies")


def participates(cv: dict, task: dict) -> bool:
    """The CVs each task receives."""
    kind = task["type"]
    if kind in ("analysis", "evaluation"):  # uploaded ones, and generated ones that suit that job
        return not cv["generated"] or cv["job_id"] in (None, task.get("job_id"))
    if kind in ("review", "profile"):
        return cv["id"] == task["cv_id"]
    if kind == "cv":  # the primary one, in case the profile lacks some data
        return cv["primary"] and not cv["generated"]
    return kind in ("interview", "improvement") and not cv["generated"]


def jobs_to_improve(task: dict, tasks: list[dict]) -> list[dict]:
    """The jobs with the requirements of their analysis or, if it failed, with the search data."""
    analyses = {t["job_id"]: t["result"] for t in tasks if t["type"] == "analysis" and t.get("result")}
    jobs = []
    for chosen in task["jobs"]:
        data = {"job_id": chosen["job_id"]} | only(chosen["job"], "title", "company")
        if previous := analyses.get(chosen["job_id"]):
            keys = ("requirement", "mandatory", "status", "detail", "impact")
            data["previous_match"] = previous["profile_match"]
            data["requirements"] = [only(r, *keys) for r in previous["requirements"]]
        else:
            data["previous_match"] = chosen["job"]["match"]
            data |= only(chosen["job"], "technologies", "missing_requirements", "match_reason")
        jobs.append(data)
    return jobs


def task_prompt(task: dict, tasks: list[dict]) -> str:
    kind, job = task["type"], task.get("job")
    # An evaluation includes a full analysis.
    prompt = load_prompt("analysis") + "\n" if kind == "evaluation" else ""
    prompt += load_prompt(kind) + preamble(cv=kind == "cv")
    if job:
        prompt += block("job", compact({k: v for k, v in job.items() if k not in ("id", "status")})) + "\n"
    elif kind != "improvement":
        prompt += "There is no specific job.\n\n"

    if kind == "cv" and task.get("job_id"):
        # The previous analysis, if any, provides the full requirements of the job.
        for t in tasks:
            if t["type"] == "analysis" and t.get("job_id") == task["job_id"] and t.get("result"):
                requirements = [only(r, "requirement", "mandatory") for r in t["result"]["requirements"]]
                prompt += block("job_requirements", compact(requirements)) + "\n"
    if kind == "evaluation":
        currency = read_data("preferences.json", {}).get("currency") or "EUR"
        prompt += f"Candidate's currency: {currency}\n\n"
        if task.get("text"):
            prompt += block("job_text", task["text"]) + "\n"

    if kind in RECOMMEND:  # opens arbitrary websites: it receives no personal data
        keys = ("job_titles", "locations", "experience_levels", "preferred_technologies", "custom_filter")
        return prompt + block("search_criteria", compact(only(read_data("preferences.json", {}), *keys))) + "\n"
    if kind == "improvement":
        prompt += block("jobs", "\n".join(compact(j) for j in jobs_to_improve(task, tasks))) + "\n"
    prompt += profile_block() + "\n"
    if kind == "interview":
        keys = ("job_titles", "experience_levels", "preferred_technologies")
        prompt += block("search_criteria", compact(only(read_data("preferences.json", {}), *keys))) + "\n"
    if kind in ("interview", "improvement"):
        if draft := (task.get("result") or {}).get("profile"):
            prompt += block("draft", draft) + "\n"
        answers = [a | {"answer": a["answer"] or "(unanswered)"} for a in task["answers"]]
        prompt += block("answers", compact(answers)) + "\n"
    return prompt


def task(provider: str, task_id: str = "", model: str = "") -> None:
    if not re.fullmatch(r"[0-9a-f]{32}", task_id):
        raise Failure("Invalid task identifier.")
    tasks = read_data("tasks.json", [])
    record = next((t for t in tasks if t["id"] == task_id), None)
    if record is None:
        raise Failure("The task is not in tasks.json.")
    kind = record["type"]
    if kind == "diagnostics":  # uses no AI
        print(f"RESULT: {compact(cli.diagnose())}")
        return
    ai = engine(provider)
    ai.check(provider)
    cli.check_model(model)
    if kind == "connection":
        print(f"RESULT: {compact(api.test_connection())}")
        return
    if kind == "chrome":
        check_chrome(model)
        return
    schema = SCHEMAS / f"{kind}.schema.json"
    if not re.fullmatch(r"[a-z]+", kind) or not schema.is_file():
        raise Failure("Unsupported task type.")

    run_dir = prepare_run_dir("last-task")
    prompt = task_prompt(record, tasks)
    for cv in read_data("cvs.json", []):
        if not participates(cv, record):
            continue
        text = cv_text(cv["id"])
        if text:
            prompt += block("cv", text, f' id="{cv["id"]}"') + "\n"
        elif kind in ("review", "profile"):
            raise Failure(
                "The CV contains no text, probably because it is scanned. "
                "Use a PDF with selectable text."
            )

    # Template: a reference CV whose structure and look are imitated.
    images: list[Path] = []
    template = DATA / "template.pdf"
    if kind == "cv" and template.exists():
        text = ""
        try:
            text = pdf.extract_text(template)
            images = pdf.render_pages(template, run_dir)
        except Exception:
            print("[warning] Cannot see the look of the template; only its text is used.")
        prompt += block("template", text, f' pages_as_images="{len(images)}"') + "\n"
        print("[start] The template format is imitated")

    if kind == "evaluation":
        full = json.loads(schema.read_text("utf-8"))
        full["properties"]["analysis"] = json.loads((SCHEMAS / "analysis.schema.json").read_text("utf-8"))
        full["required"].append("analysis")
        schema = run_dir / "schema.json"
        schema.write_text(json.dumps(full, ensure_ascii=False), "utf-8")

    # Analysis and evaluation browse the web, to read the job, and so do the recommendations.
    extra = ai.no_web(provider)
    if kind in ("analysis", "evaluation"):
        link = re.match(r"https://(?:www\.)?([^/:?#]+)", (record.get("job") or {}).get("url") or "")
        if not link:
            raise Failure("The job has no valid link.")
        host = link[1]
        # The same job can be read on the website of any country.
        web = ai.limited_web(provider, [LINKEDIN if host.endswith(f".{LINKEDIN}") else host])
        if not record.get("text"):  # with the pasted text there is nothing to open
            extra = web
    elif kind in RECOMMEND:
        extra = ai.open_web(provider)

    output = ai.run(provider, prompt, schema, run_dir, extra, model, images)
    if not isinstance(output, dict):
        raise Failure(BAD_FORMAT.format(provider))
    if error := ai_error(output):
        raise Failure(error)
    print(f"RESULT: {compact(output)}")


# --- Application -------------------------------------------------------------------

# Only the Chrome tools that are needed: no JavaScript, shell or files.
CHROME = (
    "tabs_context_mcp", "tabs_create_mcp", "navigate", "read_page", "get_page_text",
    "find", "form_input", "computer", "file_upload",
    "list_connected_browsers", "select_browser", "switch_browser",
)  # fmt: skip
BROWSER_FILE = "browser.json"  # the Chrome the user chose when several were connected


def browser_choice() -> str:
    """Part of the prompt that says which Chrome to use."""
    text = "\n" + load_prompt("browser")
    if chosen := read_data(BROWSER_FILE, None):
        text += "\n" + block("user_chosen_chrome", compact(chosen))
    return text


def remember_browser(output: dict, run_dir: Path) -> None:
    """Save the choice, to avoid asking for every job. Only if it was really asked."""
    browser = output.get("browser")
    if not isinstance(browser, dict) or not re.fullmatch(r"[\w-]{8,64}", str(browser.get("id"))):
        return
    if not cli.used_tool(run_dir, f"{cli.CHROME}switch_browser"):
        return
    data = {"id": browser["id"], "name": cli.one_line(browser.get("name") or "Chrome")[:80]}
    (DATA / BROWSER_FILE).write_text(compact(data), "utf-8")


def check_chrome(model: str) -> None:
    """Check that Claude reaches the user's Chrome, without opening any page."""
    run_dir = prepare_run_dir("last-task")
    tools = ("list_connected_browsers", "select_browser", "switch_browser")
    allowed = ",".join(f"{cli.CHROME}{t}" for t in tools)
    extra = ["--safe-mode", "--chrome", "--tools", "ToolSearch", "--allowedTools", allowed]
    prompt = load_prompt("chrome") + browser_choice() + preamble()
    output = cli.run("claude", prompt, SCHEMAS / "chrome.schema.json", run_dir, extra, model)
    if not isinstance(output, dict):
        raise Failure(BAD_FORMAT.format("claude"))
    remember_browser(output, run_dir)
    if error := ai_error(output):
        raise Failure(error)
    if not (name := cli.one_line(output.get("name") or "").strip()):
        raise Failure("No Chrome is connected to this account.")
    print(f"RESULT: {compact({'name': name[:80]})}")


def capped(text: Any, limit: int) -> str:
    return cli.one_line(text or "")[:limit] if isinstance(text, str) else ""


def apply(job_id: str = "", model: str = "") -> None:
    """Apply in the user's Chrome, with Claude Code, and submit if the backend authorised it."""
    if not re.fullmatch(r"[0-9]{6,20}|[0-9a-f]{16}", job_id):
        raise Failure("Invalid job identifier.")
    cli.check("claude")
    cli.check_model(model)
    record = next((a for a in read_data("applications.json", []) if a["id"] == job_id), None)
    if record is None:
        raise Failure(f"Job {job_id} is not in applications.json.")
    # The record is the authority: only a batch sets `submit`, when it is this application's turn.
    if record.get("submit") is not True or record.get("status") != "applying":
        raise Failure("This application was not authorised for submission.")
    job = only(record["job"], "title", "company", "location", "portal", "url", "type")
    if job["type"] == "post":  # applied to by the person, as the post says
        raise Failure("This application was not authorised for submission.")
    if not (job["url"] or "").startswith("https://"):
        raise Failure("The job has no valid link.")

    run_dir = prepare_run_dir("last-apply")
    cv_id = (record.get("cv") or {}).get("id") or ""
    text = cv_text(cv_id)
    # The company sees the file name, and the agent only has access to this copy.
    file_name = next((cv["file_name"] for cv in read_data("cvs.json", []) if cv["id"] == cv_id), "")
    safe_name = re.sub(r"[\W_]+", "-", file_name.removesuffix(".pdf"))[:80].strip("-")
    folder = run_dir / "cv"
    folder.mkdir()
    attachment = folder / f"{safe_name or 'CV'}.pdf"
    shutil.copyfile(DATA / "cvs" / f"{cv_id}.pdf", attachment)

    prompt = load_prompt("apply") + browser_choice() + preamble() + f"Job URL: {job['url']}\n"
    prompt += f"File to attach: {attachment}\n\n"
    prompt += block("job", json.dumps(job, ensure_ascii=False, indent=2)) + "\n"
    prompt += block("cv.pdf", text or "(no readable text)") + "\n" + profile_block()

    print(f"[start] Applying to {job_id} in Chrome")
    allowed = ",".join(f"{cli.CHROME}{t}" for t in CHROME)
    extra = [
        "--safe-mode", "--chrome", "--add-dir", str(folder), "--tools", "ToolSearch", "--allowedTools", allowed,
    ]  # fmt: skip
    output = cli.run("claude", prompt, SCHEMAS / "apply.schema.json", run_dir, extra, model)
    if not isinstance(output, dict) or output.get("outcome") not in ("submitted", "needs_attention"):
        if isinstance(output, dict) and ai_error(output):  # it could not even reach the job
            remember_browser(output, run_dir)
            raise Failure(ai_error(output))
        raise Failure(BAD_FORMAT.format("claude"))
    remember_browser(output, run_dir)
    # A submission is reported even if an error came with it: as an error it could be retried and sent twice.
    if output["outcome"] != "submitted" and (error := ai_error(output)):
        raise Failure(error)
    evidence = output.get("evidence")
    if isinstance(evidence, dict):
        url = capped(evidence.get("url"), 2000)
        evidence = {
            "confirmation_text": capped(evidence.get("confirmation_text"), 500),
            "url": url if url.startswith("https://") else "",
        }
    else:
        evidence = None
    questions = output.get("questions") if isinstance(output.get("questions"), list) else []
    result = {
        "outcome": output["outcome"],
        "reason": output.get("reason"),
        "detail": capped(output.get("detail"), 500),
        "questions": [capped(q, 160) for q in questions[:12] if isinstance(q, str)],
        "summary": capped(output.get("summary"), 1500),
        "evidence": evidence,
    }
    print(f"RESULT: {compact(result)}")


COMMANDS = {"search": search, "task": task, "apply": apply}


def main(arguments: list[str]) -> int:
    utf8_output()
    os.umask(0o077)
    if not arguments or arguments[0] not in COMMANDS or not 2 <= len(arguments) <= 4:
        print(__doc__)
        return 2
    try:
        COMMANDS[arguments[0]](*arguments[1:])
    except Failure as exc:
        print(f"ERROR: {exc}")
        return 1
    except Exception as exc:
        import traceback

        traceback.print_exc()
        print(f"ERROR: Internal runner failure: {type(exc).__name__}: {cli.one_line(exc)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

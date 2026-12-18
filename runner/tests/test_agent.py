"""Check `agent.py` with fake CLIs. Uses neither the network nor real accounts."""

import base64
import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / "runner" / "agent.py"
CV_ID, TASK_ID = "a" * 32, "b" * 32
PREVIOUS = '["previous result"]'


def pdf(text: str = "") -> bytes:
    """One-page PDF with that text, or empty, like a scanned document."""
    drawing = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(drawing), drawing),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, positions = b"%PDF-1.7\n", []
    for n, obj in enumerate(objects, 1):
        positions.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (n, obj)
    table = b"".join(b"%010d 00000 n \n" % x for x in positions)
    trailer = b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out)
    return out + b"xref\n0 6\n0000000000 65535 f \n" + table + trailer


def final_event(provider: str, output: dict) -> dict:
    """What the fake CLI does to return the final answer like each real one."""
    if provider == "claude":
        return {"events": [{"type": "result", "subtype": "success", "is_error": False, "structured_output": output}]}
    return {"last_message": output}


FAKE_CLI = """
import json, sys
login, args, stdin, plan = {data!r}
if sys.argv[1] == "--version":
    print("test")
elif sys.argv[1] in ("auth", "login"):
    sys.exit(login)
else:
    open(args, "w", encoding="utf-8").write("\\n".join(sys.argv[1:]) + "\\n")
    open(stdin, "wb").write(sys.stdin.buffer.read())
    for event in plan.get("events", []):
        print(json.dumps(event))
    if "last_message" in plan:
        target = sys.argv[sys.argv.index("--output-last-message") + 1]
        json.dump(plan["last_message"], open(target, "w", encoding="utf-8"))
    print(plan.get("stderr", ""), file=sys.stderr)
    sys.exit(plan.get("code", 0))
"""


def install(bin_dir: Path, name: str, code: str) -> None:
    """Executable program, like the real CLIs. On Windows, with the .exe launcher pip uses."""
    if os.name == "nt":
        from pip._vendor.distlib.scripts import ScriptMaker

        (bin_dir / f"{name}_fake.py").write_text(f"def main():\n{textwrap.indent(code, '    ')}")
        maker = ScriptMaker(None, str(bin_dir))
        maker.executable, maker.variants, maker.clobber = sys.executable, {""}, True
        maker.make(f"{name} = {name}_fake:main")
        return
    (bin_dir / name).write_text(f"#!{sys.executable}\n{code}")
    (bin_dir / name).chmod(0o755)


@pytest.fixture
def run_agent(tmp_path: Path):
    data, bin_dir = tmp_path / "data", tmp_path / "bin"
    data.mkdir()
    bin_dir.mkdir()
    (data / "preferences.json").write_text('{"job_titles": ["TEST-TITLE"]}')
    (data / "results.json").write_text(PREVIOUS)

    def _run(provider: str, plan: dict | None = None, login: int = 0, command=None):
        if plan is not None:
            fake = (login, str(tmp_path / "args"), str(tmp_path / "stdin"), plan)
            install(bin_dir, provider, FAKE_CLI.format(data=fake))
        r = subprocess.run(
            [sys.executable, AGENT, *(command or ["search", provider])],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            env={  # no jq, pdftotext or any other system tool
                "PATH": str(bin_dir),
                **{k: os.environ[k] for k in ("HOME", "USERPROFILE", "SYSTEMROOT") if k in os.environ},
                "PYTHONPATH": str(bin_dir),  # where the fake CLI lives on Windows
                "JOB_HUNTER_DATA_DIR": str(data),
                "JOB_HUNTER_RUN_DIR": str(tmp_path / "run"),
            },
        )
        return r, (data / "results.json").read_text()

    return _run


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_generates_results(run_agent, tmp_path, provider):
    output = {"error": None, "summary": "One reviewed", "jobs": [{"id": "x"}]}
    r, results = run_agent(provider, final_event(provider, output))
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(results) == [{"id": "x"}]
    assert "[summary] One reviewed" in r.stdout
    prompt = (tmp_path / "stdin").read_text()
    assert "specialized in job search" in prompt and "TEST-TITLE" in prompt


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(
    ("output", "message"),
    [
        ({"error": "LinkedIn blocked", "summary": "", "jobs": []}, "LinkedIn blocked"),
        ({"other": "thing"}, "expected format"),
    ],
)
def test_error_response(run_agent, provider, output, message):
    r, results = run_agent(provider, final_event(provider, output))
    assert r.returncode != 0
    assert r.stdout.splitlines()[-1].startswith("ERROR: ") and message in r.stdout
    assert results == PREVIOUS


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_cli_failure(run_agent, provider):
    r, results = run_agent(provider, {"stderr": "quota exhausted", "code": 7})
    assert r.returncode != 0
    assert "code 7: quota exhausted" in r.stdout.splitlines()[-1]
    assert results == PREVIOUS


def test_cli_missing_logged_out_or_unsupported(run_agent):
    r, _ = run_agent("codex")
    assert r.returncode != 0 and "not installed" in r.stdout
    r, _ = run_agent("codex", {}, login=1)
    assert r.returncode != 0 and "codex login" in r.stdout
    r, _ = run_agent("bash")
    assert r.returncode != 0 and "Unsupported provider" in r.stdout


# --- Language ------------------------------------------------------------------


@pytest.mark.parametrize(("language", "name"), [(None, "English"), ("en", "English"), ("es", "Spanish"), ("fr", "English")])
def test_output_language(run_agent, tmp_path, language, name):
    prefs = {"job_titles": ["TEST-TITLE"]} | ({"language": language} if language else {})
    (tmp_path / "data" / "preferences.json").write_text(json.dumps(prefs))
    r, _ = run_agent("claude", final_event("claude", {"error": None, "summary": "", "jobs": []}))
    assert r.returncode == 0, r.stdout
    prompt = (tmp_path / "stdin").read_text()
    assert f"Output language: {name}." in prompt
    assert '"language"' not in prompt  # it reaches the AI only as the note


def test_cv_language_follows_the_job(run_agent, with_documents, tmp_path):
    (tmp_path / "data" / "preferences.json").write_text('{"language": "es"}')
    task = {"id": TASK_ID, "type": "cv", "job_id": None, "cv_id": None, "job": None}
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    r, _ = run_agent("claude", final_event("claude", {"a": 1}), command=["task", "claude", TASK_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    assert "Output language: Spanish." in prompt and "write it in the language of the job offer" in prompt


# --- Applications --------------------------------------------------------------


@pytest.fixture
def with_documents(tmp_path) -> Path:
    data = tmp_path / "data"
    (data / "cvs").mkdir()
    (data / "cvs" / f"{CV_ID}.pdf").write_bytes(pdf("CV-TEXT"))
    cv = {"id": CV_ID, "file_name": "CV Íñigo / Peña.pdf", "primary": True, "generated": False, "job_id": None}
    (data / "cvs.json").write_text(json.dumps([cv]))
    (data / "profile.md").write_text("# PROFILE-TEXT")
    return data


def test_search_includes_cv_and_profile(run_agent, with_documents, tmp_path):
    output = {"error": None, "summary": "", "jobs": []}
    assert run_agent("claude", final_event("claude", output))[0].returncode == 0
    prompt = (tmp_path / "stdin").read_text()
    assert "CV-TEXT" in prompt and "PROFILE-TEXT" in prompt


@pytest.fixture
def apply_job(run_agent, with_documents, tmp_path):
    data = with_documents
    job = {"title": "TITLE-X", "company": "COMPANY-X", "location": "Madrid", "url": "https://www.linkedin.com/jobs/view/1234567"}
    def write(**changes):
        record = {"id": "1234567", "job": job, "cv": {"id": CV_ID}, "status": "applying", "submit": True} | changes
        (data / "applications.json").write_text(json.dumps([record]))

    write()

    def _apply(output: dict, number: str = "1234567", events: list[dict] | None = None, **changes):
        if changes:
            write(**changes)
        plan = final_event("claude", output)
        plan["events"] = [*(events or []), *plan["events"]]
        return run_agent("claude", plan, command=["apply", number])[0]

    return _apply


SUBMITTED = {
    "error": None, "outcome": "submitted", "reason": None, "detail": "", "questions": [], "summary": "Done",
    "evidence": {"confirmation_text": "Your application was sent to Acme.", "url": "https://www.linkedin.com/jobs/ok"},
}  # fmt: skip


def test_applies_and_submits(apply_job, tmp_path):
    r = apply_job(SUBMITTED)
    assert r.returncode == 0, r.stdout + r.stderr
    marker, _, result = r.stdout.splitlines()[-1].partition(" ")
    assert marker == "RESULT:"
    assert json.loads(result) == {
        "outcome": "submitted", "reason": None, "detail": "", "questions": [], "summary": "Done",
        "evidence": {"confirmation_text": "Your application was sent to Acme.", "url": "https://www.linkedin.com/jobs/ok"},
    }  # fmt: skip
    prompt = (tmp_path / "stdin").read_text()
    for text in ("jobs/view/1234567\n", "COMPANY-X", "CV-TEXT", "PROFILE-TEXT", str(Path("run/cv/CV-Íñigo-Peña.pdf"))):
        assert text in prompt
    assert "Never submit" not in prompt and "literally" in prompt
    arguments = (tmp_path / "args").read_text()
    assert (tmp_path / "run/cv/CV-Íñigo-Peña.pdf").exists()
    assert "file_upload" in arguments and "javascript_tool" not in arguments


def test_reports_what_blocks_the_application(apply_job):
    output = SUBMITTED | {
        "outcome": "needs_attention", "reason": "salary", "detail": "x" * 900, "evidence": None,
        "questions": [f"Question {n} " + "q" * 300 for n in range(20)],
    }  # fmt: skip
    r = apply_job(output)
    result = json.loads(r.stdout.splitlines()[-1].partition(" ")[2])
    assert (result["outcome"], result["reason"], result["evidence"]) == ("needs_attention", "salary", None)
    assert len(result["detail"]) == 500 and len(result["questions"]) == 12 and len(result["questions"][0]) == 160


def test_evidence_is_capped_and_needs_a_secure_link(apply_job):
    output = SUBMITTED | {"evidence": {"confirmation_text": "c" * 900, "url": "http://insecure.example/ok"}}
    result = json.loads(apply_job(output).stdout.splitlines()[-1].partition(" ")[2])
    assert len(result["evidence"]["confirmation_text"]) == 500 and result["evidence"]["url"] == ""


@pytest.mark.parametrize("changes", [{"submit": False}, {"submit": None}, {"status": "queued"}, {"status": "needs_attention"}])
def test_does_not_apply_without_the_backend_authorising_it(apply_job, tmp_path, changes):
    r = apply_job(SUBMITTED, **changes)
    assert r.returncode != 0 and r.stdout.splitlines()[-1] == "ERROR: This application was not authorised for submission."
    assert not (tmp_path / "args").exists()  # the AI was never launched


def test_never_applies_to_a_post(apply_job, tmp_path):
    post = {"type": "post", "title": "T", "company": "C", "location": "", "url": "https://www.linkedin.com/posts/x-activity-7000000000000000000-abcd"}
    r = apply_job(SUBMITTED, job=post)
    assert r.returncode != 0 and "not authorised" in r.stdout
    assert not (tmp_path / "args").exists()


def test_a_submission_is_reported_even_with_an_error(apply_job):
    """Reported as an error, it could be retried and sent twice."""
    r = apply_job(SUBMITTED | {"error": "The page was slow"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout.splitlines()[-1].partition(" ")[2])["outcome"] == "submitted"


def test_application_error(apply_job):
    output = SUBMITTED | {"error": "Chrome not connected", "outcome": "needs_attention", "evidence": None}
    r = apply_job(output)
    assert r.returncode != 0 and r.stdout.splitlines()[-1] == "ERROR: Chrome not connected"
    assert apply_job({"error": None, "summary": ""}).returncode != 0  # no outcome: not taken as submitted
    for number in ("7654321", "1; ls"):
        assert apply_job(output, number).returncode != 0


# --- Tasks ---------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(("kind", "web"), [("analysis", True), ("review", False), ("cv", False)])
def test_tasks(run_agent, with_documents, tmp_path, provider, kind, web):
    task = {
        "id": TASK_ID,
        "type": kind,
        "job_id": None if kind == "review" else "1234567",
        "cv_id": CV_ID if kind == "review" else None,
        "job": None if kind == "review" else {"title": "TITLE-X", "url": "https://cl.linkedin.com/jobs/view/1"},
    }
    analysis = {
        "id": "c" * 32, "type": "analysis", "job_id": "1234567",
        "result": {"requirements": [{"requirement": "REQUIREMENT-X", "mandatory": True, "status": "missing"}]},
    }
    (with_documents / "tasks.json").write_text(json.dumps([analysis, task]))
    long = {"text": "x" * 10_000}
    command = ["task", provider, TASK_ID]
    r, _ = run_agent(provider, final_event(provider, long), command=command)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout.splitlines()[-1].removeprefix("RESULT: ")) == long
    prompt = (tmp_path / "stdin").read_text()
    assert "PROFILE-TEXT" in prompt and f'<cv id="{CV_ID}">\nCV-TEXT' in prompt
    assert ("TITLE-X" in prompt) == (kind != "review")
    assert ("REQUIREMENT-X" in prompt) == (kind == "cv")
    arguments = (tmp_path / "args").read_text()
    assert ("WebFetch" in arguments or "web_search=live" in arguments) == web


@pytest.mark.parametrize("draft", [None, {"profile": "DRAFT-X", "questions": []}])
def test_interview(run_agent, with_documents, tmp_path, draft):
    task = {
        "id": TASK_ID, "type": "interview", "job_id": None, "cv_id": None, "job": None, "result": draft,
        "answers": [{"question": "Q1", "answer": "ANSWER-ONE"}, {"question": "Q2", "answer": ""}],
    }
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    output = {"profile": "# X", "questions": []}
    r, _ = run_agent("claude", final_event("claude", output), command=["task", "claude", TASK_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    for text in ("PROFILE-TEXT", "CV-TEXT", "TEST-TITLE", "ANSWER-ONE", "(unanswered)"):
        assert text in prompt
    assert ("DRAFT-X" in prompt) == (draft is not None)


def test_unsupported_task(run_agent, with_documents):
    (with_documents / "tasks.json").write_text("[]")
    for task_id in (TASK_ID, "../x", ""):
        command = ["task", "claude", task_id]
        r, _ = run_agent("claude", {}, command=command)
        assert r.returncode != 0 and r.stdout.splitlines()[-1].startswith("ERROR: ")


# --- Model ---------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("model", ["model-1.5[1m]", ""])
def test_model(run_agent, tmp_path, provider, model):
    (tmp_path / "data/preferences.json").write_text('{"job_titles": [], "models": {"claude": {}}}')
    body = final_event(provider, {"error": None, "summary": "", "jobs": []})
    r, _ = run_agent(provider, body, command=["search", provider, model])
    assert r.returncode == 0, r.stdout + r.stderr
    arguments = (tmp_path / "args").read_text().splitlines()
    if model:
        assert arguments[arguments.index("--model") + 1] == model
    else:
        assert "--model" not in arguments
    assert '"models"' not in (tmp_path / "stdin").read_text()


@pytest.mark.parametrize("model", ["--add-dir=/", "a b", "x;ls"])
def test_invalid_model(run_agent, model):
    r, results = run_agent("claude", {}, command=["search", "claude", model])
    assert r.returncode != 0 and "Invalid model name" in r.stdout
    assert results == PREVIOUS


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_search_can_wait(run_agent, tmp_path, provider):
    usage = (
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__wait__wait", "input": {}}]}}
        if provider == "claude"
        else {"type": "item.started", "item": {"type": "mcp_tool_call", "tool": "wait"}}
    )
    output = {"error": None, "summary": "", "jobs": []}
    r, _ = run_agent(provider, (plan := final_event(provider, output)) | {"events": [usage, *plan.get("events", [])]})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[wait]" in r.stdout
    args = (tmp_path / "args").read_text()
    assert json.dumps(str(ROOT / "runner/wait_mcp.py")) in args
    assert "--safe-mode" not in args  # it would disable the tool


def test_wait_server():
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "wait", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "other"}},
    ]
    start = time.monotonic()
    r = subprocess.run(
        [sys.executable, ROOT / "runner/wait_mcp.py"],
        input="\n".join(map(json.dumps, requests)), capture_output=True, text=True, timeout=30,
    )
    assert time.monotonic() - start >= 10
    responses = [json.loads(line) for line in r.stdout.splitlines()]
    assert [x["id"] for x in responses] == [1, 2, 3, 4]
    assert [t["name"] for t in responses[1]["result"]["tools"]] == ["wait"]
    assert "result" in responses[2] and "error" in responses[3]


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_template_is_sent_as_text_and_image(run_agent, with_documents, tmp_path, provider):
    (with_documents / "template.pdf").write_bytes(pdf("TEMPLATE-TEXT"))
    task = {"id": TASK_ID, "type": "cv", "job_id": None, "cv_id": None, "job": None}
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    command = ["task", provider, TASK_ID]
    r, _ = run_agent(provider, final_event(provider, {"a": 1}), command=command)
    assert r.returncode == 0, r.stdout + r.stderr
    sent, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    if provider == "claude":
        text, image = json.loads(sent)["message"]["content"]
        assert image["source"]["media_type"] == "image/png"
        assert base64.b64decode(image["source"]["data"]).startswith(b"\x89PNG")
        sent = text["text"]
    else:
        assert f"--image={tmp_path / 'run' / 'template-1.png'}" in args
    assert '<template pages_as_images="1">\nTEMPLATE-TEXT' in sent


def test_search_only_opens_the_chosen_portals(run_agent, tmp_path):
    prefs = tmp_path / "data" / "preferences.json"
    output = final_event("claude", {"error": None, "summary": "", "jobs": []})

    def permissions(*domains):
        prefs.write_text(json.dumps({"portals": [{"name": "X", "domain": d} for d in domains]}))
        r, _ = run_agent("claude", output)
        return r, (tmp_path / "args").read_text()

    assert "WebFetch(domain:linkedin.com)" in (run_agent("claude", output), (tmp_path / "args").read_text())[1]
    r, args = permissions("infojobs.net")
    assert r.returncode == 0, r.stdout
    assert "WebFetch(domain:infojobs.net),WebFetch(domain:*.infojobs.net)" in args and "linkedin" not in args
    r, _ = permissions("a.com),Bash(*")
    assert r.returncode != 0 and "Invalid domain" in r.stdout


@pytest.mark.parametrize("kind", ["portals", "companies"])
@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_recommendations_receive_no_personal_data(run_agent, with_documents, tmp_path, provider, kind):
    task = {"id": TASK_ID, "type": kind, "job_id": None, "cv_id": None, "job": None}
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    command = ["task", provider, TASK_ID]
    r, _ = run_agent(provider, final_event(provider, {"a": 1}), command=command)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    assert "TEST-TITLE" in prompt
    assert "PROFILE-TEXT" not in prompt and "CV-TEXT" not in prompt


@pytest.mark.parametrize(
    ("types", "linkedin", "infojobs"),
    [(["jobs"], False, True), (["posts"], True, False), (["jobs", "posts"], True, True)],
)
def test_search_types(run_agent, tmp_path, types, linkedin, infojobs):
    prefs = {"search_types": types, "portals": [{"name": "X", "domain": "infojobs.net"}]}
    (tmp_path / "data" / "preferences.json").write_text(json.dumps(prefs))
    r, _ = run_agent("claude", final_event("claude", {"error": None, "summary": "", "jobs": []}))
    assert r.returncode == 0, r.stdout
    args, sent = (tmp_path / "args").read_text(), (tmp_path / "stdin").read_text()
    assert ("domain:linkedin.com" in args) == linkedin == ("## LinkedIn posts" in sent)
    assert ("domain:infojobs.net" in args) == infojobs


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("text", ["", "PASTED-TEXT"])
def test_evaluate_job(run_agent, with_documents, tmp_path, provider, text):
    task = {"id": TASK_ID, "type": "evaluation", "job_id": "1", "job": {"url": "https://www.x.cl/7"}, "text": text}
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    command = ["task", provider, TASK_ID]
    r, _ = run_agent(provider, final_event(provider, {"error": None}), command=command)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    assert "https://www.x.cl/7" in prompt and "PROFILE-TEXT" in prompt
    assert ("<job_text>\nPASTED-TEXT" in prompt) == bool(text)
    assert ("domain:x.cl" in args or "web_search=live" in args) == (not text)
    schema = json.loads((tmp_path / "run/schema.json").read_text())
    assert "requirements" in schema["properties"]["analysis"]["properties"] and "analysis" in schema["required"]

    r, _ = run_agent(provider, final_event(provider, {"error": "The portal asks\nto log in."}), command=command)
    assert r.returncode != 0 and r.stdout.splitlines()[-1] == "ERROR: The portal asks to log in."


def test_search_knows_companies_and_already_applied(run_agent, tmp_path):
    companies = [{"name": "CCU", "website": "ccu.cl"}, {"name": "Rappi", "website": None}, "Old"]
    data = tmp_path / "data"
    (data / "preferences.json").write_text(json.dumps({"companies": companies}))
    (data / "applications.json").write_text(json.dumps([{"job": {"title": "ALREADY-APPLIED", "company": "X", "url": "u"}}]))
    r, _ = run_agent("claude", final_event("claude", {"error": None, "summary": "", "jobs": []}))
    assert r.returncode == 0, r.stdout
    assert "domain:ccu.cl" in (tmp_path / "args").read_text() and "domain:linkedin.com" in (tmp_path / "args").read_text()
    sent = (tmp_path / "stdin").read_text()
    assert '<already_applied>\n[{"title":"ALREADY-APPLIED"' in sent


def test_search_offers_again_the_jobs_the_person_skipped(run_agent, tmp_path):
    jobs = [
        {"status": "submitted", "job": {"title": "SENT-JOB", "company": "X", "url": "u"}},
        {"status": "skipped", "job": {"title": "SKIPPED-JOB", "company": "X", "url": "v"}},
    ]
    (tmp_path / "data/applications.json").write_text(json.dumps(jobs))
    r, _ = run_agent("claude", final_event("claude", {"error": None, "summary": "", "jobs": []}))
    assert r.returncode == 0, r.stdout
    sent = (tmp_path / "stdin").read_text()
    assert "SENT-JOB" in sent and "SKIPPED-JOB" not in sent


@pytest.mark.parametrize("null", ["{{null}}", "${null}", "", " null ", None])
def test_a_null_written_as_text_is_not_an_error(run_agent, null):
    r, results = run_agent("claude", final_event("claude", {"error": null, "summary": "", "jobs": []}))
    assert r.returncode == 0 and json.loads(results) == [] and "[warning]" not in r.stdout


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_profile_from_a_cv(run_agent, with_documents, tmp_path, provider):
    task = {"id": TASK_ID, "type": "profile", "job_id": None, "cv_id": CV_ID, "job": None}
    (with_documents / "tasks.json").write_text(json.dumps([task]))
    command = ["task", provider, TASK_ID]
    r, _ = run_agent(provider, final_event(provider, {"profile": "# A", "warnings": []}), command=command)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    assert "CV-TEXT" in prompt and "PROFILE-TEXT" in prompt
    assert "WebFetch" not in args and "web_search=live" not in args

    (with_documents / "cvs" / f"{CV_ID}.pdf").write_bytes(pdf())  # scanned
    r, _ = run_agent(provider, None, command=command)
    assert r.returncode != 0 and "scanned" in r.stdout.splitlines()[-1]
    (with_documents / "cvs" / f"{CV_ID}.pdf").write_bytes(b"%PDF-1.7")  # corrupted
    r, _ = run_agent(provider, None, command=command)
    assert r.stdout.splitlines()[-1] == "ERROR: Could not read the CV."


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_improve_the_match(run_agent, with_documents, tmp_path, provider):
    job = {"title": "TITLE-X", "company": "E", "match": 44, "missing_requirements": ["MISSING-B"]}
    analysis = {
        "id": "c" * 32, "type": "analysis", "job_id": "1",
        "result": {"profile_match": 62, "requirements": [{"requirement": "REQUIREMENT-A", "status": "missing"}]},
    }
    improvement = {
        "id": TASK_ID, "type": "improvement", "job_id": None, "cv_id": None, "job": None, "result": {"profile": "DRAFT-X"},
        "jobs": [{"job_id": "1", "job": job}, {"job_id": "2", "job": job}],
        "answers": [{"question": "Q", "answer": "ANSWER-ONE"}],
    }
    (with_documents / "tasks.json").write_text(json.dumps([analysis, improvement]))
    r, _ = run_agent(provider, final_event(provider, {"profile": "# A"}), command=["task", provider, TASK_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    first, second = prompt.split("<jobs>\n")[1].split("\n</jobs>")[0].splitlines()
    assert "REQUIREMENT-A" in first and '"previous_match":62' in first
    assert "MISSING-B" in second and '"previous_match":44' in second  # its analysis failed
    for text in ("PROFILE-TEXT", "CV-TEXT", "DRAFT-X", "ANSWER-ONE"):
        assert text in prompt
    assert "There is no specific job" not in prompt
    assert "WebFetch" not in args and "web_search=live" not in args


def test_codex_installed_with_npm_on_windows(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "runner"))
    import cli

    monkeypatch.setattr(cli.shutil, "which", lambda _: str(tmp_path / "codex.CMD"))
    with pytest.raises(cli.Failure, match="Could not find the 'codex' executable"):
        cli.locate("codex")
    executable = tmp_path / "node_modules/@openai/codex-win32-x64/vendor/x/codex/codex.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    assert cli.locate("codex") == str(executable)


def test_the_log_accepts_loose_text_in_events():
    sys.path.insert(0, str(ROOT / "runner"))
    import cli

    content = ["text", {"type": "tool_result", "content": ["Error: no connection", {"type": "image"}]}]
    event = {"type": "user", "message": {"content": content}}
    assert list(cli._claude_log(event)) == ["[warning] Error: no connection "]


def test_remembers_the_chrome_the_user_chooses(apply_job, tmp_path):
    chrome = {"id": "2bd3e71e-840a-44f5-9c0f-3704115e0ab5", "name": "Laptop"}
    output = SUBMITTED | {"browser": chrome}
    use = {"type": "tool_use", "id": "t1", "name": "mcp__claude-in-chrome__switch_browser", "input": {}}
    question = {"type": "assistant", "message": {"content": [use]}}
    failure = {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "nobody answered"}
    saved = tmp_path / "data/browser.json"

    # The AI cannot choose it on its own: it only counts if it asked and someone answered.
    assert apply_job(output).returncode == 0 and not saved.exists()
    apply_job(output, events=[question, {"type": "user", "message": {"content": [failure]}}])
    assert not saved.exists()
    assert chrome["id"] not in (tmp_path / "stdin").read_text("utf-8")

    r = apply_job(output, events=[question])
    assert "[choose] Several Chrome" in r.stdout
    assert json.loads(saved.read_text("utf-8")) == chrome
    apply_job(output | {"browser": None})
    assert chrome["id"] in (tmp_path / "stdin").read_text("utf-8")  # the next job already knows it


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_an_unexpected_event_does_not_stop_the_work(run_agent, provider):
    denied = {
        "type": "system", "subtype": "permission_denied", "tool_name": "mcp__claude-in-chrome__browser_batch",
        "message": "Permission to use mcp__claude-in-chrome__browser_batch has been denied",
    }  # fmt: skip
    plan = final_event(provider, {"error": None, "summary": "", "jobs": []})
    odd = [denied, {"type": "user", "message": "text"}, {"type": "assistant", "message": {"content": [{"type": "text"}]}}]
    odd += [{"type": "item.completed", "item": "text"}, {"type": "item.completed", "item": {"type": "agent_message"}}]
    plan["events"] = [*odd, *plan.get("events", [])]
    r, _ = run_agent(provider, plan)
    assert r.returncode == 0, r.stdout + r.stderr
    if provider == "claude":
        assert "[warning] Tool not allowed: browser_batch" in r.stdout


def task_of(kind: str, tmp_path: Path) -> list[str]:
    record = {"id": "c" * 32, "type": kind, "job_id": None, "cv_id": None, "job": None}
    (tmp_path / "data/tasks.json").write_text(json.dumps([record]))
    return ["task", "claude", "c" * 32]


def result_of(r) -> dict:
    return json.loads(r.stdout.splitlines()[-1].removeprefix("RESULT: "))


def test_diagnostics(run_agent, tmp_path):
    command = task_of("diagnostics", tmp_path)
    r, _ = run_agent("claude", command=command)  # it answers even with no agent installed
    assert r.returncode == 0, r.stdout + r.stderr
    none = {"version": None, "logged_in": False, "problem": None}
    assert result_of(r)["agents"] == {"claude": none, "codex": none}
    run_agent("codex", {}, login=1, command=command)
    r, _ = run_agent("claude", {}, command=command)
    assert result_of(r)["agents"] == {
        "claude": {"version": "test", "logged_in": True, "problem": None},
        "codex": {"version": "test", "logged_in": False, "problem": None},
    }
    assert not (tmp_path / "args").exists()  # the AI was not used


def test_check_chrome(run_agent, tmp_path):
    command = task_of("chrome", tmp_path)
    output = {"error": None, "name": "Laptop", "browser": None}
    r, _ = run_agent("claude", final_event("claude", output), command=command)
    assert r.returncode == 0 and result_of(r) == {"name": "Laptop"}
    arguments = (tmp_path / "args").read_text("utf-8")
    assert "switch_browser" in arguments and "navigate" not in arguments and "computer" not in arguments
    r, _ = run_agent("claude", final_event("claude", output | {"name": ""}), command=command)
    assert r.returncode == 1 and "No Chrome is connected" in r.stdout

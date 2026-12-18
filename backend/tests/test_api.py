import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pypdfium2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.cv_pdf import render_html, render_pdf
from app.main import create_app
from app.models import GeneratedCv, Job, Preferences, pasted_url, validate_jobs

TOKEN = "t" * 64
AUTH = {"Authorization": f"Bearer {TOKEN}"}

PREFS = {
    "search_types": ["jobs"],
    "companies": [],
    "portals": [{"name": "LinkedIn", "domain": "linkedin.com"}],
    "job_titles": ["Backend Developer"],
    "min_salary": 30000,
    "currency": "EUR",
    "accept_unlisted_salary": True,
    "locations": ["Spain"],
    "work_modes": ["remote", "hybrid"],
    "preferred_technologies": ["Python"],
    "excluded_technologies": ["PHP"],
    "custom_filter": "Exclude direct sales roles",
    "experience_levels": ["junior"],
    "max_age_days": 7,
    "min_match": 70,
    "max_results": 3,
    "ai_provider": "claude",
    "auto_compare": True,
    "notify_on_search_finish": True,
    "models": {
        "claude": {"search": "m-search", "analysis": "m-analysis", "cv": "m-cv", "apply": "m-apply"},
        "codex": {"search": "x-search", "analysis": "x-analysis", "cv": ""},
        "api": {"search": "", "analysis": "", "cv": ""},
    },
    "language": "en",
}


def job(number: int, **changes) -> dict:
    return {
        "id": f"linkedin-{number}",
        "title": f"Test position {number}",
        "company": "Test company",
        "location": "Madrid, Spain",
        "work_mode": "remote",
        "min_salary": None,
        "max_salary": None,
        "posted_date": None,
        "technologies": ["Python"],
        "match": 80,
        "match_reason": "",
        "missing_requirements": [],
        "url": f"https://es.linkedin.com/jobs/view/position-at-company-{number}",
        "status": "new",
    } | changes


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "preferences.json").write_text(json.dumps(PREFS))
    return tmp_path


@pytest.fixture
def api(data: Path) -> TestClient:
    return TestClient(create_app(data, TOKEN), base_url="http://localhost:3000")


def start_search(api: TestClient) -> str:
    assert api.post("/api/search").status_code == 202
    return api.post("/api/runner/claim", headers=AUTH).json()["work"]["id"]


def finish_search(api: TestClient, run_id: str, error: str | None = None) -> dict:
    r = api.post("/api/runner/finish", headers=AUTH, json={"id": run_id, "error": error})
    assert r.status_code == 204
    return api.get("/api/search").json()["search"]


# --- Preferences and CVs -------------------------------------------------------


def test_saves_preferences_to_json(api, data):
    new = PREFS | {"ai_provider": "codex", "min_salary": 45000}
    assert api.put("/api/preferences", json=new).status_code == 200
    saved = json.loads((data / "preferences.json").read_text())
    assert saved.pop("apply_pacing")["portals"]["linkedin.com"]["daily_cap"] == 25  # the default is filled in
    assert saved == new


@pytest.mark.parametrize(
    "change",
    [
        {"ai_provider": "bash"},
        {"job_titles": []},
        {"min_match": 101},
        {"command": "ls"},
        {"models": {"claude": {"cv": "--add-dir=/"}}},
        {"language": "fr"},
    ],
)
def test_rejects_invalid_preferences(api, data, change):
    assert api.put("/api/preferences", json=PREFS | change).status_code == 422
    assert json.loads((data / "preferences.json").read_text()) == PREFS


def test_language_defaults_to_english_and_has_its_own_route(tmp_path):
    api = TestClient(create_app(tmp_path, TOKEN), base_url="http://localhost:3000")
    assert api.get("/api/preferences").json()["language"] == "en"
    # A fresh install has no job titles or locations, so the full save would be rejected.
    r = api.put("/api/preferences/language", json={"language": "es"})
    assert (r.status_code, r.json()["language"]) == (200, "es")
    assert json.loads((tmp_path / "preferences.json").read_text())["language"] == "es"
    assert api.put("/api/preferences/language", json={"language": "fr"}).status_code == 422


def upload_cv(api: TestClient, name: str = "My CV.pdf", content: bytes = b"%PDF-1.7"):
    return api.post("/api/cvs", content=content, headers={"X-File-Name": quote(name)})


def test_several_cvs(api, data):
    assert upload_cv(api, content=b"hello").status_code == 415
    assert upload_cv(api, content=b"%PDF-" + b"0" * (10 * 1024 * 1024)).status_code == 413
    assert api.get("/api/cvs").json() == []

    upload_cv(api, "Spanish CV.pdf", b"%PDF-1")
    second, first = upload_cv(api, "../../CV inglés.pdf", b"%PDF-2").json()
    assert (first["name"], first["primary"]) == ("Spanish CV", True)
    assert (second["name"], second["primary"]) == ("CV inglés", False)
    r = api.get(f"/api/cvs/{second['id']}/pdf")
    assert (r.content, r.headers["content-type"]) == (b"%PDF-2", "application/pdf")

    cvs = api.put(f"/api/cvs/{second['id']}/primary").json()
    assert [c["primary"] for c in cvs] == [True, False]
    assert api.delete(f"/api/cvs/{second['id']}").json() == [first]  # the first is primary again
    assert [f.stem for f in (data / "cvs").iterdir()] == [first["id"]]
    assert api.delete("/api/cvs/missing").status_code == 409


def test_profile(api, data):
    assert api.get("/api/profile").json() == {"content": ""}
    assert api.put("/api/profile", json={"content": "# Año 2020"}).json() == {"content": "# Año 2020"}
    assert (data / "profile.md").read_text() == "# Año 2020"
    assert api.put("/api/profile", json={"content": "x" * 200_001}).status_code == 422
    api.put("/api/profile", json={"content": " \n"})
    assert not (data / "profile.md").exists()


# --- Security ------------------------------------------------------------------


def test_the_runner_needs_a_token(api):
    for headers in ({}, {"Authorization": "Bearer other"}, {"Authorization": "Bearer ñ".encode()}):
        assert api.post("/api/runner/claim", headers=headers).status_code == 401


def test_rejects_other_origins_and_hosts(api):
    assert api.post("/api/search", headers={"Origin": "https://evil.example"}).status_code == 403
    assert api.post("/api/search", headers={"Host": "evil.example"}).status_code == 400
    assert api.get("/api/search").json()["search"] is None
    assert api.post("/api/search", headers={"Origin": "http://localhost:3000"}).status_code == 202


# --- Lifecycle -----------------------------------------------------------------


def test_full_flow(api, data):
    assert api.get("/api/search").json() == {"search": None, "runner_connected": False}
    assert api.post("/api/search").json()["search"]["status"] == "pending"
    assert api.post("/api/search").status_code == 409

    claimed = api.post("/api/runner/claim", headers=AUTH).json()["work"]
    assert (claimed["type"], claimed["provider"]) == ("search", "claude")
    assert api.get("/api/search").json()["search"]["status"] == "searching"

    event = {"id": claimed["id"], "lines": ["[agent] PHASE: FILTERING"], "filtering": True}
    assert api.post("/api/runner/events", headers=AUTH, json=event).status_code == 204
    state = api.get("/api/search").json()
    assert state["runner_connected"] is True
    assert state["search"]["status"] == "filtering"
    assert state["search"]["logs"] == ["[agent] PHASE: FILTERING"]

    (data / "results.json").write_text(json.dumps([job(1000001)]))
    final = finish_search(api, claimed["id"])
    assert (final["status"], final["total"]) == ("completed", 1)
    assert [j["id"] for j in api.get("/api/results").json()["jobs"]] == ["linkedin-1000001"]
    assert api.post("/api/runner/events", headers=AUTH, json=event).status_code == 409


def test_error_keeps_previous_results(api, data):
    (data / "results.json").write_text(json.dumps([job(1000001)]))
    final = finish_search(api, start_search(api), "The 'claude' CLI is not installed")
    assert final["status"] == "error"
    assert final["error"] == "The 'claude' CLI is not installed"
    assert len(api.get("/api/results").json()["jobs"]) == 1


@pytest.mark.parametrize("content", [None, "{not json", '{"jobs": []}'])
def test_invalid_results_end_in_error(api, data, content):
    if content is not None:
        (data / "results.json").write_text(content)
    final = finish_search(api, start_search(api))
    assert final["status"] == "error"
    assert "results.json" in final["error"]


def test_restarted_runner_closes_the_search(api):
    start_search(api)
    assert api.post("/api/runner/claim", headers=AUTH).json() == {"work": None}
    assert api.get("/api/search").json()["search"]["status"] == "error"


# --- Validation and filters ------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://linkedin.com.evil.example/jobs/view/1000002"},
        {"url": "javascript:alert(1)"},
        {"url": "https://www.linkedin.com/jobs/devops-jobs"},
        {"match": 69},
        {"match": 120},
        {"work_mode": "onsite"},
        {"min_salary": 20000, "max_salary": 29000},
        {"min_salary": 50000, "max_salary": 40000},
        {"posted_date": str(date.today() - timedelta(days=8))},
        {"posted_date": "yesterday"},
        {"technologies": ["php"]},
        {"company": ""},
        {"url": "https://www.linkedin.com/jobs/view/1000001"},  # same job, another URL
    ],
)
def test_discards_jobs(api, data, change):
    (data / "results.json").write_text(json.dumps([job(1000001), job(1000002, **change)]))
    final = finish_search(api, start_search(api))
    assert (final["status"], final["total"]) == ("completed", 1)
    assert any("Discarded" in line for line in final["logs"])
    assert [j["id"] for j in json.loads((data / "results.json").read_text())] == ["linkedin-1000001"]


@pytest.mark.parametrize(("work_modes", "total"), [(["remote", "hybrid", "onsite"], 1), (["remote"], 0)])
def test_work_mode_not_stated(api, data, work_modes, total):
    api.put("/api/preferences", json=PREFS | {"work_modes": work_modes})
    (data / "results.json").write_text(json.dumps([job(1000001, work_mode=None)]))
    assert finish_search(api, start_search(api))["total"] == total


def test_salary_in_currencies_with_large_amounts(api):
    prefs = PREFS | {"min_salary": 120_000_000, "currency": "COP"}
    assert api.put("/api/preferences", json=prefs).status_code == 200


def test_unlisted_salary_follows_the_preference(api, data):
    api.put("/api/preferences", json=PREFS | {"accept_unlisted_salary": False})
    (data / "results.json").write_text(json.dumps([job(1000001), job(1000002, max_salary=35000)]))
    finish_search(api, start_search(api))
    assert [j["id"] for j in api.get("/api/results").json()["jobs"]] == ["linkedin-1000002"]


def test_sorts_limits_and_cleans_the_url(api, data):
    jobs = [job(1000000 + i, match=70 + i) for i in range(5)]
    jobs[4]["url"] += "?trackingId=abc"
    (data / "results.json").write_text(json.dumps(jobs))
    finish_search(api, start_search(api))
    final = api.get("/api/results").json()["jobs"]
    assert [j["match"] for j in final] == [74, 73, 72]
    assert "?" not in final[0]["url"]


# --- Applications ----------------------------------------------------------------


@pytest.fixture
def with_cv(api, data):
    (data / "results.json").write_text(json.dumps([job(1000001), job(1000002)]))
    upload_cv(api)
    return api


def batch(api: TestClient, *numbers: int, **body):
    """A batch without interruptions with the primary CV, unless told otherwise."""
    cv = {"kind": "existing", "cv_id": api.get("/api/cvs").json()[0]["id"]}
    body = {"job_ids": [str(n) for n in numbers or (1000001,)], "mode": "uninterrupted", "cv": cv} | body
    return api.post("/api/batches", json=body)


def apply_to(api: TestClient, *numbers: int):
    return batch(api, *(numbers or (1000001,)))


def claim(api: TestClient):
    return api.post("/api/runner/claim", headers=AUTH).json()["work"]


def finish_application(api: TestClient, **changes) -> dict:
    body = {"id": "1000001", "error": None} | changes
    assert api.post("/api/runner/finish", headers=AUTH, json=body).status_code == 204
    return api.get("/api/applications").json()[0]


SUBMITTED = {
    "outcome": "submitted", "summary": "CV attached", "questions": [],
    "evidence": {"confirmation_text": "Your application was sent.", "url": "https://es.linkedin.com/ok"},
}  # fmt: skip


def test_complete_application(with_cv):
    state = apply_to(with_cv).json()
    assert [a["status"] for a in state["applications"]] == ["queued"] and state["batches"][0]["status"] == "running"
    assert apply_to(with_cv).status_code == 409  # one batch at a time
    assert claim(with_cv) == {"type": "application", "id": "1000001", "model": "m-apply", "submit": True}
    assert with_cv.get("/api/applications").json()[0]["submit"] is True
    event = {"id": "1000001", "lines": ["[chrome] navigate"]}
    assert with_cv.post("/api/runner/events", headers=AUTH, json=event).status_code == 204
    # While the agent is working it cannot be marked as submitted.
    assert with_cv.patch("/api/applications/1000001", json={"status": "submitted"}).status_code == 409

    sent = finish_application(with_cv, result=SUBMITTED)
    assert (sent["status"], sent["summary"], sent["logs"], sent["submit"]) == (
        "submitted", "CV attached", ["[chrome] navigate"], False,
    )
    assert sent["submission"]["by"] == "agent" and sent["submission"]["portal"] == "linkedin.com"
    assert sent["submission"]["evidence"] == "Your application was sent."
    for status in ("interview", "offer"):
        r = with_cv.patch("/api/applications/1000001", json={"status": status})
        assert r.json()["applications"][0]["status"] == status
    assert [h["status"] for h in r.json()["applications"][0]["history"]] == [
        "queued", "applying", "submitted", "interview", "offer",
    ]
    assert apply_to(with_cv).status_code == 409  # already submitted: not repeated


def test_application_requirements(api, data):
    (data / "results.json").write_text(json.dumps([job(1000001)]))
    body = {"job_ids": ["1000001"], "mode": "uninterrupted", "cv": {"kind": "generated"}}
    assert "profile" in api.post("/api/batches", json=body).json()["detail"]
    upload_cv(api)
    assert api.post("/api/batches", json=body).status_code == 409
    assert batch(api, 9999999).status_code == 409
    assert batch(api, 1000001, cv=None).status_code == 409  # without interruptions it needs a CV
    assert api.post("/api/batches", json={"job_ids": ["1; ls"], "mode": "review"}).status_code == 422
    assert api.patch("/api/applications/1000001", json={"status": "ready"}).status_code == 422
    assert api.get("/api/applications").json() == [] and api.get("/api/batches").json() == []


def test_failed_application_needs_attention_and_can_be_retried(with_cv, data):
    apply_to(with_cv)
    claim(with_cv)
    failed = finish_application(with_cv, error="Chrome is not connected")
    assert (failed["status"], failed["attention"]["reason"]) == ("needs_attention", "error")
    assert failed["attention"]["detail"] == "Chrome is not connected"
    assert with_cv.get("/api/batches").json()[0]["pause_reason"] == "needs_attention"
    (data / "results.json").write_text("[]")  # does not depend on it still being in the results
    retried = with_cv.post("/api/applications/1000001/resolve", json={"action": "retry"}).json()
    assert retried["applications"][0]["status"] == "queued" and retried["applications"][0]["attention"] is None
    with_cv.post(f"/api/batches/{retried['batches'][0]['id']}/resume")
    assert claim(with_cv) is None  # the agent may have used the portal before failing: it rests as usual
    stored = json.loads((data / "batches.json").read_text())
    (data / "batches.json").write_text(json.dumps(stored | {"portal_clock": {}}))  # the wait is over
    claim(with_cv)
    assert finish_application(with_cv)["attention"]["detail"] == "Claude did not report a result."


def test_abandoned_application_is_never_retried_by_itself(with_cv):
    apply_to(with_cv, 1000001, 1000002)
    with_cv.post("/api/search")
    assert claim(with_cv)["type"] == "search"
    assert claim(with_cv)["id"] == "1000001"  # the runner abandoned the search
    assert claim(with_cv) is None  # it restarted: the one it was applying to may have been sent
    [first, second] = with_cv.get("/api/applications").json()
    assert (first["status"], first["attention"]["reason"]) == ("needs_attention", "interrupted")
    assert second["status"] == "queued" and with_cv.get("/api/batches").json()[0]["status"] == "paused"


def test_application_with_another_cv(with_cv):
    other = upload_cv(with_cv, "Other.pdf").json()[0]["id"]
    body = {"cv": {"kind": "existing", "cv_id": other}}
    assert batch(with_cv, 1000001, **body).json()["applications"][0]["cv"] == {"id": other, "name": "Other"}
    assert with_cv.delete(f"/api/cvs/{other}").status_code == 409  # in use


# --- AI tasks --------------------------------------------------------------------

REQUIREMENT = {
    "requirement": "Kubernetes", "mandatory": True, "status": "missing",
    "detail": "Not in the profile", "impact": "high", "improvement": "Deploy a project",
}
CV = {
    "language": "es", "name": "Ana Peña", "headline": "Desarrolladora <b>", "contact": ["ana@example.com"],
    "summary": "Resumen & más",
    "experience": [{"title": "Dev", "company": "ACME", "location": "Madrid", "period": "2020 a 2024", "achievements": ["Migré la API"]}],
    "projects": [], "skills": [{"category": "Lenguajes", "items": ["Python"]}],
    "education": [], "certifications": [], "languages": ["Español"], "warnings": ["Falta el teléfono"],
}


def create_task(api: TestClient, **body):
    return api.post("/api/tasks", json=body)


def complete(api: TestClient, result: dict | None, error: str | None = None) -> dict:
    id_ = claim(api)["id"]
    event = {"id": id_, "lines": ["[start]"]}
    assert api.post("/api/runner/events", headers=AUTH, json=event).status_code == 204
    body = {"id": id_, "error": error, "result": result}
    assert api.post("/api/runner/finish", headers=AUTH, json=body).status_code == 204
    return next(t for t in api.get("/api/tasks").json() if t["id"] == id_)


def test_analysis(with_cv):
    cv = with_cv.get("/api/cvs").json()[0]
    assert create_task(with_cv, type="analysis", job_id="1000001").json()[0]["status"] == "pending"
    assert create_task(with_cv, type="analysis", job_id="1000001").status_code == 409
    final = complete(with_cv, {
        "full_posting": True, "summary": "Fits", "profile_match": None, "requirements": [REQUIREMENT],
        "cvs": [{"cv_id": i, "match": 60, "reason": ""} for i in (cv["id"], "invented")],
    })
    assert (final["status"], final["logs"]) == ("completed", ["[start]"])
    assert [c["name"] for c in final["result"]["cvs"]] == ["My CV"]

    # If the repetition fails, the previous analysis is kept.
    create_task(with_cv, type="analysis", job_id="1000001")
    final = complete(with_cv, {"summary": "incomplete"})
    assert final["status"] == "error" and "invalid result" in final["error"]
    assert final["result"]["summary"] == "Fits"


def test_review(with_cv):
    cv = with_cv.get("/api/cvs").json()[0]["id"]
    create_task(with_cv, type="review", cv_id=cv)
    assert with_cv.delete(f"/api/cvs/{cv}").status_code == 409
    review = {"summary": "Good", "coverage": 70, "omissions": [], "improvements": [], "discrepancies": []}
    assert complete(with_cv, review)["result"] == review
    with_cv.delete(f"/api/cvs/{cv}")
    assert with_cv.get("/api/tasks").json() == []


def test_generates_a_cv(with_cv, data):
    assert "profile" in create_task(with_cv, type="cv").json()["detail"]
    with_cv.put("/api/profile", json={"content": "# Ana"})
    create_task(with_cv, type="cv", job_id="1000001")
    final = complete(with_cv, CV)
    assert final["status"] == "completed", final["error"]
    new = with_cv.get("/api/cvs").json()[0]
    assert final["result"] == {"cv_id": new["id"]}
    assert (new["generated"], new["primary"], new["job_id"]) == (True, False, "1000001")
    assert (new["file_name"], new["warnings"]) == ("CV Ana Peña.pdf", ["Falta el teléfono"])
    assert with_cv.get(f"/api/cvs/{new['id']}/pdf").content.startswith(b"%PDF-")


def test_cv_text_is_not_interpreted_as_html():
    html = render_html(GeneratedCv.model_validate(CV))
    assert "Desarrolladora &lt;b&gt;" in html and "Resumen &amp; más" in html
    assert "Formación" not in html  # no empty sections


def test_invalid_tasks(api, with_cv):
    for body in ({"type": "bash"}, {"type": "analysis", "job_id": "../x"}):
        assert create_task(api, **body).status_code == 422
    for body in (
        {"type": "analysis"}, {"type": "analysis", "job_id": "9999999"}, {"type": "review", "cv_id": "x"},
    ):
        assert create_task(api, **body).status_code == 409
    assert api.get("/api/tasks").json() == []


def test_abandoned_task(with_cv):
    create_task(with_cv, type="analysis", job_id="1000001")
    assert claim(with_cv)["type"] == "task"
    assert claim(with_cv) is None
    assert with_cv.get("/api/tasks").json()[0]["status"] == "error"


@pytest.mark.parametrize(("enabled", "expected"), [(True, ["1000001"]), (False, [])])
def test_good_jobs_are_compared_automatically(with_cv, data, enabled, expected):
    with_cv.put("/api/preferences", json=PREFS | {"auto_compare": enabled})
    run_id = start_search(with_cv)
    (data / "results.json").write_text(json.dumps([job(1000001, match=80), job(1000002, match=79)]))
    finish_search(with_cv, run_id)
    assert [t["job_id"] for t in with_cv.get("/api/tasks").json()] == expected


# --- Alerts -----------------------------------------------------------------------


def test_finished_search_raises_an_alert(api, data):
    run_id = start_search(api)
    (data / "results.json").write_text(json.dumps([job(1000001)]))
    finish_search(api, run_id)
    [alert] = api.get("/api/alerts").json()
    assert (alert["kind"], alert["values"], alert["seen"]) == ("search_finished", {"count": 1}, False)
    assert alert["text"] == "The job search has finished. Jobs found: 1."
    assert api.post(f"/api/alerts/{alert['id']}/seen").status_code == 204
    assert api.get("/api/alerts").json()[0]["seen"] is True
    assert api.post("/api/alerts/missing/seen").status_code == 404


def test_failed_search_alert_follows_the_language(api):
    api.put("/api/preferences/language", json={"language": "es"})
    finish_search(api, start_search(api), error="boom")
    [alert] = api.get("/api/alerts").json()
    assert alert["kind"] == "search_failed"
    assert alert["text"].startswith("La búsqueda")


def test_search_alert_can_be_turned_off(api, data):
    assert api.get("/api/preferences").json()["notify_on_search_finish"] is True
    r = api.put("/api/preferences/notify-on-search-finish", json={"enabled": False})
    assert r.json()["notify_on_search_finish"] is False
    finish_search(api, start_search(api), error="boom")
    assert api.get("/api/alerts").json() == []


def test_desktop_alert_receives_the_rendered_text(tmp_path):
    shown = []
    (tmp_path / "preferences.json").write_text(json.dumps(PREFS))
    app = create_app(tmp_path, TOKEN, desktop_alert=lambda kind, text: shown.append((kind, text)))
    with TestClient(app, base_url="http://localhost:3000") as client:
        assert client.get("/api/installation").json()["desktop_alerts"] is True
        finish_search(client, start_search(client), error="boom")
    assert shown[0][0] == "search_failed"


# --- Interview -------------------------------------------------------------------


def test_interview(api, data):
    assert create_task(api, type="interview").status_code == 409  # no documents or answers
    assert api.delete("/api/profile/interview").status_code == 409
    first = {"question": "Name?", "answer": "Ana"}
    second = {"question": "Languages?", "answer": ""}
    assert create_task(api, type="interview", answers=[first]).status_code == 202
    assert api.post("/api/profile/interview/save").status_code == 409  # running

    # If it fails, it is retried without losing the answers.
    assert complete(api, None, "out of quota")["answers"] == [first]
    assert api.post("/api/profile/interview/save").status_code == 409  # no draft
    create_task(api, type="interview")
    round_ = {"profile": "# Ana " + "x" * 5000, "questions": [{"question": "Languages?", "hint": ""}]}
    final = complete(api, round_)
    assert (final["result"], final["answers"]) == (round_, [first])

    create_task(api, type="interview", answers=[second])
    final = complete(api, {"profile": "# Ana", "questions": []})
    assert final["answers"] == [first, second]
    assert api.get("/api/profile").json() == {"content": ""}  # nothing is saved unless asked

    (data / "profile.md").write_text("# Previous")
    assert api.post("/api/profile/interview/save").json() == {"content": "# Ana"}
    assert (data / "profile.previous.md").read_text() == "# Previous"
    assert api.get("/api/tasks").json() == []


def test_discarding_the_interview_does_not_touch_the_profile(api):
    api.put("/api/profile", json={"content": "# Mine"})
    create_task(api, type="interview")
    complete(api, {"profile": "# Other", "questions": []})
    assert api.delete("/api/profile/interview").json() == []
    assert api.get("/api/profile").json() == {"content": "# Mine"}


# --- Models --------------------------------------------------------------------


def test_recommended_models_if_not_set(api, data):
    (data / "preferences.json").write_text(json.dumps({k: v for k, v in PREFS.items() if k != "models"}))
    models = api.get("/api/preferences").json()["models"]
    assert models["claude"]["search"] == "claude-sonnet-5-5"
    assert models["codex"]["cv"] == "gpt-6.3-astra"


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("claude", ["m-search", "m-apply", "m-analysis", "m-cv", "m-cv"]),
        ("codex", ["x-search", "m-apply", "x-analysis", "", ""]),
    ],
)
def test_each_work_item_carries_its_model(with_cv, provider, expected):
    api = with_cv
    api.put("/api/preferences", json=PREFS | {"ai_provider": provider})
    api.put("/api/profile", json={"content": "# Profile"})
    cv_id = api.get("/api/cvs").json()[0]["id"]
    number = api.get("/api/results").json()["jobs"][0]["url"].rsplit("-", 1)[-1].rsplit("/", 1)[-1]
    assert api.post("/api/search").status_code == 202
    assert batch(api, int(number)).status_code == 202
    for body in (
        {"type": "analysis", "job_id": number},
        {"type": "review", "cv_id": cv_id},
        {"type": "cv"},
    ):
        assert api.post("/api/tasks", json=body).status_code == 202
    work = [api.post("/api/runner/claim", headers=AUTH).json()["work"] for _ in expected]
    assert [w["model"] for w in work] == expected


# --- Several applications and the template ---------------------------------------


def test_several_applications_at_once(with_cv, data):
    (data / "results.json").write_text(json.dumps([job(1000001), job(1000002), job(1000003)]))
    assert batch(with_cv, cv=None, job_ids=[]).status_code == 422
    assert batch(with_cv, 1000001, 9999999).status_code == 409
    assert with_cv.get("/api/applications").json() == []  # all or none
    state = batch(with_cv, 1000001, 1000002, 1000003).json()
    assert [a["id"] for a in state["applications"]] == ["1000001", "1000002", "1000003"]
    assert state["batches"][0]["job_ids"] == ["1000001", "1000002", "1000003"]
    assert state["batches"][0]["progress"]["queued"] == 3


def test_template(api, data):
    def upload_template(content=b"%PDF-1.7"):
        return api.put("/api/template", content=content, headers={"X-File-Name": quote("Diseño.pdf")})

    assert api.get("/api/template").json() is None
    assert api.get("/api/template/pdf").status_code == 409
    assert upload_template(b"hello").status_code == 415
    assert upload_template().json()["name"] == "Diseño"
    assert api.get("/api/template/pdf").content == b"%PDF-1.7"
    assert api.get("/api/cvs").json() == []  # not a CV to apply with
    api.delete("/api/template")
    assert api.get("/api/template").json() is None and not (data / "template.pdf").exists()


def test_design_is_applied_without_losing_sections():
    design = {
        "sections": [
            {"key": "languages", "title": "<Lenguas>", "column": "sidebar"},
            {"key": "summary", "title": "", "column": "main"},
        ],
        "sidebar_side": "right", "font": "serif", "accent_color": "#ffff00",
        "header_background": "red; } body { display: none", "sidebar_background": "#102030",
        "centered_header": True, "uppercase_headings": True, "underlined_headings": False,
    }
    html = render_html(GeneratedCv.model_validate(CV | {"design": design}))
    assert "<aside><h2>&lt;Lenguas&gt;</h2>" in html
    assert "display: none" not in html  # an invalid color is ignored
    assert "h2, .headline { color: #1d2126; }" in html  # yellow does not read on white
    assert html.index("Perfil</h2>") < html.index("Experiencia</h2>") < html.index("Conocimientos</h2>")


# --- Portals ---------------------------------------------------------------------


def test_portals(api, data):
    def save(*domains):
        portals = [{"name": "X", "domain": d} for d in domains]
        return api.put("/api/preferences/portals", json={"portals": portals})

    old = {k: v for k, v in PREFS.items() if k != "portals"}
    (data / "preferences.json").write_text(json.dumps(old))
    assert api.get("/api/preferences").json()["portals"] == PREFS["portals"]  # default

    r = save("linkedin.com", "https://www.InfoJobs.net/offers?x=1")
    assert [p["domain"] for p in r.json()["portals"]] == ["linkedin.com", "infojobs.net"]
    assert r.json()["job_titles"] == PREFS["job_titles"]
    for bad in ([], ["a.com", "a.com"], ["localhost"], ["127.0.0.1"], ["x.local"], ["a.com),Bash(*"], ["com"]):
        assert save(*bad).status_code == 422, bad


def test_jobs_from_other_portals(api, data):
    infojobs = {"name": "InfoJobs", "domain": "infojobs.net"}
    api.put("/api/preferences", json=PREFS | {"portals": [*PREFS["portals"], infojobs]})

    def other(n, url):
        return job(1000000 + n, id=f"other-{n}", url=url)

    (data / "results.json").write_text(json.dumps([
        job(1000001),
        other(2, "https://www.infojobs.net/madrid/kam/of-i1?utm_source=x&id=7"),
        other(3, "https://infojobs.net/madrid/kam/of-i1?id=7"),  # the same one
        other(4, "https://www.infojobs.net/"),
        other(5, "https://infojobs.net.evil.example/of-i2"),
        other(6, "https://other.com/of-i3"),
    ]))
    assert finish_search(api, start_search(api))["total"] == 2
    first, second = api.get("/api/results").json()["jobs"]
    assert (first["key"], first["portal"]) == ("1000001", "LinkedIn")
    assert (second["portal"], second["url"]) == ("InfoJobs", "https://www.infojobs.net/madrid/kam/of-i1?id=7")

    # When the portal is removed, the jobs already found are kept and can be applied to.
    api.put("/api/preferences/portals", json={"portals": PREFS["portals"]})
    upload_cv(api)
    r = batch(api, int(second["key"], 16) if False else second["key"])
    assert (r.status_code, r.json()["applications"][0]["job"]["portal"]) == (202, "InfoJobs")


def test_recommend_portals(api):
    assert create_task(api, type="portals").status_code == 202
    good = {"name": "InfoJobs", "domain": "www.infojobs.net", "country": "Spain", "specialized": False,
            "reason": "", "access": "limited"}
    final = complete(api, {"summary": "Two", "portals": [good, good, good | {"domain": "not valid"}]})
    assert final["status"] == "completed", final["error"]
    assert [p["domain"] for p in final["result"]["portals"]] == ["infojobs.net"]
    assert final["result"]["search_criteria"] == {
        "job_titles": PREFS["job_titles"], "locations": PREFS["locations"],
    }


# --- A CV for each job --------------------------------------------------------------


def batch_with_cv(api, *numbers, **options):
    return batch(api, *numbers, cv={"kind": "generated"}, **options)


def statuses(api) -> dict:
    return {a["id"]: a["status"] for a in api.get("/api/applications").json()}


def test_a_cv_per_job_without_interruptions(with_cv, data):
    (data / "results.json").write_text(json.dumps([job(1000001), job(1000002)]))
    with_cv.put("/api/profile", json={"content": "# Ana"})
    assert batch_with_cv(with_cv, 1000001, 1000002).status_code == 202
    assert statuses(with_cv) == {"1000001": "creating_cv", "1000002": "creating_cv"}
    assert with_cv.patch("/api/applications/1000001", json={"status": "submitted"}).status_code == 409

    complete(with_cv, CV)
    assert statuses(with_cv)["1000001"] == "queued"  # no approval step
    assert claim(with_cv)["id"] == "1000001"  # strict order: the second CV waits for its turn
    finish_application(with_cv, result=SUBMITTED)
    assert complete(with_cv, None, "out of quota")["status"] == "error"
    assert statuses(with_cv) == {"1000001": "submitted", "1000002": "needs_attention"}
    failed = next(a for a in with_cv.get("/api/applications").json() if a["id"] == "1000002")
    assert failed["attention"]["reason"] == "cv_failed" and "out of quota" in failed["attention"]["detail"]
    assert with_cv.get("/api/batches").json()[0]["pause_reason"] == "needs_attention"


def test_stopping_while_the_cv_is_created(with_cv):
    with_cv.put("/api/profile", json={"content": "# Ana"})
    state = batch_with_cv(with_cv, 1000001).json()
    stopped = with_cv.post(f"/api/batches/{state['batches'][0]['id']}/stop").json()
    assert stopped["applications"] == [] and stopped["batches"][0]["status"] == "stopped"
    assert with_cv.get("/api/tasks").json() == []


# --- Posts from the LinkedIn wall ----------------------------------------------------


def post(days: int = 1, pattern="posts/ana_hiring-kam-activity-{}-WgNJ", **changes) -> dict:
    moment = datetime.now(timezone.utc) - timedelta(days=days)
    number = int(moment.timestamp() * 1000) << 22
    url = "https://es.linkedin.com/" + pattern.format(number)
    return job(1, id=f"linkedin-{number}", url=url, how_to_apply="Email to hr@company.cl") | changes


@pytest.mark.parametrize(
    "pattern",
    [
        "posts/ana_hiring-kam-activity-{}-WgNJ",
        "posts/alvi%C3%B1a_kam-ugcPost-{}-a_B?utm_source=x",
        "feed/update/urn:li:activity:{}/",
        "feed/update/urn%3Ali%3Ashare%3A{}",
    ],
)
def test_post(pattern):
    j = Job.model_validate(post(3, pattern, posted_date="2020-01-01"))
    assert (j.type, j.portal, j.key) == ("post", "LinkedIn", j.id.removeprefix("linkedin-"))
    # The date comes from the number, not from what the AI says.
    assert j.posted_date == (datetime.now(timezone.utc) - timedelta(days=3)).date()
    assert "?" not in j.url


@pytest.mark.parametrize("path", ["company/rappi", "in/ana", "posts/ana", "posts/x-activity-123-a", "feed/"])
def test_link_that_is_not_a_post(path):
    with pytest.raises(ValidationError):
        Job.model_validate(job(1, url=f"https://www.linkedin.com/{path}"))


@pytest.mark.parametrize(
    ("types", "portal", "accepted"),
    [
        (["jobs"], "linkedin.com", ["job"]),
        (["posts"], "linkedin.com", ["post"]),
        (["jobs", "posts"], "linkedin.com", ["job", "post"]),
        (["jobs", "posts"], "infojobs.net", ["post"]),
    ],
)
def test_search_types(types, portal, accepted):
    prefs = Preferences.model_validate(
        PREFS | {"search_types": types, "portals": [{"name": "X", "domain": portal}]}
    )
    valid, _ = validate_jobs([job(1000001), post(), post(30)], prefs)
    assert sorted(j.type for j in valid) == sorted(accepted)


def test_invalid_search_types(api):
    for types in ([], ["feed"]):
        assert api.put("/api/preferences", json=PREFS | {"search_types": types}).status_code == 422


def test_applying_to_a_post_does_not_use_chrome(with_cv, data):
    p = post()
    (data / "results.json").write_text(json.dumps([p]))
    key = p["id"].removeprefix("linkedin-")
    batch(with_cv, key)
    assert claim(with_cv) is None  # the agent never gets a post
    [application] = with_cv.get("/api/applications").json()
    assert application["status"] == "needs_attention" and application["submit"] is False
    assert application["attention"]["reason"] == "email_application"
    assert application["attention"]["detail"] == "Email to hr@company.cl"
    sent = with_cv.post(f"/api/applications/{key}/resolve", json={"action": "mark_sent"}).json()
    assert sent["applications"][0]["submission"]["by"] == "person"


# --- Companies of interest -------------------------------------------------------------


def test_companies(api):
    items = [{"name": "CCU", "website": "https://www.ccu.cl/careers"}, {"name": "Rappi"}]
    r = api.put("/api/preferences/companies", json={"companies": items})
    assert r.json()["companies"] == [{"name": "CCU", "website": "ccu.cl"}, {"name": "Rappi", "website": None}]
    # Previous format: just the name.
    assert api.put("/api/preferences", json=PREFS | {"companies": ["CCU"]}).json()["companies"][0]["website"] is None
    for bad in ([{"name": "A"}, {"name": "a"}], [{"name": "A", "website": "localhost"}], [{"name": ""}]):
        assert api.put("/api/preferences/companies", json={"companies": bad}).status_code == 422


def test_jobs_on_a_companys_website():
    prefs = Preferences.model_validate(PREFS | {"companies": [{"name": "CCU", "website": "ccu.cl"}]})
    jobs = [job(n, id=str(n), url=f"https://{h}/position/{n}") for n, h in enumerate(("careers.ccu.cl", "other.cl"))]
    valid, discarded = validate_jobs(jobs, prefs)
    assert [j.portal for j in valid] == ["CCU"] and len(discarded) == 1


def test_recommend_companies(api):
    create_task(api, type="companies")
    base = {"sector": "Beverages", "country": "Chile", "reason": "", "confirmed_openings": True}
    sites = {"CCU": "https://ccu.cl/x", "ccu": None, "Rappi": "not valid", "Other": "cl.linkedin.com"}
    result = complete(api, {"summary": "", "companies": [base | {"name": n, "website": w} for n, w in sites.items()]})
    assert {c["name"]: c["website"] for c in result["result"]["companies"]} == {"CCU": "ccu.cl", "Rappi": None, "Other": None}
    assert result["result"]["search_criteria"]["job_titles"] == PREFS["job_titles"]


# --- Evaluate a job from its link ------------------------------------------------------

EVALUATION = {
    "error": None,
    "job": {
        "title": "KAM", "company": "", "location": "Santiago", "work_mode": None, "min_salary": None,
        "max_salary": None, "posted_date": None, "technologies": ["x" * 150], "how_to_apply": "",
        "active": False,
    },
    "analysis": {
        "full_posting": True, "summary": "Fits", "profile_match": 73, "requirements": [REQUIREMENT], "cvs": [],
    },
}  # fmt: skip


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        ("linkedin.com/jobs/collections/recommended/?currentJobId=4502742615&x=1", "https://www.linkedin.com/jobs/view/4502742615/"),
        ("http://www.infojobs.net/offer/1?utm_source=a&id=2", "https://www.infojobs.net/offer/1?id=2"),
        (" https://cl.linkedin.com/jobs/view/kam-at-x-4502742615?trk=a ", "https://cl.linkedin.com/jobs/view/kam-at-x-4502742615"),
    ],
)
def test_pasted_link(link, expected):
    assert pasted_url(link) == expected


def test_evaluate_a_job(with_cv):
    url = "https://www.company.cl/careers/7"
    create_task(with_cv, type="evaluation", url=url, text=" TEXT ")
    assert create_task(with_cv, type="evaluation", url=url).status_code == 409
    final = complete(with_cv, EVALUATION)
    assert final["result"]["active"] is False and "analysis" not in final["result"]
    evaluated, key = final["result"]["job"], final["job_id"]
    assert (evaluated["key"], evaluated["match"], evaluated["company"]) == (key, 73, "Company not stated")
    assert evaluated["id"] == f"evaluation-{key}"
    analysis = next(t for t in with_cv.get("/api/tasks").json() if t["type"] == "analysis")
    assert (analysis["job_id"], analysis["result"]["summary"]) == (key, "Fits")

    # It serves the same purpose as a job from the search.
    assert create_task(with_cv, type="analysis", job_id=key).status_code == 202
    state = with_cv.post("/api/batches", json={"job_ids": [key], "mode": "review"}).json()
    assert state["applications"][0]["job"]["title"] == "KAM"
    assert [t["type"] for t in with_cv.delete(f"/api/evaluations/{key}").json()] == ["analysis"]
    assert with_cv.delete(f"/api/evaluations/{key}").status_code == 409


def test_invalid_evaluation(api):
    for url in (None, "https://127.0.0.1/x", "https://www.linkedin.com/company/ccu", "file:///etc/passwd", "hello"):
        assert create_task(api, type="evaluation", url=url).status_code in (409, 422)
    assert create_task(api, type="evaluation", url="https://a.cl/1").status_code == 409  # no CV or profile


# --- Jobs with an application do not reappear ----------------------------------------------


def test_jobs_with_an_application_are_hidden(with_cv, data):
    jobs = [job(1000001), job(1000002, location="Seville")]  # same company and title
    (data / "results.json").write_text(json.dumps(jobs))
    apply_to(with_cv)
    r = with_cv.get("/api/results").json()
    assert ([j["key"] for j in r["jobs"]], r["applied"]) == (["1000002"], 1)
    with_cv.post("/api/applications/1000001/skip")  # a skipped job is not "already applied"
    assert with_cv.get("/api/results").json()["applied"] == 0


def test_search_discards_already_applied_jobs(with_cv, data):
    (data / "results.json").write_text(json.dumps([job(1000001, title="Gestión de KAM", company="Ñandú S.A.")]))
    apply_to(with_cv)
    claim(with_cv)
    finish_application(with_cv, result=SUBMITTED)
    with_cv.patch("/api/applications/1000001", json={"status": "rejected"})
    run = start_search(with_cv)
    (data / "results.json").write_text(json.dumps([
        job(1000001),
        job(1000003, title="GESTION de kam", company="Ñandú SA"),  # the same one, with another link
        job(1, title="Gestión de KAM", company="Ñandú S.A.", location="Z", url="https://other.cl/kam", id="o"),
        job(1000004, title="Gestión de KAM", company="Other"),
    ]))  # fmt: skip
    state = finish_search(with_cv, run)
    assert state["total"] == 1 and sum("already has an application" in x for x in state["logs"]) >= 2
    assert [j["key"] for j in with_cv.get("/api/results").json()["jobs"]] == ["1000004"]


@pytest.mark.parametrize("company", ["Confidencial", "Confidential", "Company not stated"])
def test_two_confidential_companies_are_not_the_same(with_cv, data, company):
    (data / "results.json").write_text(json.dumps([job(n, company=company) for n in (1000001, 1000002)]))
    apply_to(with_cv)
    assert with_cv.get("/api/results").json()["applied"] == 1


# --- Profile from a CV ----------------------------------------------------------------


def test_profile_from_a_cv(with_cv, data):
    cv = with_cv.get("/api/cvs").json()[0]["id"]
    with_cv.put("/api/profile", json={"content": "# Previous"})
    create_task(with_cv, type="profile", cv_id=cv)
    assert create_task(with_cv, type="profile", cv_id=cv).status_code == 409
    assert with_cv.post("/api/profile/draft/save").status_code == 409  # not finished yet
    complete(with_cv, {"profile": "# New", "warnings": ["A date is missing."]})
    assert with_cv.get("/api/profile").json()["content"] == "# Previous"  # until reviewed
    assert with_cv.post("/api/profile/draft/save").json()["content"] == "# New"
    assert (data / "profile.previous.md").read_text() == "# Previous"
    assert with_cv.get("/api/tasks").json() == []


def test_discard_the_profile_from_a_cv(with_cv):
    cv = with_cv.get("/api/cvs").json()[0]["id"]
    for _ in range(2):  # the second draft replaces the first
        create_task(with_cv, type="profile", cv_id=cv)
        complete(with_cv, {"profile": "# New", "warnings": []})
    assert len(with_cv.get("/api/tasks").json()) == 1
    assert with_cv.delete("/api/profile/draft").json() == []
    assert with_cv.get("/api/profile").json()["content"] == ""
    assert create_task(with_cv, type="profile", cv_id="0" * 32).status_code == 409


def test_pdf_metadata_only_has_the_title():
    with pypdfium2.PdfDocument(render_pdf(GeneratedCv.model_validate(CV))) as pdf:
        assert {k: v for k, v in pdf.get_metadata_dict().items() if v} == {"Title": "CV Ana Peña"}


# --- Maximize the match ---------------------------------------------------------------


def improvement(*ids: str, **changes) -> dict:
    jobs = [{"job_id": i, "match": 60, "reason": "", "gaps": []} for i in ids]
    return {"profile": "# Ana, improved", "changes": ["Negotiation"], "questions": [], "jobs": jobs} | changes


def analysis(match: int) -> dict:
    return {
        "full_posting": True, "summary": "", "profile_match": match, "requirements": [REQUIREMENT], "cvs": [],
    }  # fmt: skip


def start_improvement(api, *ids: str, **options):
    return api.post("/api/improvements", json={"job_ids": ids, **options})


@pytest.fixture
def with_profile(with_cv):
    with_cv.put("/api/profile", json={"content": "# Ana"})
    return with_cv


def test_improve_the_match(with_profile, data):
    assert create_task(with_profile, type="improvement").status_code == 409  # cannot start this way
    assert start_improvement(with_profile, "1000001").status_code == 202
    assert start_improvement(with_profile, "1000002").status_code == 409  # one at a time
    complete(with_profile, analysis(62))  # the job is analyzed first
    question = {"question": "Have you negotiated?", "hint": ""}
    round_ = complete(with_profile, improvement("1000001", questions=[question]))
    assert round_["type"] == "improvement" and round_["result"]["jobs"][0]["initial_match"] == 62

    answers = [{"question": "Have you negotiated?", "answer": "Yes"}]
    assert create_task(with_profile, type="improvement", answers=answers).status_code == 202
    assert with_profile.post("/api/improvements/save", json={"job_ids": []}).status_code == 409
    last = improvement("1000001")
    last["jobs"][0]["match"] = 81
    round_ = complete(with_profile, last)
    assert round_["answers"] == answers
    assert [(j["initial_match"], j["match"]) for j in round_["result"]["jobs"]] == [(62, 81)]
    assert with_profile.get("/api/profile").json()["content"] == "# Ana"  # until saved

    (data / "results.json").write_text("[]")  # a later search does not prevent finishing
    assert with_profile.post("/api/improvements/save", json={"job_ids": ["1000009"]}).status_code == 409
    done = with_profile.post("/api/improvements/save", json={"job_ids": ["1000001"]}).json()
    assert done["profile"] == "# Ana, improved" and done["applications"] == []
    assert [(t["type"], t["job_id"]) for t in done["tasks"]] == [("analysis", "1000001"), ("cv", "1000001")]
    assert (data / "profile.previous.md").read_text() == "# Ana"


def test_improve_and_apply_in_batch(with_profile):
    # One of the jobs already had a CV, made with the previous profile.
    create_task(with_profile, type="cv", job_id="1000001")
    complete(with_profile, CV)
    start_improvement(with_profile, "1000001", "1000002", "1000001", apply=True)
    complete(with_profile, analysis(50))
    complete(with_profile, None, error="Could not be read")  # the analysis may fail
    round_ = complete(with_profile, improvement("1000002", "1000001"))
    assert [(j["job_id"], j["initial_match"]) for j in round_["result"]["jobs"]] == [("1000001", 50), ("1000002", 60)]
    done = with_profile.post("/api/improvements/save", json={"job_ids": ["1000001"]}).json()
    # Only the profile is saved: the CVs are decided in the batch, with the improved profile.
    assert done["applications"] == [] and all(t["type"] != "improvement" for t in done["tasks"])
    assert done["batch_draft"] == {"job_ids": ["1000001", "1000002"], "before": 55, "after": 60}
    assert with_profile.get("/api/profile").json() == {"content": "# Ana, improved"}


def test_incomplete_and_discarded_improvement(with_profile):
    assert with_profile.delete("/api/improvements").status_code == 409
    start_improvement(with_profile, "1000001", "1000002")
    complete(with_profile, analysis(50))
    complete(with_profile, analysis(50))
    round_ = complete(with_profile, improvement("1000001"))
    assert round_["status"] == "error" and "all the jobs" in round_["error"]
    assert "improvement" not in [t["type"] for t in with_profile.delete("/api/improvements").json()]
    assert with_profile.get("/api/profile").json()["content"] == "# Ana"


def test_improving_requires_a_profile_and_jobs(with_cv):
    assert start_improvement(with_cv, "1000001").status_code == 409
    assert with_cv.get("/api/tasks").json() == []
    with_cv.put("/api/profile", json={"content": "# Ana"})
    assert start_improvement(with_cv, "1000001", "7654321").status_code == 409  # does not exist
    assert start_improvement(with_cv).status_code == 422
    assert with_cv.get("/api/tasks").json() == []


def test_first_run_without_preferences(tmp_path):
    api = TestClient(create_app(tmp_path, TOKEN), base_url="http://localhost:3000")
    initial = api.get("/api/preferences").json()
    assert initial["job_titles"] == [] and initial["locations"] == []
    for route, body in (("search", None), ("tasks", {"type": "portals"}), ("tasks", {"type": "companies"})):
        r = api.post(f"/api/{route}", json=body)
        assert r.status_code == 409 and "at least one job title" in r.json()["detail"]
    assert api.put("/api/preferences/portals", json={"portals": initial["portals"]}).status_code == 200
    assert api.put("/api/preferences", json=initial).status_code == 422
    assert api.put("/api/preferences", json=initial | {"job_titles": ["Analyst"], "locations": ["Chile"]}).status_code == 200
    assert api.post("/api/search").status_code == 202


def test_the_web_app_is_served_with_the_nginx_headers(tmp_path):
    from app.web import HEADERS, serve_web

    nginx = (Path(__file__).parents[2] / "frontend/nginx.conf").read_text("utf-8")
    assert all(value in nginx for value in HEADERS.values())
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>hello</p>", "utf-8")
    (web / "a.js").write_text("1", "utf-8")
    (tmp_path / "data").mkdir()
    app = create_app(tmp_path / "data", TOKEN, 4321)
    serve_web(app, web)
    api = TestClient(app, base_url="http://localhost:4321")
    index = api.get("/")
    assert "hello" in index.text and index.headers["cache-control"] == "no-cache"
    assert api.get("/a.js").headers["content-type"].startswith("text/javascript")
    for response in (index, api.get("/api/health")):
        assert HEADERS.items() <= {c: response.headers.get(c) for c in HEADERS}.items()
    assert api.get("/../data/preferences.json").status_code == 404
    assert api.get("/api/health", headers={"Origin": "http://localhost:3000"}).status_code == 403
    assert api.get("/api/health", headers={"Origin": "http://localhost:4321"}).status_code == 200
    assert api.get("/", headers={"Host": "other.web"}).status_code == 400
    own = {"Host": "jobhunter.localhost:4321", "Origin": "http://jobhunter.localhost:4321"}
    assert api.get("/api/health", headers=own).status_code == 200
    for foreign in ("http://other.localhost:4321", "http://jobhunter.localhost:3000", "http://jobhunter.localhost.web:4321"):
        assert api.get("/api/health", headers={"Origin": foreign}).status_code == 403
    assert api.get("/api/health", headers={"Host": "other.localhost:4321"}).status_code == 400


def test_cv_fonts_ship_with_the_app():
    pdf = pypdfium2.PdfDocument(render_pdf(GeneratedCv.model_validate(CV)))
    objects = [o for o in pdf[0].get_objects() if isinstance(o, pypdfium2.PdfTextObj)]
    assert {o.get_font().get_family_name() for o in objects} == {"Lato"}


def test_chosen_chrome(api, data):
    assert api.get("/api/browser").json() is None
    (data / "browser.json").write_text('{"id": "abcdefgh", "name": "Laptop"}', "utf-8")
    assert api.get("/api/browser").json()["name"] == "Laptop"
    assert api.delete("/api/browser").status_code == 200
    assert api.get("/api/browser").json() is None


def test_installation_checks(api):
    agent = {"version": "2.1", "logged_in": True, "problem": None}
    data = {"os": "windows", "agents": {"claude": agent, "codex": agent | {"version": None, "logged_in": False}}}
    for type_, result in (("diagnostics", data), ("chrome", {"name": "Laptop"})):
        assert api.post("/api/tasks", json={"type": type_}).status_code == 202
        work = api.post("/api/runner/claim", headers=AUTH).json()["work"]
        if type_ == "chrome":
            assert work["provider"] == "claude" and work["model"] == "m-search"
        api.post("/api/runner/finish", headers=AUTH, json={"id": work["id"], "result": result})
        task = next(t for t in api.get("/api/tasks").json() if t["type"] == type_)
        assert task["status"] == "completed" and task["result"] == result


def test_import_from_the_web(tmp_path, api):
    assert api.get("/api/installation").json() == {"can_import": False, "desktop_alerts": False}
    assert api.post("/api/installation/import", json={"folder": "/x"}).status_code == 404

    calls = []
    data = tmp_path / "new"
    data.mkdir()
    new = TestClient(create_app(data, TOKEN, import_data=calls.append), base_url="http://localhost:3000")
    assert new.get("/api/installation").json() == {"can_import": True, "desktop_alerts": False}
    new.post("/api/tasks", json={"type": "diagnostics"})
    assert new.post("/api/installation/import", json={"folder": "/x"}).status_code == 409 and not calls
    work = new.post("/api/runner/claim", headers=AUTH).json()["work"]
    new.post("/api/runner/finish", headers=AUTH, json={"id": work["id"], "error": "x"})
    assert new.post("/api/installation/import", json={"folder": " /x "}).status_code == 204
    assert calls == [Path("/x")]


def test_external_ai(api, data):
    route = "/api/external-ai"
    assert api.get(route).json() is None
    connection = {"base_url": "https://api.example.com/v1/chat/completions/", "model": "house/m:free", "api_key": "secret"}
    public = {"base_url": "https://api.example.com/v1", "model": "house/m:free", "has_api_key": True}
    assert api.put(route, json=connection).json() == public == api.get(route).json()
    file = data / "external-ai.json"
    if os.name == "posix":
        assert file.stat().st_mode & 0o077 == 0
    # Without a new key the saved one is kept, unless the service changes.
    assert api.put(route, json=connection | {"model": "other", "api_key": None}).json()["has_api_key"]
    assert json.loads(file.read_text())["api_key"] == "secret"
    assert not api.put(route, json=connection | {"base_url": "https://other.com", "api_key": None}).json()["has_api_key"]
    assert "secret" not in file.read_text()

    assert api.put(route, json=connection | {"base_url": "http://localhost:11434/v1"}).status_code == 200
    for address in ("http://example.com/v1", "file:///etc", "https://a:b@example.com", "example.com", "https://x.com/?a=1"):
        assert api.put(route, json=connection | {"base_url": address}).status_code == 422
    for change in ({"model": ""}, {"model": "--x"}, {"api_key": "a\nb"}):
        assert api.put(route, json=connection | change).status_code == 422

    assert api.put("/api/preferences/provider", json={"provider": "api"}).json()["ai_provider"] == "api"
    api.post("/api/tasks", json={"type": "connection"})
    work = api.post("/api/runner/claim", headers=AUTH).json()["work"]
    assert work["provider"] == "api" and work["model"] == ""
    test = {"model": "m", "tools": True}
    api.post("/api/runner/finish", headers=AUTH, json={"id": work["id"], "result": test})
    assert api.get("/api/tasks").json()[0]["result"] == test
    api.delete(route)
    assert api.get(route).json() is None and api.get("/api/tasks").json() == [] and not file.exists()


def test_window_links(tmp_path, api):
    route = "/api/installation/open-link"
    assert api.post(route, json={"url": "https://x.com"}).status_code == 404
    opened = []
    client = TestClient(create_app(tmp_path, TOKEN, open_link=opened.append), base_url="http://localhost:3000")
    assert client.post(route, json={"url": "https://x.com/a?b=1&c"}).status_code == 204
    own = "http://jobhunter.localhost:3000/api/cvs/1/pdf"
    assert client.post(route, json={"url": own}).status_code == 204
    for url in ("http://x.com", "file:///etc/passwd", "javascript:alert(1)", "https://x.com/ --a", "--help"):
        assert client.post(route, json={"url": url}).status_code == 422
    assert opened == ["https://x.com/a?b=1&c", own]

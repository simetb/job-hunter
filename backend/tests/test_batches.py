"""Batches of applications: pacing, scheduler, review, outcomes and the person's actions."""

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.apply_migration import migrate_applications
from app.models import ApplyPacing, Job, Pacing, Portal, SavedPreferences, pacing_key
from app.store import Conflict, Store
from tests.test_api import CV, PREFS, job, post

START = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
SENT = {
    "outcome": "submitted", "summary": "Done", "questions": [],
    "evidence": {"confirmation_text": "Your application was sent.", "url": "https://es.linkedin.com/ok"},
}  # fmt: skip


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(tmp_path: Path, clock: Clock) -> Store:
    (tmp_path / "preferences.json").write_text(json.dumps(PREFS))
    s = Store(tmp_path, clock=clock, rng=random.Random(1))
    s.upload_cv(b"%PDF-1.7", "Main.pdf")
    return s


def put_jobs(store: Store, *numbers: int, **changes) -> list[str]:
    jobs = [job(n, **changes) for n in numbers]
    store.results_path.write_text(json.dumps(jobs))
    return [str(n) for n in numbers]


def uninterrupted(store: Store, ids: list[str]) -> None:
    store.create_batch(ids, "uninterrupted", {"kind": "existing", "cv_id": store.docs.cvs()[0]["id"]})


def statuses(store: Store) -> dict[str, str]:
    return {a["id"]: a["status"] for a in store.applications()}


def batch(store: Store) -> dict:
    return store.batches()[0]


def run_one(store: Store, result=SENT, error=None) -> str:
    work = store.claim()
    assert work and work["type"] == "application" and work["submit"] is True
    store.finish(work["id"], error, result)
    return work["id"]


# --- Pacing in the preferences ------------------------------------------------------------


def test_pacing_defaults_and_validation():
    pacing = ApplyPacing()
    assert pacing.for_key("linkedin.com") == Pacing(min_minutes=3, max_minutes=6, daily_cap=25)
    assert pacing.for_key("infojobs.net") == pacing.other == Pacing(min_minutes=1, max_minutes=2, daily_cap=None)
    with pytest.raises(ValidationError):
        Pacing(min_minutes=5, max_minutes=2)
    for bad in ({"min_minutes": 0, "max_minutes": 2}, {"min_minutes": 1, "max_minutes": 241}, {"min_minutes": 1, "max_minutes": 2, "daily_cap": 501}):
        with pytest.raises(ValidationError):
            Pacing(**bad)
    assert SavedPreferences.model_validate(PREFS).apply_pacing == pacing  # old files get the default


def test_pacing_key():
    prefs = SavedPreferences.model_validate(PREFS | {"portals": [Portal(name="InfoJobs", domain="infojobs.net").model_dump()]})
    infojobs = Job.model_validate(job(1000001, url="https://www.infojobs.net/madrid/kam/of-i1", id="other-1"))
    assert pacing_key(infojobs, prefs) == "infojobs.net"
    linkedin_only = prefs.model_copy(update={"portals": []})  # LinkedIn counts even if not in the list
    assert pacing_key(Job.model_validate(job(1000002)), linkedin_only) == "linkedin.com"
    assert pacing_key(infojobs, linkedin_only) == "other"


# --- Creating batches ---------------------------------------------------------------------


def test_creation_rules(store):
    ids = put_jobs(store, 1000001, 1000002)
    with pytest.raises(Conflict, match="Choose the CV"):
        store.create_batch(ids, "uninterrupted")
    with pytest.raises(Conflict, match="complete your professional profile"):
        store.create_batch(ids, "uninterrupted", {"kind": "generated"})
    with pytest.raises(Conflict):
        store.create_batch(["9999999"], "review")
    assert store.applications() == [] and store.batches() == []  # all or nothing
    uninterrupted(store, ids)
    assert batch(store)["progress"] == {
        "total": 2, "submitted": 0, "skipped": 0, "needs_attention": 0, "queued": 2, "applying": 0,
    }
    with pytest.raises(Conflict, match="in progress"):
        uninterrupted(store, ids)


def test_a_repeated_job_is_refused_unless_skipped_or_needing_attention(store):
    [first, second] = put_jobs(store, 1000001, 1000002)
    uninterrupted(store, [first])
    run_one(store)
    store.batches()
    # Finish the batch, then try again with a submitted one.
    store.claim()
    with pytest.raises(Conflict, match="already in progress or submitted"):
        uninterrupted(store, [first, second])
    uninterrupted(store, [second])
    store.skip(second)
    store.claim()
    uninterrupted(store, [second])  # skipped: the record is reused
    assert len(store.applications()) == 2


def test_review_mode_waits_for_the_person(store):
    ids = put_jobs(store, 1000001, 1000002)
    cv = store.docs.cvs()[0]["id"]
    store.create_batch(ids, "review", first={"action": "continue", "cv_id": cv})
    assert statuses(store) == {"1000001": "queued", "1000002": "awaiting_review"}
    assert batch(store)["next_job_id"] == "1000001"
    run_one(store)
    assert store.claim() is None  # waits for the decision, with an alert
    assert [a["kind"] for a in store.alerts.list()] == ["batch_awaiting_review"]
    store.claim()
    assert len(store.alerts.list()) == 1  # only once
    store.review("1000002", {"action": "continue", "cv_id": cv})
    assert statuses(store)["1000002"] == "queued"


def test_review_with_a_recommended_cv(store):
    ids = put_jobs(store, 1000001)
    with pytest.raises(Conflict, match="profile"):
        store.create_batch(ids, "review", first={"action": "create_cv"})
    store.docs.replace_profile("# Ana")
    store.create_batch(ids, "review", first={"action": "create_cv"})
    assert statuses(store) == {"1000001": "creating_cv"}


def test_a_recommended_cv_returns_to_review_and_a_failure_needs_attention(store):
    store.docs.replace_profile("# Ana")
    ids = put_jobs(store, 1000001, 1000002)
    store.results_path.write_text(json.dumps([job(1000001), job(1000002, title="Another position")]))
    store.create_batch(ids, "review", first={"action": "create_cv"})
    work = store.claim()
    assert work["type"] == "task"  # the CV task runs; no application is dispatched
    store.finish(work["id"], None, CV)
    first = store.applications()[0]
    assert first["status"] == "awaiting_review" and first["cv"]["name"]  # the person sees it before it is used
    store.review("1000002", {"action": "create_cv"})
    work = store.claim()
    store.finish(work["id"], "out of quota", None)
    second = store.applications()[1]
    assert (second["status"], second["attention"]["reason"]) == ("needs_attention", "cv_failed")


# --- Scheduler ------------------------------------------------------------------------------


def test_strict_order_and_pacing_between_jobs(store, clock):
    ids = put_jobs(store, 1000003, 1000001, 1000002)
    uninterrupted(store, ids)
    assert run_one(store) == "1000003"
    assert statuses(store)["1000003"] == "submitted"
    assert store.claim() is None  # pacing: 3 to 6 minutes on LinkedIn
    waiting = batch(store)["waiting_until"]
    wait = (datetime.fromisoformat(waiting) - clock.now).total_seconds()
    assert 180 <= wait <= 360
    clock.advance(minutes=2, seconds=59)
    assert batch(store)["waiting_until"] and store.claim() is None
    clock.advance(minutes=3, seconds=2)
    assert batch(store)["waiting_until"] is None
    assert run_one(store) == "1000001"
    clock.advance(minutes=7)
    assert run_one(store) == "1000002"
    assert store.claim() is None
    assert batch(store)["status"] == "completed" and batch(store)["finished"]
    [alert] = [a for a in store.alerts.list() if a["kind"] == "batch_finished"]
    assert alert["values"]["sent"] == 3


def test_tasks_run_while_the_portal_rests(store, clock):
    ids = put_jobs(store, 1000001, 1000002)
    uninterrupted(store, ids)
    run_one(store)
    store.create_task("analysis", "1000002")
    work = store.claim()
    assert work and work["type"] == "task"


def test_other_websites_use_their_own_pace(store, clock):
    store.results_path.write_text(json.dumps([
        job(n, id=f"other-{n}", url=f"https://www.infojobs.net/madrid/kam/of-i{n}") for n in (1000001, 1000002)
    ]))
    prefs = store.preferences()
    store.save_portals([*prefs.portals, Portal(name="InfoJobs", domain="infojobs.net")])
    ids = [j.key for j in store._read_results()["jobs"]]
    store.save_pacing(ApplyPacing(portals={"infojobs.net": Pacing(min_minutes=1, max_minutes=2, daily_cap=None)}))
    uninterrupted(store, ids)
    work = store.claim()
    store.finish(work["id"], None, SENT)
    assert store.claim() is None
    assert batch(store)["waiting_until"] is not None
    clock.advance(minutes=2, seconds=1)  # 1 to 2 minutes, not LinkedIn's 3 to 6
    assert store.claim()["id"] == ids[1]


def test_daily_cap_pauses_and_resumes_the_next_day(store, clock):
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=2)}))
    ids = put_jobs(store, 1000001, 1000002, 1000003)
    uninterrupted(store, ids)
    run_one(store)
    clock.advance(minutes=2)
    run_one(store)
    clock.advance(minutes=2)
    assert store.claim() is None
    b = batch(store)
    assert (b["status"], b["pause_reason"], b["paused_portal"]) == ("paused", "daily_limit", "linkedin.com")
    assert b["resume_on"] == (clock.now.astimezone().date() + timedelta(days=1)).isoformat()
    [alert] = [a for a in store.alerts.list() if a["kind"] == "batch_daily_limit"]
    assert alert["values"]["limit"] == 2 and alert["values"]["portal"] == "LinkedIn"
    with pytest.raises(Conflict, match="daily limit for LinkedIn"):
        store.resume_batch(b["id"])
    assert statuses(store)["1000003"] == "queued"
    clock.advance(days=1)
    assert run_one(store) == "1000003"  # the app was open the next day: it resumes by itself
    assert batch(store)["pause_reason"] is None


def test_raising_the_cap_allows_resuming_today(store, clock):
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=1)}))
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store)
    clock.advance(minutes=2)
    store.claim()
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=5)}))
    store.resume_batch(batch(store)["id"])
    assert run_one(store) == "1000002"


def test_manual_submissions_do_not_count_for_the_cap(store, clock):
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=1)}))
    ids = put_jobs(store, 1000001, 1000002)
    uninterrupted(store, ids)
    store.claim()
    store.finish("1000001", None, {"outcome": "needs_attention", "reason": "salary", "detail": "d", "questions": ["Salary"]})
    store.resolve("1000001", {"action": "mark_sent"})  # by the person
    store.resume_batch(batch(store)["id"])
    clock.advance(minutes=2)
    assert run_one(store) == "1000002"


# --- Outcomes ------------------------------------------------------------------------------


def test_submitted_without_evidence_is_not_a_submission(store):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, {"outcome": "submitted", "summary": "x", "evidence": {"confirmation_text": "  ", "url": ""}})
    [first, _] = store.applications()
    assert (first["status"], first["attention"]["reason"], first["submission"]) == ("needs_attention", "no_confirmation", None)
    assert first["submit"] is False and batch(store)["pause_reason"] == "needs_attention"


def test_needs_attention_pauses_the_batch_and_raises_an_alert(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    result = {"outcome": "needs_attention", "reason": "salary", "detail": "It asks for salary", "questions": ["Salary"] * 20, "summary": "s"}
    run_one(store, result)
    [first, _] = store.applications()
    assert first["attention"]["reason"] == "salary" and len(first["attention"]["questions"]) == 12
    assert (batch(store)["status"], batch(store)["pause_reason"]) == ("paused", "needs_attention")
    [alert] = store.alerts.list()
    assert alert["kind"] == "batch_needs_attention" and alert["values"]["reason_code"] == "salary"
    assert alert["values"]["reason"] == "The form asks for your desired salary"
    clock.advance(hours=1)
    assert store.claim() is None  # nothing runs until the person resumes
    store.resume_batch(batch(store)["id"])
    assert run_one(store) == "1000002"  # the blocked job is passed over


def test_invalid_result_and_runner_error(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, {"outcome": "maybe"})
    first = store.applications()[0]
    assert first["attention"] == first["attention"] | {"reason": "error", "detail": "Claude did not report a result."}
    store.resume_batch(batch(store)["id"])
    clock.advance(minutes=10)
    run_one(store, None, "Chrome is not connected")
    assert store.applications()[1]["attention"]["detail"] == "Chrome is not connected"


def test_external_urls_must_be_https(store):
    uninterrupted(store, put_jobs(store, 1000001))
    run_one(store, SENT | {"evidence": {"confirmation_text": "Sent", "url": "javascript:alert(1)"}})
    assert store.applications()[0]["submission"]["url"] == ""


def test_posts_are_never_dispatched(store):
    p = post()
    store.results_path.write_text(json.dumps([p]))
    key = p["id"].removeprefix("linkedin-")
    uninterrupted(store, [key])
    assert store.claim() is None
    [a] = store.applications()
    assert (a["status"], a["submit"], a["attention"]["reason"]) == ("needs_attention", False, "email_application")
    assert a["attention"]["detail"] == "Email to hr@company.cl"
    assert batch(store)["pause_reason"] == "needs_attention"


def test_abandoned_application_becomes_interrupted(store):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    store.claim()
    assert store.claim() is None  # the runner restarted
    [first, second] = store.applications()
    assert (first["status"], first["attention"]["reason"], second["status"]) == ("needs_attention", "interrupted", "queued")
    assert batch(store)["status"] == "paused"


# --- Person's actions -------------------------------------------------------------------------


def test_pause_and_resume(store):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    b = batch(store)["id"]
    store.pause_batch(b)
    assert batch(store)["pause_reason"] == "person" and store.claim() is None
    store.resume_batch(b)
    assert store.claim()["id"] == "1000001"
    store.pause_batch(b)  # the running agent is not killed: it finishes
    assert statuses(store)["1000001"] == "applying"
    store.finish("1000001", None, SENT)
    assert statuses(store)["1000001"] == "submitted" and batch(store)["status"] == "paused"


def test_stop_removes_what_was_not_started(store, clock):
    [a, b, c] = put_jobs(store, 1000001, 1000002, 1000003)
    uninterrupted(store, [a])
    run_one(store)
    store.claim()  # completes the first batch
    uninterrupted(store, [b, c])
    clock.advance(minutes=7)  # LinkedIn rests after the first one
    assert store.claim()["id"] == b
    store.stop_batch(batch(store)["id"])
    assert statuses(store) == {"1000001": "submitted", "1000002": "applying"}
    assert batch(store)["status"] == "stopped"
    with pytest.raises(Conflict, match="no longer active"):
        store.pause_batch(batch(store)["id"])
    store.finish("1000002", None, SENT)
    assert statuses(store)["1000002"] == "submitted"


def test_skip(store):
    ids = put_jobs(store, 1000001, 1000002)
    store.results_path.write_text(json.dumps([job(1000001), job(1000002, title="Another position")]))
    uninterrupted(store, ids)
    store.skip("1000001")
    assert statuses(store)["1000001"] == "skipped"
    assert store.claim()["id"] == "1000002"
    with pytest.raises(Conflict, match="Wait for it to finish"):
        store.skip("1000002")
    store.finish("1000002", None, SENT)
    with pytest.raises(Conflict, match="cannot be skipped"):
        store.skip("1000002")
    assert [j.key for j in store.results()["jobs"]] == ["1000001"]  # the skipped one comes back to the results


def test_resolve_retry_and_mark_sent(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, {"outcome": "needs_attention", "reason": "captcha", "detail": "d"})
    b = batch(store)["id"]
    store.resolve("1000001", {"action": "retry"})
    a = store.applications()[0]
    assert a["status"] == "queued" and a["attention"] is None
    store.resume_batch(b)
    clock.advance(minutes=10)
    assert store.claim()["id"] == "1000001"  # earlier in order: next to run
    store.finish("1000001", None, SENT)
    with pytest.raises(Conflict, match="does not need your attention"):
        store.resolve("1000001", {"action": "mark_sent"})


def test_retry_without_active_batch_and_removal(store):
    uninterrupted(store, put_jobs(store, 1000001))
    run_one(store, {"outcome": "needs_attention", "reason": "other", "detail": "d"})
    with pytest.raises(Conflict, match="Only skipped"):
        store.remove_application("1000001")
    store.stop_batch(batch(store)["id"])
    with pytest.raises(Conflict, match="Apply to this job again"):
        store.resolve("1000001", {"action": "retry"})
    store.remove_application("1000001")
    assert store.applications() == []


def test_mark_sent_by_the_person(store):
    uninterrupted(store, put_jobs(store, 1000001))
    run_one(store, {"outcome": "needs_attention", "reason": "other", "detail": "d"})
    store.set_status("1000001", "submitted")
    a = store.applications()[0]
    assert (a["status"], a["submission"]["by"], a["submission"]["evidence"], a["attention"]) == ("submitted", "person", "", None)


def test_the_batch_survives_a_restart(store, tmp_path, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store)
    again = Store(tmp_path, clock=clock, rng=random.Random(2))
    assert again.claim() is None  # still resting: the clock is in batches.json
    clock.advance(minutes=7)
    assert again.claim()["id"] == "1000002"


# --- What must never send an application twice, too fast or over the limit -------------------------


@pytest.mark.parametrize(
    "error", ["The local runner was stopped.", "The 30-minute limit was exceeded.", "The agent exited with code -9."]
)
def test_a_run_cut_short_may_have_been_sent(store, clock, error):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, None, error)
    first = store.applications()[0]
    assert (first["status"], first["attention"]["reason"]) == ("needs_attention", "interrupted")
    assert "Check on the portal" in first["attention"]["detail"]


def test_a_failed_or_interrupted_run_still_rests_the_portal(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002, 1000003))
    run_one(store, None, "Chrome is not connected")
    store.resume_batch(batch(store)["id"])
    assert store.claim() is None and batch(store)["waiting_until"]  # the agent may have used the portal
    clock.advance(minutes=7)
    assert store.claim()["id"] == "1000002"
    assert store.claim() is None  # the runner restarted while applying
    store.resume_batch(batch(store)["id"])
    assert store.claim() is None and batch(store)["waiting_until"]
    clock.advance(minutes=7)
    assert store.claim()["id"] == "1000003"


def test_a_clock_turned_back_does_not_hold_the_batch(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store)
    clock.advance(days=-2)  # the computer's clock was corrected backwards
    waiting = datetime.fromisoformat(batch(store)["waiting_until"])
    assert waiting <= clock.now + timedelta(minutes=6)
    assert store.claim() is None  # still at least the minimum wait from now
    clock.advance(minutes=6, seconds=1)
    assert store.claim()["id"] == "1000002"


def test_an_unconfirmed_submission_counts_for_the_daily_limit(store, clock):
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=1)}))
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, {"outcome": "submitted", "summary": "x", "evidence": None})
    store.resolve("1000001", {"action": "mark_sent"})  # the person checked: it was sent
    store.resume_batch(batch(store)["id"])
    clock.advance(minutes=2)
    assert store.claim() is None
    assert batch(store)["pause_reason"] == "daily_limit"
    with pytest.raises(Conflict, match="daily limit"):
        store.resume_batch(batch(store)["id"])


def test_resume_checks_the_limit_of_the_job_that_comes_next(store, clock):
    store.results_path.write_text(json.dumps([
        job(1000001), job(1000002),
        job(1000003, id="other-1000003", url="https://www.infojobs.net/madrid/kam/of-i1000003"),
    ]))  # fmt: skip
    ids = [j.key for j in store._read_results()["jobs"]]
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=1)}))
    uninterrupted(store, ids)
    run_one(store)
    clock.advance(minutes=2)
    assert store.claim() is None and batch(store)["pause_reason"] == "daily_limit"
    store.skip(ids[1])  # the next LinkedIn job: what remains is on another website
    store.resume_batch(batch(store)["id"])
    assert store.claim()["id"] == ids[2]


def test_a_batch_held_by_the_daily_limit_can_be_kept_paused(store, clock):
    store.save_pacing(ApplyPacing(portals={"linkedin.com": Pacing(min_minutes=1, max_minutes=1, daily_cap=1)}))
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store)
    clock.advance(minutes=2)
    store.claim()
    store.pause_batch(batch(store)["id"])
    b = batch(store)
    assert (b["status"], b["pause_reason"], b["resume_on"]) == ("paused", "person", None)
    clock.advance(days=1)
    assert store.claim() is None  # it no longer resumes by itself
    store.resume_batch(b["id"])
    assert store.claim()["id"] == "1000002"


def test_already_applied_and_unknown_reasons(store, clock):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    run_one(store, {"outcome": "needs_attention", "reason": "already_applied", "detail": "Applied 2 days ago"})
    assert store.applications()[0]["attention"]["reason"] == "already_applied"
    store.resume_batch(batch(store)["id"])
    clock.advance(minutes=7)
    run_one(store, {"outcome": "needs_attention", "reason": "made_up", "detail": "d"})  # not lost for it
    assert store.applications()[1]["attention"]["reason"] == "other"


def test_one_attention_alert_per_batch_until_the_person_looks(store):
    store.docs.replace_profile("# Ana")
    ids = put_jobs(store, 1000001, 1000002, 1000003)
    store.create_batch(ids, "uninterrupted", {"kind": "generated"})
    for _ in ids:  # every recommended CV fails, for example because the AI is not signed in
        work = store.claim()
        store.finish(work["id"], "not signed in", None)
    assert set(statuses(store).values()) == {"needs_attention"}
    [alert] = [a for a in store.alerts.list() if a["kind"] == "batch_needs_attention"]
    store.alerts.mark_seen(alert["id"])
    store.resolve("1000001", {"action": "retry", "cv_id": store.docs.cvs()[0]["id"]})
    store.resume_batch(batch(store)["id"])
    run_one(store, {"outcome": "needs_attention", "reason": "salary", "detail": "d"})
    assert len([a for a in store.alerts.list() if a["kind"] == "batch_needs_attention"]) == 2


def test_the_same_vacancy_under_another_link_is_not_applied_to_twice(store, clock):
    copy = {"title": "Sales lead", "company": "Acme"}
    store.results_path.write_text(json.dumps([
        job(1000001, **copy),
        job(1000002, **copy, id="other-1000002", url="https://www.infojobs.net/madrid/sales/of-i1000002"),
    ]))  # fmt: skip
    linkedin, infojobs = [j.key for j in store._read_results()["jobs"]]
    with pytest.raises(Conflict, match="through another link"):
        uninterrupted(store, [linkedin, infojobs])  # twice in the same batch
    uninterrupted(store, [linkedin])
    run_one(store)
    store.claim()  # completes the batch
    with pytest.raises(Conflict, match='"Sales lead" at Acme is already in progress or submitted through another link'):
        uninterrupted(store, [infojobs])


def test_a_stopped_batch_leaves_nothing_queued_even_if_interrupted(store, monkeypatch):
    uninterrupted(store, put_jobs(store, 1000001, 1000002))
    writes = []
    original = store._write_batches
    monkeypatch.setattr(store, "_write_batches", lambda data: (writes.append(statuses(store)), original(data)))
    store.stop_batch(batch(store)["id"])
    assert writes == [{}]  # the queue was already empty when the batch was marked as stopped


# --- Migration of earlier applications --------------------------------------------------------


def old_application(number: str, status: str, **extra) -> dict:
    return {
        "id": number, "job": Job.model_validate(job(int(number))).model_dump(mode="json"), "cv": None,
        "status": status, "updated": "2026-01-02T10:00:00+00:00",
        "history": [{"status": status, "date": "2026-01-02T10:00:00+00:00"}],
        "summary": "", "logs": [], "model": "m", "todo": [], "error": "", "require_approval": False,
    } | extra  # fmt: skip


def test_old_applications_migrate_and_nothing_is_submitted(tmp_path, clock):
    (tmp_path / "preferences.json").write_text(json.dumps(PREFS))
    old = [
        old_application("1000001", "pending"),
        old_application("1000002", "ready"),
        old_application("1000003", "needs_action", todo=["Salary"]),
        old_application("1000004", "error", error="Boom"),
        old_application("1000005", "preparing"),
        old_application("1000006", "submitted"),
    ]
    (tmp_path / "applications.json").write_text(json.dumps(old))
    store = Store(tmp_path, clock=clock)
    by_id = {a["id"]: a for a in store.applications()}
    assert {k: v["status"] for k, v in by_id.items()} == {
        "1000001": "awaiting_review", "1000002": "needs_attention", "1000003": "needs_attention",
        "1000004": "needs_attention", "1000005": "needs_attention", "1000006": "submitted",
    }  # fmt: skip
    assert by_id["1000002"]["attention"]["reason"] == "legacy"
    assert by_id["1000003"]["attention"]["questions"] == ["Salary"]
    assert by_id["1000004"]["attention"] == by_id["1000004"]["attention"] | {"reason": "error", "detail": "Boom"}
    assert by_id["1000005"]["attention"]["reason"] == "interrupted"
    assert by_id["1000006"]["submission"]["by"] == "person"
    assert all(a["submit"] is False and "todo" not in a and "error" not in a for a in by_id.values())
    assert all(h["status"] != "preparing" for a in by_id.values() for h in a["history"])
    [migrated] = store.batches()
    assert (migrated["mode"], migrated["status"], migrated["pause_reason"], migrated["job_ids"]) == (
        "review", "paused", "person", ["1000001"],
    )
    assert store.claim() is None  # paused: nothing is sent until the person reviews and resumes
    assert list(tmp_path.parent.glob("backup-before-batch-apply-*")) or list(tmp_path.glob("backup-before-batch-apply-*"))


def test_migration_is_idempotent_and_writes_nothing_when_there_is_nothing_to_do(tmp_path):
    (tmp_path / "applications.json").write_text(json.dumps([old_application("1000001", "pending")]))
    assert migrate_applications(tmp_path) is True
    snapshot = (tmp_path / "applications.json").read_bytes(), (tmp_path / "batches.json").read_bytes()
    assert migrate_applications(tmp_path) is False
    assert ((tmp_path / "applications.json").read_bytes(), (tmp_path / "batches.json").read_bytes()) == snapshot

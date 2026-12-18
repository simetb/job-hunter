"""Application state in JSON files and the lifecycle of the work."""

import json
import random
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from .cv_pdf import render_pdf
from .documents import Documents
from .migration import migrate_data_dir
from .models import (
    INITIAL_PREFERENCES,
    OTHER_PORTALS,
    AlreadyApplied,
    Analysis,
    ApiConnection,
    ApplyPacing,
    ApplyOutcome,
    Company,
    CompanyScan,
    ConnectedChrome,
    ConnectionTest,
    CvProfile,
    Diagnostics,
    Evaluation,
    GeneratedCv,
    InterviewRound,
    Job,
    Language,
    ManualStatus,
    Portal,
    PortalScan,
    ProfileImprovement,
    Provider,
    Answer,
    Review,
    SavedPreferences,
    TaskType,
    job_key,
    pacing_key,
    validate_jobs,
)
from .alert_messages import OTHER_WEBSITES, attention_reason, render_alert
from .apply_migration import migrate_applications
from .alerts import Alerts
from .persistence import Conflict, now, write_json

SEARCH_ACTIVE = ("pending", "searching", "filtering")
IN_QUEUE = ("creating_cv", "awaiting_review", "queued")  # the agent has not opened the job yet
IN_PREPARATION = (*IN_QUEUE, "applying")
SUBMITTED = ("submitted", "interview", "offer", "rejected")
BATCH_ACTIVE = ("running", "paused")
MAX_BATCH_JOBS = 50
KEEP_FINISHED_BATCHES = 20
TASK_ACTIVE = ("pending", "running")
MAX_LOGS = 1000
RUNNER_CONNECTED_S = 10
RUNNER_LOST_S = 60
# Runner errors that may come after the agent pressed the submit button: the application may have been sent.
CUT_SHORT = re.compile(
    r"The local runner was stopped\.|The \d+-minute limit was exceeded\.|The agent exited with code -?\d+\."
)
INTERRUPTED_DETAIL = "The local runner stopped while applying. Check on the portal whether the application was sent."
GOOD_MATCH = 80  # match from which a job is compared automatically when the search ends
MAX_AUTO_COMPARISONS = 3


class Store:
    def __init__(
        self,
        data_dir: Path,
        clock: Callable[[], datetime] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        """`clock` (timezone-aware) and `rng` can be replaced, for the tests of the pacing."""
        # Data written by the Spanish-named versions is converted before anything reads it.
        migrate_data_dir(data_dir)
        migrate_applications(data_dir)  # applications from before batches existed
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._rng = rng or random.Random()
        self.batches_path = data_dir / "batches.json"
        self.preferences_path = data_dir / "preferences.json"
        self.results_path = data_dir / "results.json"
        self.run_path = data_dir / "run.json"
        self.applications_path = data_dir / "applications.json"
        self.tasks_path = data_dir / "tasks.json"
        self.external_ai_path = data_dir / "external-ai.json"
        self.docs = Documents(data_dir)
        self.alerts = Alerts()
        self.alerts.render = lambda kind, values: render_alert(kind, values, self._language())
        self._lock = threading.RLock()
        self._runner_seen: float | None = None
        self._started = time.monotonic()
        if not self.preferences_path.exists():  # first run
            self.save_preferences(INITIAL_PREFERENCES)

    # --- Preferences and results ---------------------------------------

    def preferences(self) -> SavedPreferences:
        return SavedPreferences.model_validate_json(self.preferences_path.read_bytes())

    def _complete_preferences(self) -> SavedPreferences:
        prefs = self.preferences()
        if not prefs.job_titles or not prefs.locations:
            raise Conflict("Enter at least one job title and one location in the search settings.")
        return prefs

    def save_preferences(self, prefs: SavedPreferences) -> None:
        with self._lock:
            write_json(self.preferences_path, prefs.model_dump())

    def _update_preferences(self, **changes: Any) -> SavedPreferences:
        with self._lock:
            prefs = self.preferences().model_copy(update=changes)
            self.save_preferences(prefs)
            return prefs

    def save_portals(self, portals: list[Portal]) -> SavedPreferences:
        return self._update_preferences(portals=portals)

    def save_companies(self, companies: list[Company]) -> SavedPreferences:
        return self._update_preferences(companies=companies)

    def save_provider(self, provider: Provider) -> SavedPreferences:
        return self._update_preferences(ai_provider=provider)

    def _language(self) -> str:
        try:
            return self.preferences().language
        except (OSError, ValueError):
            return "en"

    def save_notify_on_search_finish(self, enabled: bool) -> SavedPreferences:
        return self._update_preferences(notify_on_search_finish=enabled)

    def save_language(self, language: Language) -> SavedPreferences:
        return self._update_preferences(language=language)

    def external_ai(self) -> dict[str, Any] | None:
        """The saved connection, without the key: only the runner reads that."""
        data = self._read_external_ai()
        if data is None:
            return None
        return {"base_url": data["base_url"], "model": data["model"], "has_api_key": bool(data["api_key"])}

    def _read_external_ai(self) -> dict[str, Any] | None:
        return json.loads(self.external_ai_path.read_bytes()) if self.external_ai_path.exists() else None

    def save_external_ai(self, connection: ApiConnection) -> None:
        with self._lock:
            data = connection.model_dump()
            if data["api_key"] is None:
                previous = self._read_external_ai()
                # A service's key is never sent to another one.
                same = previous and previous["base_url"] == data["base_url"]
                data["api_key"] = previous["api_key"] if previous and same else ""
            write_json(self.external_ai_path, data)  # only the user can read it
            self._forget_connection()

    def remove_external_ai(self) -> None:
        with self._lock:
            self.external_ai_path.unlink(missing_ok=True)
            self._forget_connection()

    def _forget_connection(self) -> None:
        """The previous connection test no longer holds."""
        tasks = self.tasks()
        current = [t for t in tasks if t["type"] != "connection"]
        if len(current) < len(tasks):
            write_json(self.tasks_path, current)

    def _already_applied(self) -> AlreadyApplied:
        # A skipped job goes back to the results: the person may choose it again.
        return AlreadyApplied([a["job"] for a in self.applications() if a["status"] != "skipped"])

    def results(self) -> dict[str, Any]:
        """Jobs of the last search, without those that already have an application."""
        data = self._read_results()
        applied = self._already_applied()
        new = [j for j in data["jobs"] if j not in applied]
        return data | {"jobs": new, "applied": len(data["jobs"]) - len(new)}

    def _read_results(self) -> dict[str, Any]:
        if not self.results_path.exists():
            return {"jobs": [], "discarded": [], "error": None}
        try:
            jobs, discarded = validate_jobs(json.loads(self.results_path.read_bytes()))
        except ValueError as exc:
            return {"jobs": [], "discarded": [], "error": f"results.json is not valid: {exc}"}
        return {"jobs": jobs, "discarded": discarded, "error": None}

    def _job(self, job_id: str) -> Job:
        """A job from the results, evaluated by its link or with an application."""
        for job in self._read_results()["jobs"]:
            if job.key == job_id:
                return job
        for task in self.tasks():
            if task["type"] == "evaluation" and task["job_id"] == job_id and task["result"]:
                return Job.model_validate(task["result"]["job"])
            if task["type"] == "improvement":  # may outlast the search results
                for chosen in task["jobs"]:
                    if chosen["job_id"] == job_id:
                        return Job.model_validate(chosen["job"])
        if application := self._find(self.applications(), job_id):
            return Job.model_validate(application["job"])
        raise Conflict("The job is no longer available.")

    def import_data(self, copy: Callable[[], Any]) -> None:
        """Replace the data with that of another installation. Waits until nothing is running."""
        with self._lock:
            run = self._read_run()
            busy = (run and run["status"] in SEARCH_ACTIVE) or any(
                t["status"] in TASK_ACTIVE for t in self.tasks()
            )
            if busy or any(a["status"] in IN_PREPARATION for a in self.applications()):
                raise Conflict("Work is in progress. Wait for it to finish before importing the data.")
            copy()

    # --- Search ----------------------------------------------------------

    def _read_run(self) -> dict[str, Any] | None:
        return json.loads(self.run_path.read_bytes()) if self.run_path.exists() else None

    def _close(self, run: dict[str, Any], error: str | None) -> None:
        run["status"] = "error" if error else "completed"
        run["error"] = error
        run["finished"] = now()

    def _seconds_without_runner(self) -> float:
        return time.monotonic() - (self._runner_seen or self._started)

    def state(self) -> dict[str, Any]:
        with self._lock:
            run = self._read_run()
            without_runner = self._seconds_without_runner()
            if run and run["status"] in ("searching", "filtering") and without_runner > RUNNER_LOST_S:
                self._close(run, "The local runner stopped responding during the search.")
                write_json(self.run_path, run)
            if without_runner > RUNNER_LOST_S:
                self._abandon("The local runner stopped responding.")
            if run:
                run.pop("preferences")
            connected = self._runner_seen is not None and without_runner < RUNNER_CONNECTED_S
            return {"search": run, "runner_connected": connected}

    def start_search(self) -> None:
        with self._lock:
            run = self._read_run()
            if run and run["status"] in SEARCH_ACTIVE:
                raise Conflict("A search is already in progress.")
            prefs = self._complete_preferences()
            write_json(
                self.run_path,
                {
                    "id": uuid.uuid4().hex,
                    "provider": prefs.ai_provider,
                    "model": prefs.model_for("search"),
                    "status": "pending",
                    "created": now(),
                    "finished": None,
                    "error": None,
                    "total": None,
                    "logs": [],
                    "preferences": prefs.model_dump(),
                },
            )

    # --- Operations of the local runner ------------------------------------

    def claim(self) -> dict[str, Any] | None:
        """Hand over the next work: search, applications and tasks, in that order."""
        with self._lock:
            self._runner_seen = time.monotonic()
            # There is a single runner: if it asks for work, it abandoned the previous one.
            self._abandon("The local runner restarted.")
            run = self._read_run()
            if run and run["status"] in ("searching", "filtering"):
                self._close(run, "The local runner restarted during the search.")
                write_json(self.run_path, run)
            elif run and run["status"] == "pending":
                run["status"] = "searching"
                write_json(self.run_path, run)
                return {
                    "type": "search",
                    "id": run["id"],
                    "provider": run["provider"],
                    "model": run.get("model", ""),
                }

            if work := self._claim_application():
                return work

            tasks = self.tasks()
            task = next((t for t in tasks if t["status"] == "pending"), None)
            if task is None:
                return None
            task["status"] = "running"
            write_json(self.tasks_path, tasks)
            return {
                "type": "task",
                "id": task["id"],
                "provider": task["provider"],
                "model": task.get("model", ""),
            }

    def _active_run(self, run_id: str) -> dict[str, Any]:
        self._runner_seen = time.monotonic()
        run = self._read_run()
        if not run or run["id"] != run_id or run["status"] not in ("searching", "filtering"):
            raise Conflict("The search is no longer active.")
        return run

    def record_events(self, run_id: str, lines: list[str], filtering: bool) -> None:
        with self._lock:
            if applications := self._applying(run_id):
                if lines:
                    current = self._find(applications, run_id)
                    current["logs"] = (current["logs"] + lines)[-MAX_LOGS:]
                    write_json(self.applications_path, applications)
                return
            if tasks := self._running(run_id):
                if lines:
                    task = self._find(tasks, run_id)
                    task["logs"] = (task["logs"] + lines)[-MAX_LOGS:]
                    write_json(self.tasks_path, tasks)
                return
            run = self._active_run(run_id)
            if not lines and not filtering:
                return  # heartbeat only
            run["logs"] = (run["logs"] + lines)[-MAX_LOGS:]
            if filtering:
                run["status"] = "filtering"
            write_json(self.run_path, run)

    def finish(self, run_id: str, error: str | None, result: Any = None) -> None:
        with self._lock:
            if applications := self._applying(run_id):
                self._finish_application(self._find(applications, run_id), error, result)
                write_json(self.applications_path, applications)
                return
            if tasks := self._running(run_id):
                task = self._find(tasks, run_id)
                self._finish_task(task, error, result)
                self._split_analysis(tasks, task)
                write_json(self.tasks_path, tasks)
                self._cv_finished(task)
                return
            run = self._active_run(run_id)
            if error is None:
                error = self._validate_results(run)
            self._close(run, error)
            write_json(self.run_path, run)
            if self.preferences().notify_on_search_finish:  # as chosen now, not when it started
                if error is None:
                    self.alerts.add("search_finished", count=run.get("total") or 0)
                else:
                    self.alerts.add("search_failed")
            if error is None and run["preferences"].get("auto_compare", True):
                self._compare_good_jobs()

    def _validate_results(self, run: dict[str, Any]) -> str | None:
        """Filter results.json with the preferences the search was launched with."""
        try:
            data = json.loads(self.results_path.read_bytes())
            jobs, discarded = validate_jobs(
                data, SavedPreferences.model_validate(run["preferences"]), self._already_applied()
            )
        except (OSError, ValueError) as exc:
            return f"The AI did not produce a valid results.json: {exc}"
        write_json(self.results_path, [j.model_dump(mode="json") for j in jobs])
        run["logs"] += [f"[validation] Discarded {d}" for d in discarded]
        run["logs"].append(f"[validation] {len(jobs)} of {len(data)} jobs accepted")
        run["logs"] = run["logs"][-MAX_LOGS:]
        run["total"] = len(jobs)
        return None

    # --- Applications and batches ----------------------------------------------

    def applications(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.applications_path.exists():
                return []
            return json.loads(self.applications_path.read_bytes())

    @staticmethod
    def _find(items: list[dict[str, Any]], id_: str) -> dict[str, Any] | None:
        return next((i for i in items if i["id"] == id_), None)

    def _stamp(self) -> str:
        return self._clock().isoformat(timespec="seconds")

    def _today(self) -> str:
        """The local calendar day, which the daily cap counts."""
        return self._clock().astimezone().date().isoformat()

    def _move_to(self, application: dict[str, Any], status: str) -> None:
        application["status"] = status
        application["updated"] = self._stamp()
        application["history"].append({"status": status, "date": application["updated"]})

    # Batches live in batches.json, together with the time each portal may be used again.

    def _read_batches(self) -> dict[str, Any]:
        if not self.batches_path.exists():
            return {"batches": [], "portal_clock": {}}
        data = json.loads(self.batches_path.read_bytes())
        return {"batches": data.get("batches", []), "portal_clock": data.get("portal_clock", {})}

    def _write_batches(self, data: dict[str, Any]) -> None:
        finished = 0
        kept = []
        for batch in data["batches"]:  # newest first
            if batch["status"] not in BATCH_ACTIVE:
                finished += 1
                if finished > KEEP_FINISHED_BATCHES:
                    continue
            kept.append(batch)
        write_json(self.batches_path, data | {"batches": kept})

    @staticmethod
    def _active_batch(data: dict[str, Any]) -> dict[str, Any] | None:
        return next((b for b in data["batches"] if b["status"] in BATCH_ACTIVE), None)

    def _batch_view(
        self, batch: dict[str, Any], applications: list[dict[str, Any]], clock: dict[str, str], prefs: SavedPreferences
    ) -> dict[str, Any]:
        """The stored batch with what is computed on every read: progress, next job and waiting time."""
        mine = {a["id"]: a for a in applications if a.get("batch_id") == batch["id"]}
        progress = {"total": len(batch["job_ids"]), "submitted": 0, "skipped": 0, "needs_attention": 0}
        progress |= {"queued": 0, "applying": 0}
        for application in mine.values():
            status = application["status"]
            if status in SUBMITTED:
                progress["submitted"] += 1
            elif status in IN_QUEUE:
                progress["queued"] += 1
            elif status in progress:
                progress[status] += 1
        next_id = next((j for j in batch["job_ids"] if j in mine and mine[j]["status"] in IN_QUEUE), None)
        waiting = None
        if next_id and batch["status"] == "running":
            key = pacing_key(Job.model_validate(mine[next_id]["job"]), prefs)
            if until := self._portal_free_at(key, clock, prefs):
                waiting = until.isoformat(timespec="seconds")
        view = {k: v for k, v in batch.items() if k != "review_alerted"}
        return view | {"progress": progress, "next_job_id": next_id, "waiting_until": waiting}

    def batches(self) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read_batches()
            if not data["batches"]:
                return []
            applications, prefs = self.applications(), self.preferences()
            return [self._batch_view(b, applications, data["portal_clock"], prefs) for b in data["batches"]]

    def apply_state(self) -> dict[str, Any]:
        with self._lock:
            return {"applications": self.applications(), "batches": self.batches()}

    def _portal_name(self, key: str, prefs: SavedPreferences) -> str:
        """How the person knows the portal: the name in their list, or "other websites"."""
        if key == OTHER_PORTALS:
            return OTHER_WEBSITES.get(prefs.language, OTHER_WEBSITES["en"])
        return next((p.name for p in prefs.portals if p.domain == key), key)

    def _portal_free_at(self, key: str, clock: dict[str, str], prefs: SavedPreferences) -> datetime | None:
        """When the portal may be used again, or None if it may be used now.

        Never later than its maximum wait from now: if the computer's clock was turned back, the stored time could
        otherwise hold the batch for hours or days.
        """
        if not (until := clock.get(key)):
            return None
        now_ = self._clock()
        latest = (now_ + timedelta(minutes=prefs.apply_pacing.for_key(key).max_minutes)).replace(microsecond=0)
        until_ = min(datetime.fromisoformat(until), latest)
        return until_ if until_ > now_ else None

    def _agent_submissions_today(self, key: str, applications: list[dict[str, Any]]) -> int:
        """Applications the agent sent today on this portal, counting those it may have sent without confirmation."""
        today = self._today()

        def today_on_portal(mark: dict[str, Any] | None) -> bool:
            if not mark or mark["portal"] != key:
                return False
            return datetime.fromisoformat(mark["at"]).astimezone().date().isoformat() == today

        return sum(
            1
            for a in applications
            if ((s := a.get("submission")) and s["by"] == "agent" and today_on_portal(s))
            or today_on_portal(a.get("possibly_sent"))
        )

    def _next_in_queue(self, batch: dict[str, Any], applications: list[dict[str, Any]]) -> dict[str, Any] | None:
        mine = {a["id"]: a for a in applications if a.get("batch_id") == batch["id"]}
        return next((mine[j] for j in batch["job_ids"] if j in mine and mine[j]["status"] in IN_QUEUE), None)

    def _pause_batch(self, batch_id: str, reason: str, portal: str | None = None, resume_on: str | None = None) -> None:
        data = self._read_batches()
        batch = next((b for b in data["batches"] if b["id"] == batch_id), None)
        if batch and batch["status"] == "running":
            batch.update(
                status="paused", pause_reason=reason, paused_portal=portal, resume_on=resume_on, updated=self._stamp()
            )
            self._write_batches(data)

    def _flag_attention(
        self,
        current: dict[str, Any],
        reason: str,
        detail: str,
        questions: list[str] | None = None,
    ) -> None:
        """The application cannot go on without the person: pause its batch and raise an alert.

        Changes `current` in memory: the caller writes the applications.
        """
        current["attention"] = {
            "reason": reason,
            "detail": detail[:500],
            "questions": [q[:160] for q in (questions or [])[:12]],
            "at": self._stamp(),
        }
        current["submit"] = False
        self._move_to(current, "needs_attention")
        if batch_id := current.get("batch_id"):
            self._pause_batch(batch_id, "needs_attention")
        if batch_id and any(
            a["kind"] == "batch_needs_attention" and not a["seen"] and a["values"].get("batch_id") == batch_id
            for a in self.alerts.list()
        ):
            # One alert until the person looks: when every recommended CV fails, for example, 50 would follow.
            return
        job = current["job"]
        self.alerts.add(
            "batch_needs_attention",
            job=job["title"],
            company=job["company"],
            reason=attention_reason(reason, self._language()),
            reason_code=reason,
            batch_id=batch_id,
            job_id=current["id"],
        )

    def _applying(self, id_: str) -> list[dict[str, Any]] | None:
        """All the applications, if `id_` is the one the agent is working on."""
        applications = self.applications()
        current = self._find(applications, id_)
        if not current or current["status"] != "applying":
            return None
        self._runner_seen = time.monotonic()
        return applications

    def _claim_application(self) -> dict[str, Any] | None:
        """The scheduler: the next application of the active batch, if it is its turn."""
        data = self._read_batches()
        batch = self._active_batch(data)
        if batch is None:
            return None
        if (
            batch["status"] == "paused"
            and batch["pause_reason"] == "daily_limit"
            and batch["resume_on"]
            and self._today() >= batch["resume_on"]
        ):
            batch.update(status="running", pause_reason=None, paused_portal=None, resume_on=None, updated=self._stamp())
            self._write_batches(data)
        if batch["status"] != "running":
            return None

        applications = self.applications()
        mine = {a["id"]: a for a in applications if a.get("batch_id") == batch["id"]}
        if any(a["status"] == "applying" for a in mine.values()):
            return None  # cannot happen after `_abandon`; defensive
        job_id = next((j for j in batch["job_ids"] if j in mine and mine[j]["status"] in IN_QUEUE), None)
        if job_id is None:
            batch.update(status="completed", finished=self._stamp(), updated=self._stamp())
            self._write_batches(data)
            progress = self._batch_view(batch, applications, data["portal_clock"], self.preferences())["progress"]
            self.alerts.add(
                "batch_finished",
                sent=progress["submitted"],
                skipped=progress["skipped"],
                failed=progress["needs_attention"],
                batch_id=batch["id"],
            )
            return None
        current = mine[job_id]
        job = current["job"]
        if current["status"] == "awaiting_review":
            if batch.get("review_alerted") != job_id:
                batch["review_alerted"] = job_id
                self._write_batches(data)
                self.alerts.add(
                    "batch_awaiting_review", job=job["title"], company=job["company"], batch_id=batch["id"], job_id=job_id
                )
            return None
        if current["status"] != "queued":
            return None  # the CV is being created: the agent has nothing to do yet

        if job.get("type") == "post":  # there is no form to fill in: the person applies as the post says
            how = job.get("how_to_apply") or "Check the post for how to submit your application."
            self._flag_attention(current, "email_application", how)
            write_json(self.applications_path, applications)
            return None
        prefs = self.preferences()
        key = pacing_key(Job.model_validate(job), prefs)
        pacing = prefs.apply_pacing.for_key(key)
        if pacing.daily_cap and self._agent_submissions_today(key, applications) >= pacing.daily_cap:
            tomorrow = (self._clock().astimezone().date() + timedelta(days=1)).isoformat()
            self._pause_batch(batch["id"], "daily_limit", key, tomorrow)
            self.alerts.add(
                "batch_daily_limit",
                limit=pacing.daily_cap,
                portal=self._portal_name(key, prefs),
                batch_id=batch["id"],
                resume_on=tomorrow,
            )
            return None
        if free_at := self._portal_free_at(key, data["portal_clock"], prefs):
            if datetime.fromisoformat(data["portal_clock"][key]) > free_at:  # the clock was turned back: kept shorter
                data["portal_clock"][key] = free_at.isoformat(timespec="seconds")
                self._write_batches(data)
            return None  # not yet; tasks such as creating CVs go on meanwhile
        current["submit"] = True
        current.pop("previous_attention", None)
        self._move_to(current, "applying")
        write_json(self.applications_path, applications)
        return {"type": "application", "id": job_id, "model": current.get("model", ""), "submit": True}

    def _finish_application(self, current: dict[str, Any], error: str | None, result: Any) -> None:
        prefs = self.preferences()
        key = pacing_key(Job.model_validate(current["job"]), prefs)
        self._start_wait(key, prefs)  # the agent may have touched the portal, even if it failed
        if error is not None and CUT_SHORT.fullmatch(error):
            self._possibly_sent(current, key)
            self._flag_attention(current, "interrupted", INTERRUPTED_DETAIL)
            return
        if error is not None:
            self._flag_attention(current, "error", error)
            return
        try:
            outcome = ApplyOutcome.model_validate(result)
        except ValidationError:
            self._flag_attention(current, "error", "Claude did not report a result.")
            return
        current["summary"] = outcome.summary[:1500]
        evidence = outcome.evidence
        if outcome.outcome == "submitted" and evidence and evidence.confirmation_text.strip():
            current.update(
                submit=False,
                attention=None,
                submission={
                    "by": "agent",
                    "at": self._stamp(),
                    "portal": key,
                    "evidence": evidence.confirmation_text[:500],
                    "url": evidence.url[:2000] if evidence.url.startswith("https://") else "",
                },
            )
            self._move_to(current, "submitted")
        elif outcome.outcome == "submitted" or outcome.reason == "no_confirmation":
            detail = "The portal did not show a confirmation after submitting. Check whether the application was sent."
            self._possibly_sent(current, key)
            self._flag_attention(current, "no_confirmation", outcome.detail or detail)
        else:
            self._flag_attention(current, outcome.reason or "other", outcome.detail, outcome.questions)

    def _possibly_sent(self, current: dict[str, Any], key: str) -> None:
        """The submit button may have been pressed: it counts for the daily limit, as a sent one would."""
        current["possibly_sent"] = {"portal": key, "at": self._stamp()}

    def _start_wait(self, key: str, prefs: SavedPreferences) -> None:
        """The next run on this portal waits a random time between its minimum and maximum."""
        pacing = prefs.apply_pacing.for_key(key)
        seconds = self._rng.uniform(pacing.min_minutes * 60, pacing.max_minutes * 60)
        data = self._read_batches()
        data["portal_clock"][key] = (self._clock() + timedelta(seconds=seconds)).isoformat(timespec="seconds")
        self._write_batches(data)

    def _abandon(self, reason: str) -> None:
        """Mark as failed the work the runner left half done (except the search)."""
        tasks = self.tasks()
        half_done = [t for t in tasks if t["status"] == "running"]
        for task in half_done:
            task.update(status="error", error=reason, finished=now())
        if half_done:
            write_json(self.tasks_path, tasks)
            for task in half_done:
                self._cv_finished(task)

        applications = self.applications()
        abandoned = [a for a in applications if a["status"] == "applying"]
        if abandoned:
            prefs = self.preferences()
        for application in abandoned:
            key = pacing_key(Job.model_validate(application["job"]), prefs)
            self._start_wait(key, prefs)  # the agent may have used the portal until it stopped
            self._possibly_sent(application, key)
            # It may have been sent: it is never retried by itself.
            self._flag_attention(application, "interrupted", INTERRUPTED_DETAIL)
        if abandoned:
            write_json(self.applications_path, applications)

    # --- Creating a batch ---------------------------------------------------------

    def create_batch(
        self,
        job_ids: list[str],
        mode: Literal["uninterrupted", "review"],
        cv: dict[str, Any] | None = None,
        first: dict[str, Any] | None = None,
        improvement: dict[str, int] | None = None,
    ) -> None:
        """Queue the jobs, in order. All or none. `cv`: {"kind": "existing", "cv_id"} or {"kind": "generated"}."""
        with self._lock:
            data = self._read_batches()
            if self._active_batch(data):
                raise Conflict("A batch of applications is in progress. Wait for it to finish or stop it.")
            job_ids = list(dict.fromkeys(job_ids))
            if not 1 <= len(job_ids) <= MAX_BATCH_JOBS:
                raise Conflict(f"Choose between 1 and {MAX_BATCH_JOBS} jobs.")
            applications = self.applications()
            jobs = {}
            # The same vacancy under another link (another portal, or evaluated from its address) counts as well.
            others = [
                a["job"]
                for a in applications
                if a["id"] not in job_ids and a["status"] not in ("skipped", "needs_attention")
            ]
            for job_id in job_ids:
                jobs[job_id] = self._job(job_id)
                current = self._find(applications, job_id)
                if current and current["status"] not in ("skipped", "needs_attention"):
                    raise Conflict(
                        f"The application for \"{current['job']['title']}\" is already in progress or submitted."
                    )
                if jobs[job_id] in AlreadyApplied(others):
                    job = jobs[job_id]
                    raise Conflict(
                        f"An application for \"{job.title}\" at {job.company} is already in progress or submitted "
                        "through another link."
                    )
                others.append(jobs[job_id].model_dump(mode="json"))  # twice in the same batch, under two links
            if mode == "uninterrupted":
                if not cv:
                    raise Conflict("Choose the CV to apply with.")
                if cv["kind"] == "existing":
                    self.docs.cv(cv["cv_id"])
                elif not self.docs.profile():
                    raise Conflict("To create a CV per job, complete your professional profile first.")
            else:
                cv = None
            if first and first["action"] == "create_cv" and not self.docs.profile():
                raise Conflict("To create a CV per job, complete your professional profile first.")
            if first and first["action"] == "continue":
                self.docs.cv(first["cv_id"])

            model = self.preferences().models.claude.apply
            batch_id = uuid.uuid4().hex
            stamp = self._stamp()
            cvs = self.docs.cvs()
            profile_changed = self.docs.profile_updated()
            to_create: list[str] = []
            # Reversed because each one is inserted at the start: they end up in the order requested.
            for job_id in reversed(job_ids):
                current = self._find(applications, job_id)
                if current is None:
                    current = {"id": job_id, "job": jobs[job_id].model_dump(mode="json"), "cv": None, "history": []}
                    applications.insert(0, current)
                # What it was before, in case the batch is stopped before reaching it.
                current["previous_attention"] = current.get("attention")
                current.update(
                    batch_id=batch_id, submit=False, attention=None, submission=None, summary="", logs=[], model=model
                )
                generated = next((c for c in cvs if c["job_id"] == job_id), None)
                if mode == "review":
                    suggested = generated or next((c for c in cvs if c["primary"]), None)
                    current["cv"] = suggested and {"id": suggested["id"], "name": suggested["name"]}
                    self._move_to(current, "awaiting_review")
                elif cv["kind"] == "existing":
                    chosen = self.docs.cv(cv["cv_id"])
                    current["cv"] = {"id": chosen["id"], "name": chosen["name"]}
                    self._move_to(current, "queued")
                elif generated and profile_changed and datetime.fromisoformat(generated["created"]) > profile_changed:
                    current["cv"] = {"id": generated["id"], "name": generated["name"]}
                    self._move_to(current, "queued")
                else:
                    current["cv"] = None
                    self._move_to(current, "creating_cv")
                    to_create.append(job_id)
            if first:
                self._decide(self._find(applications, job_ids[0]), first, to_create)
            self._write_batches(
                data
                | {
                    "batches": [
                        {
                            "id": batch_id,
                            "mode": mode,
                            "cv": cv,
                            "job_ids": job_ids,
                            "status": "running",
                            "pause_reason": None,
                            "paused_portal": None,
                            "resume_on": None,
                            "improvement": improvement,
                            "review_alerted": None,
                            "created": stamp,
                            "updated": stamp,
                            "finished": None,
                        },
                        *data["batches"],
                    ]
                }
            )
            write_json(self.applications_path, applications)
            self._create_cvs(to_create)

    def _create_cvs(self, job_ids: list[str]) -> None:
        for job_id in reversed(job_ids):
            task = self._cv_task(self.tasks(), job_id)
            if not task or task["status"] not in TASK_ACTIVE:
                self.create_task("cv", job_id)

    def _decide(self, current: dict[str, Any], decision: dict[str, Any], to_create: list[str]) -> None:
        """The person's choice for an application that waits for it. Changes it in memory."""
        if decision["action"] == "continue":
            chosen = self.docs.cv(decision["cv_id"])
            current["cv"] = {"id": chosen["id"], "name": chosen["name"]}
            self._move_to(current, "queued")
        else:
            if not self.docs.profile():
                raise Conflict("To create a CV per job, complete your professional profile first.")
            self._move_to(current, "creating_cv")
            to_create.append(current["id"])

    @staticmethod
    def _cv_task(tasks: list[dict[str, Any]], job_id: str) -> dict[str, Any] | None:
        return next((t for t in tasks if t["type"] == "cv" and t["job_id"] == job_id), None)

    def _cv_finished(self, task: dict[str, Any]) -> None:
        """Continue the application that was waiting for the CV `task` created."""
        if task["type"] != "cv" or not task["job_id"]:
            return
        applications = self.applications()
        current = self._find(applications, task["job_id"])
        if not current or current["status"] != "creating_cv":
            return
        if task["status"] == "completed":
            cv = self.docs.cv(task["result"]["cv_id"])
            current["cv"] = {"id": cv["id"], "name": cv["name"]}
            data = self._read_batches()
            batch = next((b for b in data["batches"] if b["id"] == current.get("batch_id")), None)
            if batch and batch["mode"] == "uninterrupted":
                self._move_to(current, "queued")
            else:  # review: the person sees the CV before it is used
                self._move_to(current, "awaiting_review")
                if batch and batch.get("review_alerted") == current["id"]:
                    batch["review_alerted"] = None
                    self._write_batches(data)
        else:
            self._flag_attention(current, "cv_failed", f"The CV could not be created: {task['error']}")
        write_json(self.applications_path, applications)

    # --- Actions of the person ------------------------------------------------------

    def _batch_for_change(self, batch_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        data = self._read_batches()
        batch = next((b for b in data["batches"] if b["id"] == batch_id), None)
        if batch is None or batch["status"] not in BATCH_ACTIVE:
            raise Conflict("That batch is no longer active.")
        return data, batch

    def pause_batch(self, batch_id: str) -> None:
        """The job being applied to finishes: an agent is never interrupted halfway through a submission.

        A batch held by the daily limit stays paused by the person instead: it no longer resumes by itself.
        """
        with self._lock:
            data, batch = self._batch_for_change(batch_id)
            if batch["status"] == "running" or batch["pause_reason"] == "daily_limit":
                batch.update(status="paused", pause_reason="person", paused_portal=None, resume_on=None)
                batch["updated"] = self._stamp()
                self._write_batches(data)

    def resume_batch(self, batch_id: str) -> None:
        with self._lock:
            data, batch = self._batch_for_change(batch_id)
            if batch["status"] == "paused":
                applications = self.applications()
                if batch["pause_reason"] == "daily_limit" and (next_ := self._next_in_queue(batch, applications)):
                    # The portal of the job that comes next: the one that hit the limit may have been skipped since.
                    prefs = self.preferences()
                    key = pacing_key(Job.model_validate(next_["job"]), prefs)
                    cap = prefs.apply_pacing.for_key(key).daily_cap
                    if cap and self._agent_submissions_today(key, applications) >= cap:
                        raise Conflict(
                            f"The daily limit for {self._portal_name(key, prefs)} has been reached. "
                            "The batch resumes tomorrow, or raise the limit to continue today."
                        )
                batch.update(status="running", pause_reason=None, paused_portal=None, resume_on=None)
                batch["updated"] = self._stamp()
                self._write_batches(data)

    def stop_batch(self, batch_id: str) -> None:
        """The jobs not started leave the queue. The one being applied to finishes and is recorded."""
        with self._lock:
            data, batch = self._batch_for_change(batch_id)
            applications, tasks = self.applications(), self.tasks()
            for job_id in batch["job_ids"]:
                current = self._find(applications, job_id)
                if current and current.get("batch_id") == batch_id and current["status"] in IN_QUEUE:
                    tasks = self._dequeue(applications, current, tasks)
            # The queue is emptied first: if the app closes in between, a running batch with nothing queued just
            # completes, while a stopped batch would leave its queued applications with no way forward.
            write_json(self.applications_path, applications)
            write_json(self.tasks_path, tasks)
            batch.update(status="stopped", finished=self._stamp(), updated=self._stamp())
            self._write_batches(data)

    def _dequeue(
        self, applications: list[dict[str, Any]], current: dict[str, Any], tasks: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Take an application the agent has not started out of the queue: a new record is deleted, a repeated one
        goes back to how it was. Returns the tasks, without the CV that was not started yet."""
        if current["status"] == "creating_cv":
            task = self._cv_task(tasks, current["id"])
            # If the AI is already creating it, it finishes and the CV is kept.
            if task and task["status"] == "pending":
                tasks = [t for t in tasks if t is not task]
        history = current["history"]
        while history and history[-1]["status"] in IN_QUEUE:
            history.pop()
        if history:
            current.update(
                status=history[-1]["status"],
                updated=history[-1]["date"],
                batch_id=None,
                submit=False,
                attention=current.pop("previous_attention", None),
            )
        else:
            applications.remove(current)
        return tasks

    def _awaiting(self, applications: list[dict[str, Any]], job_id: str) -> dict[str, Any]:
        current = self._find(applications, job_id)
        if current is None or current["status"] != "awaiting_review":
            raise Conflict("That application is not waiting for your decision.")
        return current

    def review(self, job_id: str, decision: dict[str, Any]) -> None:
        """Review mode: the person chooses the CV for this job, or asks for a recommended one."""
        with self._lock:
            applications = self.applications()
            current = self._awaiting(applications, job_id)
            to_create: list[str] = []
            self._decide(current, decision, to_create)
            write_json(self.applications_path, applications)
            self._create_cvs(to_create)

    def skip(self, job_id: str) -> None:
        with self._lock:
            applications = self.applications()
            current = self._find(applications, job_id)
            if current is None:
                raise Conflict("That application does not exist.")
            if current["status"] == "applying":
                raise Conflict("The agent is applying to this job. Wait for it to finish.")
            if current["status"] not in (*IN_QUEUE, "needs_attention"):
                raise Conflict("That application cannot be skipped now.")
            if current["status"] == "creating_cv":
                tasks = self.tasks()
                task = self._cv_task(tasks, job_id)
                if task and task["status"] == "pending":
                    write_json(self.tasks_path, [t for t in tasks if t is not task])
            current.update(attention=None, submit=False)
            self._move_to(current, "skipped")
            write_json(self.applications_path, applications)

    def resolve(self, job_id: str, resolution: dict[str, Any]) -> None:
        """What the person did about an application that needed them: sent it themselves, or try again."""
        with self._lock:
            applications = self.applications()
            current = self._find(applications, job_id)
            if current is None or current["status"] != "needs_attention":
                raise Conflict("That application does not need your attention.")
            if resolution["action"] == "mark_sent":
                self._mark_sent(current)
            else:
                data = self._read_batches()
                batch = next((b for b in data["batches"] if b["id"] == current.get("batch_id")), None)
                if batch is None or batch["status"] not in BATCH_ACTIVE:
                    raise Conflict("Apply to this job again from its application.")
                if resolution.get("cv_id") or not current["cv"]:
                    chosen = self.docs.cv(resolution.get("cv_id"))
                    current["cv"] = {"id": chosen["id"], "name": chosen["name"]}
                current["previous_attention"] = current["attention"]
                current.update(attention=None, submit=False)
                self._move_to(current, "queued")
            write_json(self.applications_path, applications)

    def _mark_sent(self, current: dict[str, Any]) -> None:
        key = pacing_key(Job.model_validate(current["job"]), self.preferences())
        current.update(
            attention=None,
            submit=False,
            submission={"by": "person", "at": self._stamp(), "portal": key, "evidence": "", "url": ""},
        )
        self._move_to(current, "submitted")

    def remove_application(self, job_id: str) -> None:
        """Delete the record of a skipped job, or of one that needs attention and has no batch going on."""
        with self._lock:
            applications = self.applications()
            current = self._find(applications, job_id)
            if current is None:
                raise Conflict("That application does not exist.")
            data = self._read_batches()
            active = next((b for b in data["batches"] if b["id"] == current.get("batch_id")), None)
            inactive = current["status"] == "needs_attention" and (not active or active["status"] not in BATCH_ACTIVE)
            if current["status"] != "skipped" and not inactive:
                raise Conflict("Only skipped applications or those that need your attention can be removed.")
            applications.remove(current)
            write_json(self.applications_path, applications)

    def set_status(self, job_id: str, status: ManualStatus) -> None:
        """Record the progress the person reports."""
        with self._lock:
            applications = self.applications()
            current = self._find(applications, job_id)
            if current is None:
                raise Conflict("That application does not exist.")
            if current["status"] in IN_PREPARATION:
                raise Conflict("This application is still being prepared.")
            if current["status"] == status:
                return
            if status == "submitted" and current["status"] in ("needs_attention", "skipped"):
                self._mark_sent(current)
            else:
                current.update(attention=None)
                self._move_to(current, status)
            write_json(self.applications_path, applications)

    def save_pacing(self, pacing: ApplyPacing) -> SavedPreferences:
        return self._update_preferences(apply_pacing=pacing)

    # --- AI tasks: job analysis, review and CV generation --------------------

    def tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return json.loads(self.tasks_path.read_bytes()) if self.tasks_path.exists() else []

    def _running(self, id_: str) -> list[dict[str, Any]] | None:
        """All the tasks, if `id_` is the one running."""
        tasks = self.tasks()
        current = self._find(tasks, id_)
        if not current or current["status"] != "running":
            return None
        self._runner_seen = time.monotonic()
        return tasks

    def create_task(
        self,
        task_type: TaskType,
        job_id: str | None = None,
        cv_id: str | None = None,
        answers: list[Answer] | None = None,
        url: str | None = None,
        text: str = "",
        improvement: dict[str, Any] | None = None,
    ) -> None:
        """Queue a task. Repeating it keeps the previous result until there is a new one.

        Each round of the interview or the improvement repeats the task with new `answers`, which
        accumulate. `improvement` is the data the second one starts with.
        """
        with self._lock:
            if task_type in ("review", "profile"):
                job_id, cv_id = None, self.docs.cv(cv_id)["id"]
            else:
                cv_id = None
            if task_type in ("interview", "improvement", "portals", "companies", "diagnostics", "chrome", "connection"):
                job_id = None
            if task_type == "evaluation":
                if url is None:
                    raise Conflict("Enter the link of the job you want to evaluate.")
                job_id = job_key(url)
            if task_type == "cv" and not self.docs.profile():
                raise Conflict("Add your professional profile first.")
            if task_type in ("analysis", "evaluation"):
                if job_id is None:
                    raise Conflict("Choose the job you want to analyze.")
                if not self.docs.cvs() and not self.docs.profile():
                    raise Conflict("Upload a CV or your professional profile first.")

            tasks = self.tasks()
            if task_type == "profile":  # there is only one draft: the latest
                if any(t["type"] == "profile" and t["status"] in TASK_ACTIVE for t in tasks):
                    raise Conflict("A profile is already being created from a CV.")
                tasks = [t for t in tasks if t["type"] != "profile"]
            identity = {"type": task_type, "job_id": job_id, "cv_id": cv_id}
            task = next((t for t in tasks if identity.items() <= t.items()), None)
            if task and task["status"] in TASK_ACTIVE:
                raise Conflict("That task is already in progress.")
            if task_type == "interview" and not (
                task or answers or self.docs.cvs() or self.docs.profile()
            ):
                raise Conflict("Answer the first questions to get started.")
            if task_type == "improvement" and not (task or improvement):
                raise Conflict("There is no match improvement in progress.")
            if task:
                tasks.remove(task)
            else:
                task = {"id": uuid.uuid4().hex, **identity, "job": None, "result": None, **(improvement or {})}
                if job_id and task_type != "evaluation":
                    task["job"] = self._job(job_id).model_dump(mode="json")
            if task_type in ("interview", "improvement"):
                new_answers = [a.model_dump() for a in answers or []]
                task["answers"] = task.get("answers", []) + new_answers
            if task_type == "evaluation":
                task.update(job={"url": url}, text=text)
            recommend = task_type in ("portals", "companies")
            prefs = self._complete_preferences() if recommend else self.preferences()
            if recommend:  # to know whether the search changed since the scan
                task["search_criteria"] = {"job_titles": prefs.job_titles, "locations": prefs.locations}
            uses = {
                "analysis": "analysis",
                "evaluation": "analysis",
                "portals": "search",
                "companies": "search",
            }
            task.update(
                provider=prefs.ai_provider,
                model=prefs.model_for(uses.get(task_type, "cv")),
                status="pending",
                created=now(),
                finished=None,
                error=None,
                logs=[],
            )
            if task_type == "chrome":  # only Claude drives it
                task.update(provider="claude", model=prefs.models.claude.search)
            if task_type == "connection":
                task.update(provider="api", model="")
            write_json(self.tasks_path, [*tasks, task])  # the queue is in arrival order

    def remove_evaluation(self, job_id: str) -> None:
        with self._lock:
            tasks = self.tasks()
            evaluation = next(
                (t for t in tasks if t["type"] == "evaluation" and t["job_id"] == job_id), None
            )
            if evaluation is None:
                raise Conflict("That evaluation no longer exists.")
            if evaluation["status"] == "running":
                raise Conflict("Wait for the AI to finish the evaluation.")
            tasks.remove(evaluation)
            write_json(self.tasks_path, tasks)

    @staticmethod
    def _split_analysis(tasks: list[dict[str, Any]], task: dict[str, Any]) -> None:
        """Store the analysis of an evaluation like that of any other job."""
        if task["type"] != "evaluation" or task["status"] != "completed":
            return
        analysis = task["result"].pop("analysis")
        previous = next(
            (t for t in tasks if t["type"] == "analysis" and t["job_id"] == task["job_id"]), None
        )
        if previous and previous["status"] in TASK_ACTIVE:
            return  # being repeated: the new one will do
        if previous:
            tasks.remove(previous)
        tasks.append(
            {k: v for k, v in task.items() if k != "text"}
            | {
                "id": uuid.uuid4().hex,
                "type": "analysis",
                "job": task["result"]["job"],
                "result": analysis,
                "logs": [],
            }
        )

    def finish_draft(self, task_type: Literal["interview", "profile"], save: bool) -> None:
        """Close the interview or the reading of a CV and, if requested, save its draft as the profile."""
        with self._lock:
            tasks = self.tasks()
            task = next((t for t in tasks if t["type"] == task_type), None)
            if task is None:
                raise Conflict("There is no profile draft in progress.")
            if task["status"] in TASK_ACTIVE:
                raise Conflict("Wait for the AI to finish the draft.")
            if save:
                if not task["result"]:
                    raise Conflict("There is no draft to save yet.")
                self.docs.replace_profile(task["result"]["profile"])
            tasks.remove(task)
            write_json(self.tasks_path, tasks)

    # --- Improving the match with one or several jobs ---------------------------

    def _improvement(self) -> dict[str, Any] | None:
        return next((t for t in self.tasks() if t["type"] == "improvement"), None)

    def improve(self, job_ids: list[str], apply: bool) -> None:
        """Queue the first round and, before it, the analysis of the jobs that lack one."""
        with self._lock:
            if not self.docs.profile():
                raise Conflict("To improve the match, complete your professional profile first.")
            if self._improvement():
                raise Conflict("A match improvement is already in progress. Finish or discard it.")
            chosen = [
                {"job_id": id_, "job": self._job(id_).model_dump(mode="json"), "initial_match": None}
                for id_ in dict.fromkeys(job_ids)
            ]
            analyzed = {
                t["job_id"]
                for t in self.tasks()
                if t["type"] == "analysis" and (t["result"] or t["status"] in TASK_ACTIVE)
            }
            for item in chosen:
                if item["job_id"] not in analyzed:
                    self.create_task("analysis", item["job_id"])
            data = {"jobs": chosen, "apply": apply}
            self.create_task("improvement", improvement=data)

    def _accept_improvement(self, task: dict[str, Any], improvement: ProfileImprovement) -> dict[str, Any]:
        """Order the jobs as requested and add the match each one started from."""
        rated = {j.job_id: j for j in improvement.jobs}
        previous = {
            t["job_id"]: t["result"]["profile_match"]
            for t in self.tasks()
            if t["type"] == "analysis" and t["result"]
        }
        jobs = []
        for chosen in task["jobs"]:
            job = rated.get(chosen["job_id"])
            if job is None:
                raise Conflict("The AI did not rate all the jobs. Try again.")
            if chosen["initial_match"] is None:
                before = previous.get(chosen["job_id"])
                chosen["initial_match"] = job.match if before is None else before
            jobs.append(job.model_dump() | {"initial_match": chosen["initial_match"]})
        return improvement.model_dump() | {"jobs": jobs}

    def finish_improvement(self, job_ids: list[str]) -> dict[str, Any] | None:
        """Save the draft as the profile and create a new CV for each of `job_ids`.

        If the improvement was started to apply, only the profile is saved (the CVs are decided in
        the batch, after the profile has improved) and the data to reopen the batch dialog is returned.
        """
        with self._lock:
            improvement = self._improvement()
            if improvement is None:
                raise Conflict("There is no match improvement in progress.")
            if improvement["status"] in TASK_ACTIVE:
                raise Conflict("Wait for the AI to finish this round.")
            if not improvement["result"]:
                raise Conflict("There is no draft to save yet.")
            if improvement["apply"]:
                jobs = improvement["result"]["jobs"]
                draft = {
                    "job_ids": [j["job_id"] for j in improvement["jobs"]],
                    "before": round(sum(j["initial_match"] for j in jobs) / len(jobs)),
                    "after": round(sum(j["match"] for j in jobs) / len(jobs)),
                }
                self.docs.replace_profile(improvement["result"]["profile"])
                write_json(self.tasks_path, [t for t in self.tasks() if t["type"] != "improvement"])
                return draft
            job_ids = list(dict.fromkeys(job_ids))
            if not set(job_ids) <= {j["job_id"] for j in improvement["jobs"]}:
                raise Conflict("One of the jobs is not part of this improvement.")
            # Checked before saving anything: a half-made CV would use the previous profile.
            if any(
                t["type"] == "cv" and t["job_id"] in job_ids and t["status"] in TASK_ACTIVE
                for t in self.tasks()
            ):
                raise Conflict("A CV is already being created for one of the jobs. Wait for it to finish.")
            for job_id in job_ids:
                self.create_task("cv", job_id)
            self.docs.replace_profile(improvement["result"]["profile"])
            write_json(self.tasks_path, [t for t in self.tasks() if t["type"] != "improvement"])
            return None

    def discard_improvement(self) -> None:
        with self._lock:
            improvement = self._improvement()
            if improvement is None:
                raise Conflict("There is no match improvement in progress.")
            if improvement["status"] == "running":
                raise Conflict("Wait for the AI to finish this round.")
            write_json(self.tasks_path, [t for t in self.tasks() if t["type"] != "improvement"])

    def _compare_good_jobs(self) -> None:
        if not self.docs.cvs() and not self.docs.profile():
            return
        analyzed = {t["job_id"] for t in self.tasks() if t["type"] == "analysis"}
        good = [j for j in self.results()["jobs"] if j.match >= GOOD_MATCH]
        for job in good[:MAX_AUTO_COMPARISONS]:
            if job.key not in analyzed:
                self.create_task("analysis", job.key)

    def _finish_task(self, task: dict[str, Any], error: str | None, result: Any) -> None:
        task["finished"] = now()
        if error is None:
            try:
                task["result"] = self._accept_result(task, result)
                task.update(status="completed", error=None)
                return
            except ValidationError as exc:
                detail = exc.errors()[0]
                field = ".".join(str(p) for p in detail["loc"])
                error = f"The AI returned an invalid result: {field}: {detail['msg']}"
            except Conflict as exc:
                error = str(exc)
        task.update(status="error", error=error)

    def _accept_result(self, task: dict[str, Any], result: Any) -> dict[str, Any]:
        if task["type"] == "review":
            return Review.model_validate(result).model_dump()

        if task["type"] == "diagnostics":
            return Diagnostics.model_validate(result).model_dump()

        if task["type"] == "connection":
            return ConnectionTest.model_validate(result).model_dump()

        if task["type"] == "chrome":
            return ConnectedChrome.model_validate(result).model_dump()

        if task["type"] == "portals":
            return PortalScan.model_validate(result).model_dump() | {"search_criteria": task["search_criteria"]}

        if task["type"] == "companies":
            return CompanyScan.model_validate(result).model_dump() | {"search_criteria": task["search_criteria"]}

        if task["type"] == "evaluation":
            evaluation = Evaluation.model_validate(result)
            return {
                "job": evaluation.as_job(task["job"]["url"]).model_dump(mode="json"),
                "active": evaluation.job.active,
                "analysis": self._with_names(evaluation.analysis),
            }

        if task["type"] == "profile":
            return CvProfile.model_validate(result).model_dump()

        if task["type"] == "improvement":
            return self._accept_improvement(task, ProfileImprovement.model_validate(result))

        if task["type"] == "interview":
            return InterviewRound.model_validate(result).model_dump()

        if task["type"] == "analysis":
            return self._with_names(Analysis.model_validate(result))

        generated = GeneratedCv.model_validate(result)
        job = task["job"]
        cv = self.docs.add(
            render_pdf(generated),
            name=f"{job['title']} ({job['company']})" if job else "General CV",
            file_name=f"CV {generated.name}.pdf",  # the company sees it: no mention of other jobs
            generated=True,
            job_id=task["job_id"],
            warnings=generated.warnings,
        )
        return {"cv_id": cv["id"]}

    def _with_names(self, analysis: Analysis) -> dict[str, Any]:
        """Add the name of each CV, since it may be removed later, and sort them."""
        names = {c["id"]: c["name"] for c in self.docs.cvs()}
        data = analysis.model_dump()
        data["cvs"] = sorted(
            (c | {"name": names[c["cv_id"]]} for c in data["cvs"] if c["cv_id"] in names),
            key=lambda c: c["match"],
            reverse=True,
        )
        return data

    def upload_cv(self, content: bytes, name: str) -> None:
        with self._lock:
            self.docs.add(content, name, file_name=f"{name}.pdf")

    def make_primary(self, cv_id: str) -> None:
        with self._lock:
            self.docs.make_primary(cv_id)

    def remove_cv(self, cv_id: str) -> None:
        with self._lock:
            tasks = self.tasks()
            if any(t["cv_id"] == cv_id and t["status"] in TASK_ACTIVE for t in tasks):
                raise Conflict("That CV is being reviewed. Wait for it to finish.")
            if any(
                a["cv"] and a["cv"]["id"] == cv_id and a["status"] in IN_PREPARATION
                for a in self.applications()
            ):
                raise Conflict("That CV is being used in an application. Wait for it to finish.")
            self.docs.remove(cv_id)
            write_json(self.tasks_path, [t for t in tasks if t["cv_id"] != cv_id])

"""Application state in JSON files and the lifecycle of the work."""

import json
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from .cv_pdf import render_pdf
from .documents import Documents
from .migration import migrate_data_dir
from .models import (
    INITIAL_PREFERENCES,
    AlreadyApplied,
    Analysis,
    ApiConnection,
    ApplyReport,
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
    validate_jobs,
)
from .alerts import Alerts
from .persistence import Conflict, now, write_json

SEARCH_ACTIVE = ("pending", "searching", "filtering")
IN_QUEUE = ("creating_cv", "awaiting_approval", "pending")  # the agent has not opened the job yet
IN_PREPARATION = (*IN_QUEUE, "preparing")
TASK_ACTIVE = ("pending", "running")
MAX_LOGS = 1000
RUNNER_CONNECTED_S = 10
RUNNER_LOST_S = 60
GOOD_MATCH = 80  # match from which a job is compared automatically when the search ends
MAX_AUTO_COMPARISONS = 3


class Store:
    def __init__(self, data_dir: Path) -> None:
        # Data written by the Spanish-named versions is converted before anything reads it.
        migrate_data_dir(data_dir)
        self.preferences_path = data_dir / "preferences.json"
        self.results_path = data_dir / "results.json"
        self.run_path = data_dir / "run.json"
        self.applications_path = data_dir / "applications.json"
        self.tasks_path = data_dir / "tasks.json"
        self.external_ai_path = data_dir / "external-ai.json"
        self.docs = Documents(data_dir)
        self.alerts = Alerts()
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
        return AlreadyApplied([a["job"] for a in self.applications()])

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

    def claim(self) -> dict[str, str] | None:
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

            applications = self.applications()
            pending = [a for a in applications if a["status"] == "pending"]
            if pending:
                next_one = min(pending, key=lambda a: a["updated"])
                self._move_to(next_one, "preparing")
                write_json(self.applications_path, applications)
                return {
                    "type": "application",
                    "id": next_one["id"],
                    "model": next_one.get("model", ""),
                }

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
            if applications := self._preparing(run_id):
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
            if applications := self._preparing(run_id):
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

    # --- Applications ------------------------------------------------------

    def applications(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.applications_path.exists():
                return []
            return json.loads(self.applications_path.read_bytes())

    @staticmethod
    def _find(items: list[dict[str, Any]], id_: str) -> dict[str, Any] | None:
        return next((i for i in items if i["id"] == id_), None)

    @staticmethod
    def _move_to(application: dict[str, Any], status: str) -> None:
        application["status"] = status
        application["updated"] = now()
        application["history"].append({"status": status, "date": application["updated"]})

    def _cv_chosen(self, application: dict[str, Any], require_approval: bool = False) -> None:
        """Next step once the application has a CV."""
        if require_approval:
            self._move_to(application, "awaiting_approval")
        elif application["job"].get("type") == "post":
            # There is no form to fill in: apply the way the post says.
            application["todo"] = [
                application["job"].get("how_to_apply") or "Check the post for how to submit your application."
            ]
            self._move_to(application, "ready")
        else:
            self._move_to(application, "pending")

    def _preparing(self, id_: str) -> list[dict[str, Any]] | None:
        """All the applications, if `id_` is the one being prepared."""
        applications = self.applications()
        current = self._find(applications, id_)
        if not current or current["status"] != "preparing":
            return None
        self._runner_seen = time.monotonic()
        return applications

    def _finish_application(self, current: dict[str, Any], error: str | None, result: Any) -> None:
        if error is None:
            try:
                report = ApplyReport.model_validate(result)
            except ValidationError:
                error = "Claude did not report a result."
            else:
                current["summary"] = report.summary
                current["todo"] = report.todo
                self._move_to(current, report.status)
                return
        current["error"] = error
        self._move_to(current, "error")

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
        abandoned = [a for a in applications if a["status"] == "preparing"]
        for application in abandoned:
            application["error"] = reason
            self._move_to(application, "error")
        if abandoned:
            write_json(self.applications_path, applications)

    def prepare_applications(
        self,
        requests: list[tuple[str, str | None]],
        create_cv: bool = False,
        require_approval: bool = True,
        redo: bool = False,
    ) -> None:
        """Queue applications, new or repeated, as (job, CV) pairs. All or none.

        Without a CV it uses the one from the previous preparation or, if it is the first, the
        default one. With `create_cv` it uses one adapted to each job, created if it does not exist
        or if `redo` is set, and with `require_approval` it waits for the person to review it.
        """
        with self._lock:
            if create_cv and not self.docs.profile():
                raise Conflict("To create a CV per job, complete your professional profile first.")
            applications = self.applications()
            model = self.preferences().models.claude.apply
            to_create: list[str] = []
            # Reversed because each one is inserted at the start: they end up in the order requested.
            for job_id, cv_id in reversed(requests):
                current = self._find(applications, job_id)
                if create_cv:
                    cv = next((c for c in self.docs.cvs() if c["job_id"] == job_id and not redo), None)
                else:
                    if current and cv_id is None and current["cv"]:
                        cv_id = current["cv"]["id"]
                    cv = self.docs.cv(cv_id)
                if current is None:
                    current = {
                        "id": job_id,
                        "job": self._job(job_id).model_dump(mode="json"),
                        "history": [],
                    }
                    applications.insert(0, current)
                elif current["status"] not in ("ready", "needs_action", "error"):
                    raise Conflict(
                        f"The application for \"{current['job']['title']}\" is already in progress or submitted."
                    )
                current["cv"] = cv and {"id": cv["id"], "name": cv["name"]}
                current["model"] = model
                current["require_approval"] = create_cv and require_approval
                current.update(error=None, summary="", todo=[], logs=[])
                if cv is None:
                    to_create.append(job_id)
                    self._move_to(current, "creating_cv")
                else:
                    self._cv_chosen(current, current["require_approval"])

            for job_id in reversed(to_create):
                task = self._cv_task(self.tasks(), job_id)
                if not task or task["status"] not in TASK_ACTIVE:
                    self.create_task("cv", job_id)
            write_json(self.applications_path, applications)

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
            self._cv_chosen(current, current["require_approval"])
        else:
            current["error"] = f"The CV could not be created: {task['error']}"
            self._move_to(current, "error")
        write_json(self.applications_path, applications)

    def approve_cvs(self, approved: list[tuple[str, str | None]]) -> None:
        """The person accepts the CV, or picks another, and the application joins the queue."""
        with self._lock:
            applications = self.applications()
            for job_id, cv_id in approved:
                current = self._find(applications, job_id)
                if current is None or current["status"] != "awaiting_approval":
                    raise Conflict("That application is no longer awaiting approval.")
                cv = self.docs.cv(cv_id or current["cv"]["id"])
                current["cv"] = {"id": cv["id"], "name": cv["name"]}
                self._cv_chosen(current)
            write_json(self.applications_path, applications)

    def remove_from_queue(self, job_id: str) -> None:
        """Cancel an application the agent has not started yet."""
        with self._lock:
            applications = self.applications()
            current = self._find(applications, job_id)
            if current is None or current["status"] not in IN_QUEUE:
                raise Conflict("That application is no longer in the queue.")
            if current["status"] == "creating_cv":
                tasks = self.tasks()
                task = self._cv_task(tasks, job_id)
                # If the AI is already creating it, it finishes and the CV is kept.
                if task and task["status"] == "pending":
                    tasks.remove(task)
                    write_json(self.tasks_path, tasks)
            history = current["history"]
            while history and history[-1]["status"] in IN_QUEUE:
                history.pop()
            if history:  # it was being repeated: back to how it was
                current.update(status=history[-1]["status"], updated=history[-1]["date"])
            else:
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
            if current["status"] != status:
                current["error"] = None
                self._move_to(current, status)
                write_json(self.applications_path, applications)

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

    def improve(self, job_ids: list[str], apply: bool, require_approval: bool) -> None:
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
            data = {"jobs": chosen, "apply": apply, "require_approval": require_approval}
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

    def finish_improvement(self, job_ids: list[str]) -> None:
        """Save the draft as the profile and create a new CV for each of `job_ids`."""
        with self._lock:
            improvement = self._improvement()
            if improvement is None:
                raise Conflict("There is no match improvement in progress.")
            if improvement["status"] in TASK_ACTIVE:
                raise Conflict("Wait for the AI to finish this round.")
            if not improvement["result"]:
                raise Conflict("There is no draft to save yet.")
            job_ids = list(dict.fromkeys(job_ids))
            if not set(job_ids) <= {j["job_id"] for j in improvement["jobs"]}:
                raise Conflict("One of the jobs is not part of this improvement.")
            # Checked before saving anything: a half-made CV would use the previous profile.
            if any(
                t["type"] == "cv" and t["job_id"] in job_ids and t["status"] in TASK_ACTIVE
                for t in self.tasks()
            ):
                raise Conflict("A CV is already being created for one of the jobs. Wait for it to finish.")
            if job_ids and improvement["apply"]:
                self.prepare_applications(
                    [(j, None) for j in job_ids], True, improvement["require_approval"], redo=True
                )
            else:
                for job_id in job_ids:
                    self.create_task("cv", job_id)
            self.docs.replace_profile(improvement["result"]["profile"])
            write_json(self.tasks_path, [t for t in self.tasks() if t["type"] != "improvement"])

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

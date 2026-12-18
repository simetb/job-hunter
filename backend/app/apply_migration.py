"""One-time migration of applications written before batches existed.

Run by `Store` when it opens a data dir, and by the runner when importing data from another
installation. Like `migration.py` it is explicit and idempotent: a record is migrated when it has no
`batch_id` key, nothing is written (and no backup is made) when nothing changes, and a copy of the data
is saved before the first change.

Nothing an older version queued can be submitted without the person: those applications go into one
paused batch in review mode, where each of them waits for the person's decision.
"""

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any

from .migration import STAGING_PREFIX, _backup, _read_json
from .persistence import now, write_json

log = logging.getLogger(__name__)

BACKUP_PREFIX = "backup-before-batch-apply-"
LEGACY_DETAIL = (
    "Prepared by an earlier version without being sent. "
    "Finish it in the browser and mark it as sent, or remove it."
)
INTERRUPTED_DETAIL = (
    "The local runner stopped while applying. Check on the portal whether the application was sent."
)
# Statuses of the previous version -> current ones, for the history.
HISTORY_STATUS = {
    "pending": "queued",
    "awaiting_approval": "awaiting_review",
    "preparing": "applying",
    "ready": "needs_attention",
    "needs_action": "needs_attention",
    "error": "needs_attention",
}
JOINS_BATCH = ("pending", "awaiting_approval", "creating_cv")
MAX_QUESTIONS = 12


def _attention(reason: str, detail: str, questions: list[str], at: str) -> dict[str, Any]:
    return {"reason": reason, "detail": detail[:500], "questions": questions[:MAX_QUESTIONS], "at": at}


def _last_submitted(application: dict[str, Any]) -> str | None:
    dates = [h["date"] for h in application.get("history") or [] if h.get("status") == "submitted"]
    return dates[-1] if dates else None


def _convert(application: dict[str, Any], batch_id: str | None) -> dict[str, Any]:
    """The application in the current format."""
    old = application["status"]
    at = application.get("updated") or now()
    history = [
        h | {"status": HISTORY_STATUS.get(h.get("status"), h.get("status"))}
        for h in application.get("history") or []
    ]
    todo = [t for t in application.get("todo") or [] if isinstance(t, str)]
    error = application.get("error") or ""
    attention = None
    status = old
    if old in ("pending", "awaiting_approval"):
        status = "awaiting_review" if batch_id else "needs_attention"
    elif old in ("preparing", "ready", "needs_action", "error"):
        status = "needs_attention"
    elif old == "creating_cv" and not batch_id:
        status = "needs_attention"
    if old == "preparing":
        attention = _attention("interrupted", INTERRUPTED_DETAIL, [], at)
    elif old == "ready":
        attention = _attention("legacy", LEGACY_DETAIL, [], at)
    elif old == "needs_action":
        attention = _attention("legacy", LEGACY_DETAIL, todo, at)
    elif old == "error":
        attention = _attention("error", error or "The agent could not complete the application.", [], at)
    elif status == "needs_attention":  # waiting for a decision, but another batch is already active
        attention = _attention("legacy", LEGACY_DETAIL, [], at)

    submission = None
    if (submitted_at := _last_submitted(application)) and status in ("submitted", "interview", "offer", "rejected"):
        submission = {"by": "person", "at": submitted_at, "portal": "", "evidence": "", "url": ""}

    if not history or history[-1]["status"] != status:
        history.append({"status": status, "date": at})
    converted = {k: v for k, v in application.items() if k not in ("todo", "error", "require_approval")}
    return converted | {
        "status": status,
        "history": history,
        "batch_id": batch_id if status in ("awaiting_review", "creating_cv") else None,
        "submit": False,
        "attention": attention,
        "submission": submission,
    }


def migrate_applications(data_dir: Path, *, backup: bool = True) -> bool:
    """Convert the applications of earlier versions. Returns whether anything changed."""
    data_dir = Path(data_dir)
    applications_path = data_dir / "applications.json"
    tasks_path = data_dir / "tasks.json"
    applications = _read_json(applications_path) if applications_path.exists() else None
    tasks = _read_json(tasks_path) if tasks_path.exists() else None

    old = [a for a in applications if isinstance(a, dict) and "batch_id" not in a] if isinstance(applications, list) else []
    stale_tasks = (
        [t for t in tasks if isinstance(t, dict) and t.get("type") == "improvement" and "require_approval" in t]
        if isinstance(tasks, list)
        else []
    )
    if not old and not stale_tasks:
        return False

    if backup and not data_dir.name.startswith(STAGING_PREFIX):
        where = _backup(data_dir, BACKUP_PREFIX)
        log.info("Applications in the old format found; copy saved in %s before migrating", where)

    batches_path = data_dir / "batches.json"
    store = _read_json(batches_path) if batches_path.exists() else None
    if not isinstance(store, dict) or not isinstance(store.get("batches"), list):
        store = {"batches": [], "portal_clock": {}}
    busy = any(b.get("status") in ("running", "paused") for b in store["batches"] if isinstance(b, dict))

    if old:
        batch_id = None if busy else uuid.uuid4().hex
        joined: list[str] = []
        converted = []
        for application in applications:
            if application in old:
                new = _convert(application, batch_id)
                if new["batch_id"]:
                    joined.append(new["id"])
                converted.append(new)
            else:
                converted.append(application)
        if joined:
            stamp = now()
            store["batches"].insert(
                0,
                {
                    "id": batch_id,
                    "mode": "review",
                    "cv": None,
                    "job_ids": joined,
                    "status": "paused",
                    "pause_reason": "person",
                    "paused_portal": None,
                    "resume_on": None,
                    "improvement": None,
                    "review_alerted": None,
                    "created": stamp,
                    "updated": stamp,
                    "finished": None,
                },
            )
            write_json(batches_path, store)
        write_json(applications_path, converted)

    for task in stale_tasks:
        task.pop("require_approval", None)
    if stale_tasks:
        write_json(tasks_path, tasks)
    return True

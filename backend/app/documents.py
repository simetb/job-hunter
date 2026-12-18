"""The user's CVs (PDF) and professional profile (Markdown)."""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .persistence import Conflict, now, write_atomic, write_json

MAX_CVS = 200  # applying in batch can create one per job


class Documents:
    """Locking is provided by `Store`, which is the one calling the methods that write."""

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir / "cvs"
        self._index = data_dir / "cvs.json"
        self._profile = data_dir / "profile.md"
        self._template = data_dir / "template.pdf"
        self._template_data = data_dir / "template.json"
        self._browser = data_dir / "browser.json"

    # --- CVs ---------------------------------------------------------------

    def cvs(self) -> list[dict[str, Any]]:
        return json.loads(self._index.read_bytes()) if self._index.exists() else []

    def cv(self, cv_id: str | None = None) -> dict[str, Any]:
        """The given CV or, if none is given, the primary one."""
        cvs = self.cvs()
        if not cvs:
            raise Conflict("Upload a CV first.")
        for cv in cvs:
            if cv["id"] == cv_id or (cv_id is None and cv["primary"]):
                return cv
        raise Conflict("That CV no longer exists.")

    def path(self, cv_id: str) -> Path:
        return self._dir / f"{self.cv(cv_id)['id']}.pdf"

    def add(self, content: bytes, name: str, file_name: str, **data: Any) -> dict[str, Any]:
        """`file_name` is the name the CV is attached under in an application."""
        cvs = self.cvs()
        if len(cvs) >= MAX_CVS:
            raise Conflict(f"There are already {MAX_CVS} CVs. Remove one before adding another.")
        cv = {
            "id": uuid.uuid4().hex,
            "name": name,
            "file_name": file_name,
            "primary": not cvs,
            "created": now(),
            "generated": False,
            "job_id": None,
            "warnings": [],
        } | data
        self._dir.mkdir(mode=0o700, exist_ok=True)
        write_atomic(self._dir / f"{cv['id']}.pdf", content)
        write_json(self._index, [cv, *cvs])
        return cv

    def make_primary(self, cv_id: str) -> None:
        chosen = self.cv(cv_id)["id"]
        write_json(self._index, [c | {"primary": c["id"] == chosen} for c in self.cvs()])

    def remove(self, cv_id: str) -> None:
        cv, path = self.cv(cv_id), self.path(cv_id)
        rest = [c for c in self.cvs() if c["id"] != cv_id]
        if cv["primary"] and rest:
            successor = next((c for c in rest if not c["generated"]), rest[0])
            successor["primary"] = True
        write_json(self._index, rest)
        path.unlink(missing_ok=True)

    # --- Template: reference CV for the look of the ones the AI creates ----------

    def template(self) -> dict[str, Any] | None:
        if not self._template.exists() or not self._template_data.exists():
            return None
        return json.loads(self._template_data.read_bytes())

    def template_path(self) -> Path:
        if not self.template():
            raise Conflict("There is no template.")
        return self._template

    def save_template(self, content: bytes, name: str) -> None:
        write_atomic(self._template, content)
        write_json(self._template_data, {"name": name, "created": now()})

    def remove_template(self) -> None:
        self._template_data.unlink(missing_ok=True)
        self._template.unlink(missing_ok=True)

    # --- Chrome chosen for applying, if several were connected. Written by the runner ---

    def browser(self) -> dict[str, Any] | None:
        return json.loads(self._browser.read_bytes()) if self._browser.exists() else None

    def forget_browser(self) -> None:
        self._browser.unlink(missing_ok=True)

    # --- Profile ------------------------------------------------------------

    def profile(self) -> str:
        return self._profile.read_text("utf-8") if self._profile.exists() else ""

    def profile_updated(self) -> datetime | None:
        """When the profile last changed (the file's modification time), or None if there is none."""
        if not self._profile.exists():
            return None
        return datetime.fromtimestamp(self._profile.stat().st_mtime, timezone.utc)

    def replace_profile(self, content: str) -> None:
        """Save a profile written by the AI and keep a copy of the previous one."""
        if previous := self.profile():
            write_atomic(self._profile.with_name("profile.previous.md"), previous.encode())
        self.save_profile(content)

    def save_profile(self, content: str) -> None:
        if content.strip():
            write_atomic(self._profile, content.encode())
        else:
            self._profile.unlink(missing_ok=True)

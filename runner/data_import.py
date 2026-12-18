"""Copy the data of another Job Hunter installation, for example the Docker one."""

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from startup import StartupError
from system import ROOT

# batches.json goes with applications.json: their batch, and when each portal may be used again.
JSON = ("preferences.json", "results.json", "run.json", "applications.json", "tasks.json", "cvs.json", "batches.json")
# Files of an installation written by a previous (Spanish-named) version.
OTHER = ("profile.md", "profile.previous.md", "template.pdf")
LEGACY_FILES = {
    "plantilla.json": "template.json",
    "plantilla.pdf": "template.pdf",
    "profile.anterior.md": "profile.previous.md",
    "navegador.json": "browser.json",
    "ia-externa.json": "external-ai.json",
}
# If any exists, the target already holds the user's work.
OWN = ("profile.md", "cvs.json", "applications.json", "results.json", "template.pdf")
# Status values that mean work is in progress, in the current and the legacy vocabulary.
ACTIVE = {
    "run.json": ("pending", "searching", "filtering", "pendiente", "buscando", "filtrando"),
    "tasks.json": ("pending", "running", "pendiente", "en_curso"),
    "applications.json": (
        "creating_cv", "queued", "applying",  # current
        "pending", "preparing", "creando_cv", "pendiente", "preparando",  # previous
    ),
}


def _source(folder: Path) -> Path:
    """Accept the program folder or directly its data folder."""
    for candidate in (folder / "data", folder):
        if any((candidate / name).is_file() for name in ("preferences.json", "profile.md", "cvs.json")):
            return candidate
    raise StartupError(f"No Job Hunter data in {folder}")


def _check(source: Path) -> None:
    for name in (*JSON, "plantilla.json", "template.json"):
        path = source / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_bytes())
        except ValueError as exc:
            raise StartupError(f"{path} is corrupted. Nothing was imported.") from exc
        items = data if isinstance(data, list) else [data]
        states = ACTIVE.get(name, ())
        if any(isinstance(i, dict) and (i.get("status") or i.get("estado")) in states for i in items):
            raise StartupError("The other installation has work in progress. Wait for it to finish or cancel it.")


def _migrate(folder: Path) -> None:
    """Convert data written by an older version to the current format, if needed."""
    # The backend owns the format and its migration; it is imported lazily because this module also
    # runs in launchers that have not loaded the backend yet.
    backend = str(ROOT / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    try:
        from app.migration import migrate_data_dir
    except ImportError:
        return  # the backend migrates the data itself when it opens the data folder
    migrate_data_dir(folder, backup=False)  # `folder` is already a copy
    from app.apply_migration import migrate_applications

    migrate_applications(folder, backup=False)


def import_data(folder: Path, target: Path, replace: bool = False) -> tuple[int, Path | None]:
    """Return how many files were copied and where the previous data went, if there was any."""
    source = _source(folder.expanduser().resolve())
    if target.resolve() == source:
        raise StartupError("That folder is the one this installation already uses.")
    _check(source)
    if not replace and any((target / name).exists() for name in (*OWN, "plantilla.pdf")):
        raise StartupError(
            "This installation already has data. From a terminal it can be replaced, keeping a copy of the current "
            "data: launcher.py import FOLDER --replace"
        )

    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Built aside: if anything fails, the current data stays untouched.
    new = Path(tempfile.mkdtemp(dir=target.parent, prefix=".importing-"))
    try:
        names = [*JSON, *OTHER, *LEGACY_FILES, "template.json"]
        files = [source / name for name in names if (source / name).is_file()]
        files += sorted((source / "cvs").glob("*.pdf"))
        for file in files:
            # Files of the old Spanish-named version are renamed; their content is converted by `_migrate`.
            copy = new / LEGACY_FILES.get(file.name, file.name) if file.parent == source else new / file.relative_to(source)
            copy.parent.mkdir(mode=0o700, exist_ok=True)
            shutil.copyfile(file, copy)
            copy.chmod(0o600)
        # The external AI connection may have been configured right before importing.
        for data_folder in (target, source):
            connection = next((p for n in ("external-ai.json", "ia-externa.json") if (p := data_folder / n).is_file()), None)
            if connection:
                shutil.copyfile(connection, new / "external-ai.json")
                (new / "external-ai.json").chmod(0o600)
                break
        _migrate(new)
        previous = None
        if target.exists():
            previous = target.with_name(f"{target.name}.previous-{time.strftime('%Y%m%d-%H%M%S')}")
            target.rename(previous)
        new.rename(target)
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    return len(files), previous

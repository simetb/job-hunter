"""One-time migration of data written by the Spanish-named versions to the English format.

Run automatically when `Store` opens a data dir, and by the runner when importing data from another
installation. It is explicit: every known file and field is listed below, and only keys and enum
values are renamed. Free text (names, profile, job titles, logs, answers) is never touched.

It is idempotent: it only renames old keys and maps old values, so data already in the new format
passes through unchanged and nothing is written (and no backup is made) when nothing changes.
"""

import json
import logging
import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .persistence import write_json

log = logging.getLogger(__name__)

BACKUP_PREFIX = "backup-before-english-"
# Staging copies made by the importer: the original data is untouched, so no backup is needed.
STAGING_PREFIX = ".importing-"

# --- Value maps (old -> new). Values already in the new vocabulary pass through. ---------------

WORK_MODE = {"remoto": "remote", "hibrido": "hybrid", "presencial": "onsite"}
EXPERIENCE_LEVEL = {"practicas": "internship"}
SEARCH_TYPE = {"ofertas": "jobs", "publicaciones": "posts"}
JOB_TYPE = {"oferta": "job", "publicacion": "post"}
JOB_STATUS = {"nueva": "new"}
SEARCH_STATUS = {
    "pendiente": "pending",
    "buscando": "searching",
    "filtrando": "filtering",
    "completado": "completed",
}
APPLICATION_STATUS = {
    "creando_cv": "creating_cv",
    "por_aprobar": "awaiting_approval",
    "pendiente": "pending",
    "preparando": "preparing",
    "requiere_accion": "needs_action",
    "lista": "ready",
    "enviada": "submitted",
    "entrevista": "interview",
    "oferta": "offer",
    "rechazada": "rejected",
}
TASK_STATUS = {"pendiente": "pending", "en_curso": "running", "completada": "completed"}
TASK_TYPE = {
    "analisis": "analysis",
    "revision": "review",
    "entrevista": "interview",
    "perfil": "profile",
    "mejora": "improvement",
    "portales": "portals",
    "empresas": "companies",
    "evaluacion": "evaluation",
    "diagnostico": "diagnostics",
    "conexion": "connection",
}
REQUIREMENT_STATUS = {"cumple": "met", "en_perfil": "in_profile", "parcial": "partial", "falta": "missing"}
IMPACT = {"alto": "high", "medio": "medium", "bajo": "low"}
PORTAL_ACCESS = {"abierto": "open", "limitado": "limited", "sin_comprobar": "unchecked"}

# --- Key maps (old -> new), one per context: the same word means different things in each. -----

PREFERENCES = {
    "tipos_busqueda": "search_types",
    "portales": "portals",
    "empresas": "companies",
    "puestos": "job_titles",
    "salario_minimo": "min_salary",
    "moneda": "currency",
    "aceptar_salario_no_publicado": "accept_unlisted_salary",
    "ubicaciones": "locations",
    "modalidades": "work_modes",
    "tecnologias_preferidas": "preferred_technologies",
    "tecnologias_excluidas": "excluded_technologies",
    "filtro_personalizado": "custom_filter",
    "nivel_experiencia": "experience_levels",
    "antiguedad_maxima_dias": "max_age_days",
    "compatibilidad_minima": "min_match",
    "maximo_resultados": "max_results",
    "proveedor_ia": "ai_provider",
    "comparar_automaticamente": "auto_compare",
    "modelos": "models",
}
PORTAL = {"nombre": "name", "dominio": "domain"}
COMPANY = {"nombre": "name", "web": "website"}
MODEL_USES = {"busqueda": "search", "analisis": "analysis", "propuesta": "apply"}
JOB = {
    "clave": "key",
    "tipo": "type",
    "puesto": "title",
    "empresa": "company",
    "ubicacion": "location",
    "modalidad": "work_mode",
    "salario_minimo": "min_salary",
    "salario_maximo": "max_salary",
    "fecha_publicacion": "posted_date",
    "tecnologias": "technologies",
    "compatibilidad": "match",
    "motivo_compatibilidad": "match_reason",
    "requisitos_faltantes": "missing_requirements",
    "estado": "status",
    "como_aplicar": "how_to_apply",
}
RUN = {
    "proveedor": "provider",
    "modelo": "model",
    "estado": "status",
    "creada": "created",
    "fin": "finished",
    "preferencias": "preferences",
}
APPLICATION = {
    "oferta": "job",
    "modelo": "model",
    "estado": "status",
    "actualizada": "updated",
    "historial": "history",
    "resumen": "summary",
    "pendientes": "todo",
    "aprobar": "require_approval",
}
NAMED = {"nombre": "name"}
HISTORY = {"estado": "status", "fecha": "date"}
TASK = {
    "tipo": "type",
    "oferta_id": "job_id",
    "oferta": "job",
    "resultado": "result",
    "proveedor": "provider",
    "modelo": "model",
    "estado": "status",
    "creada": "created",
    "fin": "finished",
    "respuestas": "answers",
    "texto": "text",
    "busca": "search_criteria",
    "ofertas": "jobs",
    "aplicar": "apply",
    "aprobar": "require_approval",
}
SEARCH_CRITERIA = {"puestos": "job_titles", "ubicaciones": "locations"}
ANSWER = {"pregunta": "question", "respuesta": "answer"}
QUESTION = {"pregunta": "question", "ayuda": "hint"}
CHOSEN_JOB = {"oferta_id": "job_id", "oferta": "job", "inicial": "initial_match"}
INTERVIEW_ROUND = {"perfil": "profile", "preguntas": "questions"}
CV_PROFILE = {"perfil": "profile", "avisos": "warnings"}
PROFILE_IMPROVEMENT = {"perfil": "profile", "cambios": "changes", "preguntas": "questions", "ofertas": "jobs"}
IMPROVED_JOB = {
    "oferta_id": "job_id",
    "compatibilidad": "match",
    "motivo": "reason",
    "pendientes": "gaps",
    "inicial": "initial_match",
}
GAP = {"requisito": "requirement", "motivo": "reason"}
ANALYSIS = {
    "oferta_completa": "full_posting",
    "resumen": "summary",
    "compatibilidad_perfil": "profile_match",
    "requisitos": "requirements",
}
CV_MATCH = {"nombre": "name", "compatibilidad": "match", "motivo": "reason"}
REQUIREMENT = {
    "requisito": "requirement",
    "obligatorio": "mandatory",
    "estado": "status",
    "detalle": "detail",
    "impacto": "impact",
    "mejora": "improvement",
}
REVIEW = {
    "resumen": "summary",
    "cobertura": "coverage",
    "omisiones": "omissions",
    "mejoras": "improvements",
    "discrepancias": "discrepancies",
}
OMISSION = {"experiencia": "experience", "sugerencia": "suggestion"}
REVIEW_IMPROVEMENT = {"problema": "problem", "propuesta": "fix"}
PORTAL_SCAN = {"resumen": "summary", "portales": "portals", "busca": "search_criteria"}
RECOMMENDED_PORTAL = {
    "nombre": "name",
    "dominio": "domain",
    "pais": "country",
    "especializado": "specialized",
    "motivo": "reason",
    "acceso": "access",
}
COMPANY_SCAN = {"resumen": "summary", "empresas": "companies", "busca": "search_criteria"}
RECOMMENDED_COMPANY = {
    "nombre": "name",
    "pais": "country",
    "web": "website",
    "motivo": "reason",
    "vacantes_confirmadas": "confirmed_openings",
}
EVALUATION_RESULT = {"oferta": "job", "activa": "active", "analisis": "analysis"}
DIAGNOSTICS = {"sistema": "os", "agentes": "agents"}
AGENT_STATUS = {"sesion": "logged_in", "problema": "problem"}
CONNECTION_TEST = {"modelo": "model", "herramientas": "tools"}
CV_ENTRY = {
    "nombre": "name",
    "archivo": "file_name",
    "principal": "primary",
    "creado": "created",
    "generado": "generated",
    "oferta": "job_id",
    "avisos": "warnings",
}
TEMPLATE = {"nombre": "name", "creada": "created"}
EXTERNAL_AI = {"direccion": "base_url", "modelo": "model", "clave": "api_key"}

# --- Helpers ----------------------------------------------------------------------------------


def _rename(obj: Any, keys: dict[str, str]) -> Any:
    if not isinstance(obj, dict):
        return obj
    return {keys.get(k, k): v for k, v in obj.items()}


def _map(value: Any, values: dict[str, str]) -> Any:
    return values.get(value, value) if isinstance(value, str) else value


def _each(items: Any, convert: Callable[[Any], Any]) -> Any:
    return [convert(i) for i in items] if isinstance(items, list) else items


def _field(obj: Any, name: str, convert: Callable[[Any], Any]) -> Any:
    """Apply `convert` to the value of `name`, if `obj` is a dict that has it."""
    if isinstance(obj, dict) and name in obj:
        obj[name] = convert(obj[name])
    return obj


# --- Converters, one per structure -----------------------------------------------------------


def _preferences(prefs: Any) -> Any:
    prefs = _rename(prefs, PREFERENCES)
    _field(prefs, "portals", lambda v: _each(v, lambda p: _rename(p, PORTAL)))
    # Companies were plain names in an older format: those stay strings.
    _field(prefs, "companies", lambda v: _each(v, lambda c: _rename(c, COMPANY)))
    _field(prefs, "search_types", lambda v: _each(v, lambda x: _map(x, SEARCH_TYPE)))
    _field(prefs, "work_modes", lambda v: _each(v, lambda x: _map(x, WORK_MODE)))
    _field(prefs, "experience_levels", lambda v: _each(v, lambda x: _map(x, EXPERIENCE_LEVEL)))
    if isinstance(prefs, dict) and isinstance(prefs.get("models"), dict):
        prefs["models"] = {k: _rename(v, MODEL_USES) for k, v in prefs["models"].items()}
    return prefs


def _preferences_file(prefs: Any) -> Any:
    converted = _preferences(prefs)
    # The old interface was only in Spanish: keep it that way for people who already use the app.
    if converted != prefs and isinstance(converted, dict) and "language" not in converted:
        converted["language"] = "es"
    return converted


def _job(job: Any) -> Any:
    job = _rename(job, JOB)
    _field(job, "work_mode", lambda v: _map(v, WORK_MODE))
    _field(job, "type", lambda v: _map(v, JOB_TYPE))
    _field(job, "status", lambda v: _map(v, JOB_STATUS))
    if isinstance(job, dict) and isinstance(job.get("id"), str) and job["id"].startswith("evaluacion-"):
        job["id"] = "evaluation-" + job["id"].removeprefix("evaluacion-")
    return job


def _results(jobs: Any) -> Any:
    return _each(jobs, _job)


def _run(run: Any) -> Any:
    run = _rename(run, RUN)
    _field(run, "status", lambda v: _map(v, SEARCH_STATUS))
    _field(run, "preferences", _preferences)
    return run


def _application(application: Any) -> Any:
    application = _rename(application, APPLICATION)
    _field(application, "status", lambda v: _map(v, APPLICATION_STATUS))
    _field(application, "job", _job)
    _field(application, "cv", lambda v: _rename(v, NAMED))

    def history_item(item: Any) -> Any:
        item = _rename(item, HISTORY)
        return _field(item, "status", lambda v: _map(v, APPLICATION_STATUS))

    _field(application, "history", lambda v: _each(v, history_item))
    return application


def _question(question: Any) -> Any:
    return _rename(question, QUESTION)


def _analysis(analysis: Any) -> Any:
    analysis = _rename(analysis, ANALYSIS)
    _field(analysis, "cvs", lambda v: _each(v, lambda c: _rename(c, CV_MATCH)))

    def requirement(item: Any) -> Any:
        item = _rename(item, REQUIREMENT)
        _field(item, "status", lambda v: _map(v, REQUIREMENT_STATUS))
        return _field(item, "impact", lambda v: _map(v, IMPACT))

    _field(analysis, "requirements", lambda v: _each(v, requirement))
    return analysis


def _evaluation_result(result: Any) -> Any:
    result = _rename(result, EVALUATION_RESULT)
    _field(result, "job", _job)
    return _field(result, "analysis", _analysis)


def _review(result: Any) -> Any:
    result = _rename(result, REVIEW)
    _field(result, "omissions", lambda v: _each(v, lambda o: _rename(o, OMISSION)))
    return _field(result, "improvements", lambda v: _each(v, lambda i: _rename(i, REVIEW_IMPROVEMENT)))


def _interview(result: Any) -> Any:
    result = _rename(result, INTERVIEW_ROUND)
    return _field(result, "questions", lambda v: _each(v, _question))


def _improvement_result(result: Any) -> Any:
    result = _rename(result, PROFILE_IMPROVEMENT)
    _field(result, "questions", lambda v: _each(v, _question))

    def improved(item: Any) -> Any:
        item = _rename(item, IMPROVED_JOB)
        return _field(item, "gaps", lambda v: _each(v, lambda g: _rename(g, GAP)))

    return _field(result, "jobs", lambda v: _each(v, improved))


def _search_criteria(criteria: Any) -> Any:
    return _rename(criteria, SEARCH_CRITERIA)


def _portal_scan(result: Any) -> Any:
    result = _rename(result, PORTAL_SCAN)

    def portal(item: Any) -> Any:
        item = _rename(item, RECOMMENDED_PORTAL)
        return _field(item, "access", lambda v: _map(v, PORTAL_ACCESS))

    _field(result, "portals", lambda v: _each(v, portal))
    return _field(result, "search_criteria", _search_criteria)


def _company_scan(result: Any) -> Any:
    result = _rename(result, COMPANY_SCAN)
    _field(result, "companies", lambda v: _each(v, lambda c: _rename(c, RECOMMENDED_COMPANY)))
    return _field(result, "search_criteria", _search_criteria)


def _diagnostics(result: Any) -> Any:
    result = _rename(result, DIAGNOSTICS)
    return _field(
        result,
        "agents",
        lambda v: {k: _rename(a, AGENT_STATUS) for k, a in v.items()} if isinstance(v, dict) else v,
    )


# Converter for the result of each task type (by its new name). Types not listed keep their result.
TASK_RESULTS: dict[str, Callable[[Any], Any]] = {
    "analysis": _analysis,
    "evaluation": _evaluation_result,
    "review": _review,
    "interview": _interview,
    "profile": lambda r: _rename(r, CV_PROFILE),
    "improvement": _improvement_result,
    "portals": _portal_scan,
    "companies": _company_scan,
    "diagnostics": _diagnostics,
    "connection": lambda r: _rename(r, CONNECTION_TEST),
    "chrome": lambda r: _rename(r, NAMED),
}


def _task(task: Any) -> Any:
    task = _rename(task, TASK)
    _field(task, "type", lambda v: _map(v, TASK_TYPE))
    _field(task, "status", lambda v: _map(v, TASK_STATUS))
    _field(task, "job", _job)
    _field(task, "answers", lambda v: _each(v, lambda a: _rename(a, ANSWER)))
    _field(task, "search_criteria", _search_criteria)

    def chosen_job(item: Any) -> Any:
        return _field(_rename(item, CHOSEN_JOB), "job", _job)

    _field(task, "jobs", lambda v: _each(v, chosen_job))
    if isinstance(task, dict) and task.get("type") in TASK_RESULTS:
        _field(task, "result", TASK_RESULTS[task["type"]])
    return task


def _cv_entry(cv: Any) -> Any:
    return _rename(cv, CV_ENTRY)


# (current name, legacy name or None, converter). The legacy file is renamed to the current one.
JSON_FILES: tuple[tuple[str, str | None, Callable[[Any], Any]], ...] = (
    ("preferences.json", None, _preferences_file),
    ("results.json", None, _results),
    ("run.json", None, _run),
    ("applications.json", None, lambda d: _each(d, _application)),
    ("tasks.json", None, lambda d: _each(d, _task)),
    ("cvs.json", None, lambda d: _each(d, _cv_entry)),
    ("template.json", "plantilla.json", lambda d: _rename(d, TEMPLATE)),
    ("browser.json", "navegador.json", lambda d: _rename(d, NAMED)),
    ("external-ai.json", "ia-externa.json", lambda d: _rename(d, EXTERNAL_AI)),
)
# Files that only change name.
RENAMED_FILES = (("template.pdf", "plantilla.pdf"), ("profile.previous.md", "profile.anterior.md"))
SECRET_FILES = ("external-ai.json",)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None  # unreadable: leave it as it is; the app reports it where it is used


def _backup(data_dir: Path, prefix: str = BACKUP_PREFIX) -> Path:
    """Copy the whole data dir next to it (not inside it, so a later import does not loop)."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    parent = data_dir.resolve().parent
    destination = parent / f"{prefix}{stamp}"
    ignore = shutil.ignore_patterns("backup-before-*")
    counter = 1
    while destination.exists():
        counter += 1
        destination = parent / f"{prefix}{stamp}-{counter}"
    try:
        shutil.copytree(data_dir, destination, ignore=ignore)
    except OSError:
        shutil.rmtree(destination, ignore_errors=True)
        # Where the parent is not writable (the Docker container), keep it beside the data.
        destination = data_dir / destination.name
        shutil.rmtree(destination, ignore_errors=True)
        shutil.copytree(data_dir, destination, ignore=ignore)
    try:
        destination.chmod(0o700)  # it can hold the external AI key
    except OSError:
        pass
    return destination


def migrate_data_dir(data_dir: Path, *, backup: bool = True) -> bool:
    """Convert old Spanish-format data in `data_dir`. Returns whether anything was migrated.

    Before changing anything, the original dir is copied to
    `<data_dir>/../backup-before-english-<timestamp>`. Folders the importer is staging
    (`.importing-*`) are copies already, so they get no backup unless `backup` says so explicitly.
    """
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        return False

    # Plan first, in memory: (target path, converted data, legacy path to delete)
    writes: list[tuple[Path, Any, Path | None]] = []
    for current, legacy, convert in JSON_FILES:
        current_path = data_dir / current
        legacy_path = data_dir / legacy if legacy else None
        if legacy_path is not None and legacy_path.exists():
            old = _read_json(legacy_path)
            if old is None:
                continue
            if not current_path.exists():
                writes.append((current_path, convert(old), legacy_path))
            else:  # both exist: the current one wins, the legacy one is already in the backup
                writes.append((legacy_path, None, legacy_path))
        if current_path.exists():
            data = _read_json(current_path)
            if data is not None and convert(data) != data:
                writes.append((current_path, convert(data), None))
    renames = []
    for current, legacy in RENAMED_FILES:
        if (data_dir / legacy).exists():
            renames.append((data_dir / legacy, data_dir / current))
    if not writes and not renames:
        return False

    if backup and not data_dir.name.startswith(STAGING_PREFIX):
        where = _backup(data_dir)
        log.info("Data in the old format found; copy saved in %s before migrating", where)
    for path, data, legacy_path in writes:
        if data is not None:
            write_json(path, data)
            if path.name in SECRET_FILES and os.name == "posix":
                path.chmod(0o600)
        if legacy_path is not None:
            legacy_path.unlink(missing_ok=True)
    for old, new in renames:
        if new.exists():  # the current one wins; the old one is in the backup
            old.unlink()
        else:
            os.replace(old, new)
    return True

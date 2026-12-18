"""Migration of data written by the Spanish-named versions (old file names, keys and enum values)."""

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.migration import BACKUP_PREFIX, migrate_data_dir
from app.models import (
    Analysis,
    CompanyScan,
    Diagnostics,
    InterviewRound,
    Job,
    PortalScan,
    ProfileImprovement,
    Review,
    SavedPreferences,
)

TOKEN = "t" * 64

# --- Old-format fixtures, modelled on the models of the Spanish version -----------------------

OLD_PREFERENCES = {
    "tipos_busqueda": ["ofertas", "publicaciones"],
    "portales": [{"nombre": "LinkedIn", "dominio": "linkedin.com"}, {"nombre": "InfoJobs", "dominio": "infojobs.net"}],
    "empresas": [{"nombre": "CCU", "web": "ccu.cl"}, {"nombre": "Rappi", "web": None}],
    "puestos": ["Desarrollador Backend"],
    "salario_minimo": 30000,
    "moneda": "EUR",
    "aceptar_salario_no_publicado": True,
    "ubicaciones": ["España"],
    "modalidades": ["remoto", "hibrido", "presencial"],
    "tecnologias_preferidas": ["Python"],
    "tecnologias_excluidas": ["PHP"],
    "filtro_personalizado": "Excluir puestos de venta directa",
    "nivel_experiencia": ["practicas", "junior", "mid-level"],
    "antiguedad_maxima_dias": 30,
    "compatibilidad_minima": 60,
    "maximo_resultados": 20,
    "proveedor_ia": "codex",
    "comparar_automaticamente": False,
    "modelos": {
        "claude": {"busqueda": "m1", "analisis": "m2", "cv": "m3", "propuesta": "m4"},
        "codex": {"busqueda": "x1", "analisis": "x2", "cv": "x3"},
        "api": {"busqueda": "", "analisis": "", "cv": ""},
    },
}


def old_job(number: int, **changes) -> dict:
    return {
        "id": f"linkedin-{number}",
        "clave": str(number),
        "tipo": "oferta",
        "puesto": "Gestión de KAM",
        "empresa": "Ñandú S.A.",
        "ubicacion": "Madrid, España",
        "modalidad": "hibrido",
        "salario_minimo": 30000.0,
        "salario_maximo": None,
        "fecha_publicacion": "2025-01-10",
        "tecnologias": ["Excel"],
        "compatibilidad": 85,
        "motivo_compatibilidad": "Encaja con tu experiencia",
        "requisitos_faltantes": ["Inglés C1"],
        "url": f"https://www.linkedin.com/jobs/view/{number}",
        "estado": "nueva",
        "como_aplicar": "",
        "portal": "LinkedIn",
    } | changes


OLD_REQUISITO = {
    "requisito": "Kubernetes", "obligatorio": True, "estado": "falta",
    "detalle": "No consta", "impacto": "alto", "mejora": "Despliega un proyecto",
}
OLD_ANALISIS = {
    "oferta_completa": True,
    "resumen": "Encaja bien",
    "cvs": [{"cv_id": "cv1", "nombre": "CV principal", "compatibilidad": 70, "motivo": "Casi todo"}],
    "compatibilidad_perfil": 75,
    "requisitos": [OLD_REQUISITO, OLD_REQUISITO | {"estado": "en_perfil", "impacto": "bajo"}],
}


def old_task(tipo: str, **changes) -> dict:
    return {
        "id": f"t-{tipo}",
        "tipo": tipo,
        "oferta_id": None,
        "cv_id": None,
        "oferta": None,
        "resultado": None,
        "proveedor": "claude",
        "modelo": "m",
        "estado": "completada",
        "creada": "2025-01-01T10:00:00+00:00",
        "fin": "2025-01-01T10:05:00+00:00",
        "error": None,
        "logs": ["[inicio]", "[fin] Terminado"],
    } | changes


OLD_PERFIL = {"perfil": "# Mi perfil\n\nExperiencia en ventas", "preguntas": [{"pregunta": "¿Idiomas?", "ayuda": "Nivel"}]}
OLD_TASKS = [
    old_task("analisis", oferta_id="1000001", oferta=old_job(1000001), resultado=OLD_ANALISIS),
    old_task(
        "revision", cv_id="cv1",
        resultado={
            "resumen": "Bien", "cobertura": 70,
            "omisiones": [{"experiencia": "Liderazgo", "sugerencia": "Añádelo"}],
            "mejoras": [{"problema": "Muy largo", "propuesta": "Acórtalo"}],
            "discrepancias": ["Fechas distintas"],
        },
    ),
    old_task("cv", oferta_id="1000001", oferta=old_job(1000001), resultado={"cv_id": "cv1"}),
    old_task(
        "entrevista", respuestas=[{"pregunta": "¿Nombre?", "respuesta": "Ana"}],
        resultado=OLD_PERFIL,
    ),
    old_task("perfil", cv_id="cv1", resultado={"perfil": "# Perfil", "avisos": ["Falta una fecha"]}),
    old_task(
        "mejora",
        estado="pendiente",
        ofertas=[{"oferta_id": "1000001", "oferta": old_job(1000001), "inicial": 62}],
        aplicar=True, aprobar=False,
        respuestas=[{"pregunta": "¿Has negociado?", "respuesta": "Sí"}],
        resultado={
            "perfil": "# Mejorado", "cambios": ["Negociación"],
            "preguntas": [{"pregunta": "¿Más?", "ayuda": ""}],
            "ofertas": [{
                "oferta_id": "1000001", "compatibilidad": 81, "motivo": "Mejor",
                "pendientes": [{"requisito": "SAP", "motivo": "No consta"}], "inicial": 62,
            }],
        },
    ),
    old_task(
        "portales", busca={"puestos": ["KAM"], "ubicaciones": ["Chile"]},
        resultado={
            "resumen": "Dos portales",
            "portales": [{
                "nombre": "InfoJobs", "dominio": "infojobs.net", "pais": "España",
                "especializado": False, "motivo": "Generalista", "acceso": "sin_comprobar",
            }],
            "busca": {"puestos": ["KAM"], "ubicaciones": ["Chile"]},
        },
    ),
    old_task(
        "empresas", busca={"puestos": ["KAM"], "ubicaciones": ["Chile"]},
        resultado={
            "resumen": "Una empresa",
            "empresas": [{
                "nombre": "CCU", "sector": "Bebidas", "pais": "Chile", "web": "ccu.cl",
                "motivo": "Contratan", "vacantes_confirmadas": True,
            }],
            "busca": {"puestos": ["KAM"], "ubicaciones": ["Chile"]},
        },
    ),
    old_task(
        "evaluacion", oferta_id="abcdef0123456789", oferta=old_job(1000009, id="evaluacion-abcdef0123456789"),
        resultado={"oferta": old_job(1000009, id="evaluacion-abcdef0123456789"), "activa": True, "analisis": OLD_ANALISIS},
    ),
    old_task("evaluacion", id="t-evaluacion-pendiente", estado="pendiente", oferta_id="0123456789abcdef", oferta={"url": "https://a.cl/1"}, texto="Texto pegado"),
    old_task(
        "diagnostico",
        resultado={
            "sistema": "linux",
            "agentes": {
                "claude": {"version": "2.1", "sesion": True, "problema": None},
                "codex": {"version": None, "sesion": False, "problema": "No instalado"},
            },
        },
    ),
    old_task("conexion", proveedor="api", resultado={"modelo": "m", "herramientas": True}),
    old_task("chrome", resultado={"nombre": "Portátil"}),
    old_task("analisis", id="t-analisis-en-curso", estado="en_curso", oferta_id="1000002", oferta=old_job(1000002)),
    old_task("analisis", id="t-analisis-error", estado="error", oferta_id="1000003", oferta=old_job(1000003), error="Fallo de la IA"),
]

OLD_APPLICATIONS = [
    {
        "id": "1000001",
        "oferta": old_job(1000001, tipo="publicacion", como_aplicar="Correo a rrhh@x.cl"),
        "cv": {"id": "cv1", "nombre": "CV principal"},
        "estado": "lista",
        "actualizada": "2025-01-02T10:00:00+00:00",
        "historial": [
            {"estado": "creando_cv", "fecha": "2025-01-01T10:00:00+00:00"},
            {"estado": "por_aprobar", "fecha": "2025-01-01T10:01:00+00:00"},
            {"estado": "pendiente", "fecha": "2025-01-01T10:02:00+00:00"},
            {"estado": "preparando", "fecha": "2025-01-01T10:03:00+00:00"},
            {"estado": "lista", "fecha": "2025-01-02T10:00:00+00:00"},
        ],
        "error": None,
        "resumen": "Todo listo para enviar",
        "pendientes": ["Subir la carta de presentación"],
        "logs": ["[chrome] navegando"],
        "modelo": "m4",
        "aprobar": True,
    },
    {
        "id": "1000002",
        "oferta": old_job(1000002),
        "cv": None,
        "estado": "requiere_accion",
        "actualizada": "2025-01-03T10:00:00+00:00",
        "historial": [
            {"estado": "pendiente", "fecha": "2025-01-03T09:00:00+00:00"},
            {"estado": "requiere_accion", "fecha": "2025-01-03T10:00:00+00:00"},
        ],
        "error": None, "resumen": "", "pendientes": [], "logs": [], "modelo": "m4", "aprobar": False,
    },
    {
        "id": "1000003", "oferta": old_job(1000003), "cv": None, "estado": "enviada",
        "actualizada": "2025-01-04T10:00:00+00:00",
        "historial": [{"estado": "enviada", "fecha": "2025-01-04T10:00:00+00:00"}],
        "error": None, "resumen": "", "pendientes": [], "logs": [], "modelo": "m4", "aprobar": False,
    },
]
OLD_RUN = {
    "id": "run1",
    "proveedor": "claude",
    "modelo": "m1",
    "estado": "filtrando",
    "creada": "2025-01-05T10:00:00+00:00",
    "fin": None,
    "error": None,
    "total": None,
    "logs": ["[inicio]", "[validación] 3 de 5 ofertas aceptadas"],
    "preferencias": OLD_PREFERENCES,
}
OLD_CVS = [
    {
        "id": "cv1", "nombre": "CV principal", "archivo": "CV Ana Peña.pdf", "principal": True,
        "creado": "2025-01-01T09:00:00+00:00", "generado": False, "oferta": None, "avisos": [],
    },
    {
        "id": "cv2", "nombre": "KAM (Ñandú)", "archivo": "CV Ana.pdf", "principal": False,
        "creado": "2025-01-02T09:00:00+00:00", "generado": True, "oferta": "1000001", "avisos": ["Falta el teléfono"],
    },
]
OLD_FILES: dict[str, object] = {
    "preferences.json": OLD_PREFERENCES,
    "results.json": [
        old_job(1000010, puesto="Jefe de ventas"),
        old_job(1000011, puesto="Analista", tipo="publicacion", modalidad=None),
    ],
    "run.json": OLD_RUN,
    "applications.json": OLD_APPLICATIONS,
    "tasks.json": OLD_TASKS,
    "cvs.json": OLD_CVS,
    "plantilla.json": {"nombre": "Diseño propio", "creada": "2025-01-01T09:00:00+00:00"},
    "navegador.json": {"id": "abcdefgh", "nombre": "Portátil de casa"},
    "ia-externa.json": {"direccion": "https://api.example.com/v1", "modelo": "casa/m:free", "clave": "secreta-123"},
}
PROFILE = "# Perfil\n\nVendedor con 10 años de experiencia. Excelente trato con el cliente."


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A data dir written by the old version, inside a home folder that can hold a sibling backup."""
    data = tmp_path / "home" / "data"
    data.mkdir(parents=True)
    for name, content in OLD_FILES.items():
        (data / name).write_text(json.dumps(content, ensure_ascii=False, indent=2), "utf-8")
    (data / "profile.md").write_text(PROFILE, "utf-8")
    (data / "profile.anterior.md").write_text("# Perfil anterior", "utf-8")
    (data / "plantilla.pdf").write_bytes(b"%PDF-1.7 plantilla")
    (data / "cvs").mkdir()
    (data / "cvs" / "cv1.pdf").write_bytes(b"%PDF-1.7 cv1")
    if os.name == "posix":
        (data / "ia-externa.json").chmod(0o600)
    return data


def load(data: Path, name: str):
    return json.loads((data / name).read_text("utf-8"))


def backups(data: Path) -> list[Path]:
    return sorted(data.parent.glob(f"{BACKUP_PREFIX}*"))


def test_files_are_renamed(home):
    assert migrate_data_dir(home) is True
    for old in ("plantilla.json", "plantilla.pdf", "navegador.json", "ia-externa.json", "profile.anterior.md"):
        assert not (home / old).exists(), old
    for new in ("template.json", "template.pdf", "browser.json", "external-ai.json", "profile.previous.md"):
        assert (home / new).exists(), new
    assert (home / "template.pdf").read_bytes() == b"%PDF-1.7 plantilla"
    assert (home / "profile.previous.md").read_text("utf-8") == "# Perfil anterior"
    assert (home / "cvs" / "cv1.pdf").read_bytes() == b"%PDF-1.7 cv1"


def test_backup_is_a_sibling_copy_of_the_original(home):
    migrate_data_dir(home)
    [backup] = backups(home)
    assert backup.parent == home.parent
    assert not list(home.glob(f"{BACKUP_PREFIX}*"))  # never inside the data dir
    for name, content in OLD_FILES.items():
        assert json.loads((backup / name).read_text("utf-8")) == content, name
    assert (backup / "profile.md").read_text("utf-8") == PROFILE
    assert (backup / "cvs" / "cv1.pdf").read_bytes() == b"%PDF-1.7 cv1"
    assert (backup / "plantilla.pdf").exists()


def test_is_idempotent(home):
    assert migrate_data_dir(home) is True
    snapshot = {p.name: p.read_bytes() for p in home.iterdir() if p.is_file()}
    assert migrate_data_dir(home) is False
    assert {p.name: p.read_bytes() for p in home.iterdir() if p.is_file()} == snapshot
    assert len(backups(home)) == 1  # nothing new to back up the second time


def test_new_format_data_is_left_alone(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "preferences.json").write_text(SavedPreferences.model_validate(_new_preferences()).model_dump_json())
    before = (data / "preferences.json").read_bytes()
    assert migrate_data_dir(data) is False
    assert (data / "preferences.json").read_bytes() == before
    assert not backups(data)
    assert migrate_data_dir(tmp_path / "missing") is False


def _new_preferences() -> dict:
    return {
        "job_titles": ["Dev"], "min_salary": 0, "currency": "EUR", "accept_unlisted_salary": True,
        "locations": ["Chile"], "work_modes": ["remote"], "preferred_technologies": [],
        "excluded_technologies": [], "experience_levels": ["junior"], "max_age_days": 30,
        "min_match": 60, "max_results": 20, "ai_provider": "claude", "language": "en",
    }


def test_staging_folders_of_the_importer_get_no_backup(tmp_path):
    staging = tmp_path / ".importing-abc"
    staging.mkdir()
    (staging / "preferences.json").write_text(json.dumps(OLD_PREFERENCES))
    assert migrate_data_dir(staging) is True
    assert not backups(staging)
    assert "job_titles" in load(staging, "preferences.json")
    other = tmp_path / "other"
    other.mkdir()
    (other / "preferences.json").write_text(json.dumps(OLD_PREFERENCES))
    assert migrate_data_dir(other, backup=False) is True
    assert not backups(other)


def test_preferences(home):
    migrate_data_dir(home)
    prefs = load(home, "preferences.json")
    parsed = SavedPreferences.model_validate(prefs)  # valid against the current model
    assert prefs["search_types"] == ["jobs", "posts"]
    assert prefs["work_modes"] == ["remote", "hybrid", "onsite"]
    assert prefs["experience_levels"] == ["internship", "junior", "mid-level"]
    assert prefs["portals"][1] == {"name": "InfoJobs", "domain": "infojobs.net"}
    assert prefs["companies"][0] == {"name": "CCU", "website": "ccu.cl"}
    assert prefs["models"]["claude"] == {"search": "m1", "analysis": "m2", "cv": "m3", "apply": "m4"}
    assert prefs["models"]["codex"] == {"search": "x1", "analysis": "x2", "cv": "x3"}
    assert (parsed.ai_provider, parsed.auto_compare, parsed.min_match) == ("codex", False, 60)
    # Free text is untouched.
    assert prefs["job_titles"] == ["Desarrollador Backend"]
    assert prefs["custom_filter"] == "Excluir puestos de venta directa"
    assert prefs["locations"] == ["España"]
    # People who used the Spanish interface keep it.
    assert prefs["language"] == "es"


def test_results_and_run(home):
    migrate_data_dir(home)
    results = load(home, "results.json")
    jobs = [Job.model_validate(j) for j in results]
    assert [(j.work_mode, j.status) for j in jobs] == [("hybrid", "new"), (None, "new")]
    assert [r["type"] for r in results] == ["job", "post"]  # stored values; `type` is recomputed from the URL
    assert results[0]["key"] == "1000010"
    assert results[0]["title"] == "Jefe de ventas" and results[0]["company"] == "Ñandú S.A."
    assert results[0]["match_reason"] == "Encaja con tu experiencia"
    run = load(home, "run.json")
    assert (run["provider"], run["model"], run["status"], run["finished"]) == ("claude", "m1", "filtering", None)
    assert run["logs"] == ["[inicio]", "[validación] 3 de 5 ofertas aceptadas"]  # logs are not touched
    SavedPreferences.model_validate(run["preferences"])


def test_applications(home):
    migrate_data_dir(home)
    applications = load(home, "applications.json")
    first, second, third = applications
    Job.model_validate(first["job"])
    assert first["job"]["type"] == "post" and first["job"]["how_to_apply"] == "Correo a rrhh@x.cl"
    assert (first["status"], first["updated"], first["require_approval"]) == ("ready", "2025-01-02T10:00:00+00:00", True)
    assert first["cv"] == {"id": "cv1", "name": "CV principal"}
    assert [h["status"] for h in first["history"]] == [
        "creating_cv", "awaiting_approval", "pending", "preparing", "ready",
    ]
    assert first["history"][0]["date"] == "2025-01-01T10:00:00+00:00"
    assert first["summary"] == "Todo listo para enviar"
    assert first["todo"] == ["Subir la carta de presentación"]
    assert first["logs"] == ["[chrome] navegando"] and first["model"] == "m4"
    assert (second["status"], second["cv"]) == ("needs_action", None)
    assert third["status"] == "submitted" and third["history"] == [
        {"status": "submitted", "date": "2025-01-04T10:00:00+00:00"}
    ]


def test_tasks_validate_against_the_current_models(home):
    migrate_data_dir(home)
    tasks = {t["id"]: t for t in load(home, "tasks.json")}
    assert [t["type"] for t in load(home, "tasks.json")] == [
        "analysis", "review", "cv", "interview", "profile", "improvement", "portals", "companies",
        "evaluation", "evaluation", "diagnostics", "connection", "chrome", "analysis", "analysis",
    ]
    analysis = tasks["t-analisis"]
    assert (analysis["job_id"], analysis["status"], analysis["provider"], analysis["finished"]) == (
        "1000001", "completed", "claude", "2025-01-01T10:05:00+00:00",
    )
    Job.model_validate(analysis["job"])
    parsed = Analysis.model_validate(analysis["result"])
    assert parsed.profile_match == 75 and parsed.requirements[0].status == "missing"
    assert [r.status for r in parsed.requirements] == ["missing", "in_profile"]
    assert [r.impact for r in parsed.requirements] == ["high", "low"]
    assert analysis["result"]["cvs"][0] == {"cv_id": "cv1", "name": "CV principal", "match": 70, "reason": "Casi todo"}
    assert analysis["logs"] == ["[inicio]", "[fin] Terminado"]

    Review.model_validate(tasks["t-revision"]["result"])
    assert tasks["t-revision"]["cv_id"] == "cv1"
    assert tasks["t-cv"]["result"] == {"cv_id": "cv1"}
    interview = tasks["t-entrevista"]
    InterviewRound.model_validate(interview["result"])
    assert interview["answers"] == [{"question": "¿Nombre?", "answer": "Ana"}]
    assert interview["result"]["profile"] == "# Mi perfil\n\nExperiencia en ventas"
    assert tasks["t-perfil"]["result"] == {"profile": "# Perfil", "warnings": ["Falta una fecha"]}

    improvement = tasks["t-mejora"]
    assert improvement["status"] == "pending" and improvement["apply"] is True
    assert improvement["require_approval"] is False
    assert improvement["jobs"][0]["job_id"] == "1000001" and improvement["jobs"][0]["initial_match"] == 62
    Job.model_validate(improvement["jobs"][0]["job"])
    ProfileImprovement.model_validate(improvement["result"])
    assert improvement["result"]["jobs"][0]["gaps"] == [{"requirement": "SAP", "reason": "No consta"}]
    assert improvement["result"]["jobs"][0]["initial_match"] == 62
    assert improvement["answers"] == [{"question": "¿Has negociado?", "answer": "Sí"}]

    portals = tasks["t-portales"]
    PortalScan.model_validate(portals["result"])
    assert portals["result"]["portals"][0]["access"] == "unchecked"
    assert portals["search_criteria"] == {"job_titles": ["KAM"], "locations": ["Chile"]}
    assert portals["result"]["search_criteria"] == {"job_titles": ["KAM"], "locations": ["Chile"]}
    companies = tasks["t-empresas"]
    CompanyScan.model_validate(companies["result"])
    assert companies["result"]["companies"][0]["confirmed_openings"] is True

    evaluations = [t for t in load(home, "tasks.json") if t["type"] == "evaluation"]
    done, pending = evaluations
    assert done["job"]["id"] == "evaluation-abcdef0123456789"
    assert done["result"]["job"]["id"] == "evaluation-abcdef0123456789"
    assert done["result"]["active"] is True
    Analysis.model_validate(done["result"]["analysis"])
    assert pending["status"] == "pending" and pending["job"] == {"url": "https://a.cl/1"}
    assert pending["text"] == "Texto pegado"

    diagnostics = tasks["t-diagnostico"]
    Diagnostics.model_validate(diagnostics["result"])
    assert diagnostics["result"]["agents"]["codex"] == {"version": None, "logged_in": False, "problem": "No instalado"}
    assert tasks["t-conexion"]["result"] == {"model": "m", "tools": True}
    assert tasks["t-chrome"]["result"] == {"name": "Portátil"}
    statuses = [t["status"] for t in load(home, "tasks.json")][-2:]
    assert statuses == ["running", "error"]
    assert load(home, "tasks.json")[-1]["error"] == "Fallo de la IA"


def test_cvs_template_browser(home):
    migrate_data_dir(home)
    assert load(home, "cvs.json") == [
        {
            "id": "cv1", "name": "CV principal", "file_name": "CV Ana Peña.pdf", "primary": True,
            "created": "2025-01-01T09:00:00+00:00", "generated": False, "job_id": None, "warnings": [],
        },
        {
            "id": "cv2", "name": "KAM (Ñandú)", "file_name": "CV Ana.pdf", "primary": False,
            "created": "2025-01-02T09:00:00+00:00", "generated": True, "job_id": "1000001",
            "warnings": ["Falta el teléfono"],
        },
    ]
    assert load(home, "template.json") == {"name": "Diseño propio", "created": "2025-01-01T09:00:00+00:00"}
    assert load(home, "browser.json") == {"id": "abcdefgh", "name": "Portátil de casa"}
    assert (home / "profile.md").read_text("utf-8") == PROFILE  # the profile is never rewritten


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_external_ai_key_keeps_private_permissions(home):
    (home / "ia-externa.json").chmod(0o644)  # even if it had been loosened
    migrate_data_dir(home)
    file = home / "external-ai.json"
    assert load(home, "external-ai.json") == {
        "base_url": "https://api.example.com/v1", "model": "casa/m:free", "api_key": "secreta-123",
    }
    assert file.stat().st_mode & 0o077 == 0
    [backup] = backups(home)
    assert backup.stat().st_mode & 0o077 == 0  # the backup holds the key too


def test_current_file_wins_when_both_exist(home):
    (home / "template.json").write_text(json.dumps({"name": "Nueva", "created": "2025-02-01T00:00:00+00:00"}))
    (home / "template.pdf").write_bytes(b"%PDF-1.7 nueva")
    migrate_data_dir(home)
    assert load(home, "template.json")["name"] == "Nueva"
    assert (home / "template.pdf").read_bytes() == b"%PDF-1.7 nueva"
    assert not (home / "plantilla.json").exists() and not (home / "plantilla.pdf").exists()
    assert migrate_data_dir(home) is False


def test_unreadable_files_are_left_alone(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "tasks.json").write_text("{not json")
    (data / "preferences.json").write_text(json.dumps(OLD_PREFERENCES))
    assert migrate_data_dir(data) is True
    assert (data / "tasks.json").read_text() == "{not json"
    assert "job_titles" in load(data, "preferences.json")


def test_store_migrates_on_start_and_the_api_serves_the_old_data(home):
    api = TestClient(create_app(home, TOKEN), base_url="http://localhost:3000")
    prefs = api.get("/api/preferences").json()
    assert prefs["job_titles"] == ["Desarrollador Backend"] and prefs["language"] == "es"
    assert [c["primary"] for c in api.get("/api/cvs").json()] == [True, False]
    assert api.get("/api/cvs/cv1/pdf").content == b"%PDF-1.7 cv1"
    assert api.get("/api/template").json()["name"] == "Diseño propio"
    assert api.get("/api/browser").json()["name"] == "Portátil de casa"
    assert api.get("/api/external-ai").json() == {
        "base_url": "https://api.example.com/v1", "model": "casa/m:free", "has_api_key": True,
    }
    assert [a["status"] for a in api.get("/api/applications").json()] == ["needs_attention", "needs_attention", "submitted"]
    assert len(api.get("/api/tasks").json()) == len(OLD_TASKS)
    assert [j["key"] for j in api.get("/api/results").json()["jobs"]] == ["1000010", "1000011"]
    assert api.get("/api/profile").json() == {"content": PROFILE}
    assert len(backups(home)) == 1
    # Opening it again does not migrate or back up again.
    TestClient(create_app(home, TOKEN), base_url="http://localhost:3000")
    assert len(backups(home)) == 1


def test_a_fresh_data_dir_needs_no_migration(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    api = TestClient(create_app(data, TOKEN), base_url="http://localhost:3000")
    assert api.get("/api/preferences").json()["language"] == "en"
    assert not backups(data)

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pypdfium2
import pytest
from fastapi.testclient import TestClient

from app.cv_pdf import crear_html, crear_pdf
from app.main import create_app
from pydantic import ValidationError

from app.models import CvGenerado, Oferta, Preferences, url_copiada, validar_ofertas

TOKEN = "t" * 64
AUTH = {"Authorization": f"Bearer {TOKEN}"}

PREFS = {
    "tipos_busqueda": ["ofertas"],
    "empresas": [],
    "portales": [{"nombre": "LinkedIn", "dominio": "linkedin.com"}],
    "puestos": ["Backend Developer"],
    "salario_minimo": 30000,
    "moneda": "EUR",
    "aceptar_salario_no_publicado": True,
    "ubicaciones": ["España"],
    "modalidades": ["remoto", "hibrido"],
    "tecnologias_preferidas": ["Python"],
    "tecnologias_excluidas": ["PHP"],
    "filtro_personalizado": "Excluir puestos de venta directa",
    "nivel_experiencia": ["junior"],
    "antiguedad_maxima_dias": 7,
    "compatibilidad_minima": 70,
    "maximo_resultados": 3,
    "proveedor_ia": "claude",
    "comparar_automaticamente": True,
    "modelos": {
        "claude": {"busqueda": "m-busqueda", "analisis": "m-analisis", "cv": "m-cv", "propuesta": "m-propuesta"},
        "codex": {"busqueda": "x-busqueda", "analisis": "x-analisis", "cv": ""},
        "api": {"busqueda": "", "analisis": "", "cv": ""},
    },
}


def oferta(numero: int, **cambios) -> dict:
    return {
        "id": f"linkedin-{numero}",
        "puesto": "Puesto de prueba",
        "empresa": "Empresa de prueba",
        "ubicacion": "Madrid, España",
        "modalidad": "remoto",
        "salario_minimo": None,
        "salario_maximo": None,
        "fecha_publicacion": None,
        "tecnologias": ["Python"],
        "compatibilidad": 80,
        "motivo_compatibilidad": "",
        "requisitos_faltantes": [],
        "url": f"https://es.linkedin.com/jobs/view/puesto-at-empresa-{numero}",
        "estado": "nueva",
    } | cambios


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "preferences.json").write_text(json.dumps(PREFS))
    return tmp_path


@pytest.fixture
def api(data: Path) -> TestClient:
    return TestClient(create_app(data, TOKEN), base_url="http://localhost:3000")


def iniciar(api: TestClient) -> str:
    assert api.post("/api/search").status_code == 202
    return api.post("/api/runner/claim", headers=AUTH).json()["trabajo"]["id"]


def finalizar(api: TestClient, run_id: str, error: str | None = None) -> dict:
    r = api.post("/api/runner/finish", headers=AUTH, json={"id": run_id, "error": error})
    assert r.status_code == 204
    return api.get("/api/search").json()["busqueda"]


# --- Preferencias y CV ---------------------------------------------------------


def test_guarda_preferencias_en_el_json(api, data):
    nuevas = PREFS | {"proveedor_ia": "codex", "salario_minimo": 45000}
    assert api.put("/api/preferences", json=nuevas).status_code == 200
    assert json.loads((data / "preferences.json").read_text()) == nuevas


@pytest.mark.parametrize(
    "cambio",
    [{"proveedor_ia": "bash"}, {"puestos": []}, {"compatibilidad_minima": 101}, {"comando": "ls"}, {"modelos": {"claude": {"cv": "--add-dir=/"}}}],
)
def test_rechaza_preferencias_invalidas(api, data, cambio):
    assert api.put("/api/preferences", json=PREFS | cambio).status_code == 422
    assert json.loads((data / "preferences.json").read_text()) == PREFS


def subir(api: TestClient, nombre: str = "Mi CV.pdf", contenido: bytes = b"%PDF-1.7"):
    return api.post("/api/cvs", content=contenido, headers={"X-Nombre": quote(nombre)})


def test_varios_cv(api, data):
    assert subir(api, contenido=b"hola").status_code == 415
    assert subir(api, contenido=b"%PDF-" + b"0" * (10 * 1024 * 1024)).status_code == 413
    assert api.get("/api/cvs").json() == []

    subir(api, "CV español.pdf", b"%PDF-1")
    segundo, primero = subir(api, "../../CV inglés.pdf", b"%PDF-2").json()
    assert (primero["nombre"], primero["principal"]) == ("CV español", True)
    assert (segundo["nombre"], segundo["principal"]) == ("CV inglés", False)
    r = api.get(f"/api/cvs/{segundo['id']}/pdf")
    assert (r.content, r.headers["content-type"]) == (b"%PDF-2", "application/pdf")

    cvs = api.put(f"/api/cvs/{segundo['id']}/principal").json()
    assert [c["principal"] for c in cvs] == [True, False]
    assert api.delete(f"/api/cvs/{segundo['id']}").json() == [primero]  # vuelve a ser el principal
    assert [f.stem for f in (data / "cvs").iterdir()] == [primero["id"]]
    assert api.delete("/api/cvs/no-existe").status_code == 409


def test_perfil(api, data):
    assert api.get("/api/profile").json() == {"contenido": ""}
    assert api.put("/api/profile", json={"contenido": "# Año 2020"}).json() == {"contenido": "# Año 2020"}
    assert (data / "profile.md").read_text() == "# Año 2020"
    assert api.put("/api/profile", json={"contenido": "x" * 200_001}).status_code == 422
    api.put("/api/profile", json={"contenido": " \n"})
    assert not (data / "profile.md").exists()


# --- Seguridad -----------------------------------------------------------------


def test_el_ejecutor_necesita_token(api):
    for cabeceras in ({}, {"Authorization": "Bearer otro"}, {"Authorization": "Bearer ñ".encode()}):
        assert api.post("/api/runner/claim", headers=cabeceras).status_code == 401


def test_rechaza_otros_origenes_y_hosts(api):
    assert api.post("/api/search", headers={"Origin": "https://malo.example"}).status_code == 403
    assert api.post("/api/search", headers={"Host": "malo.example"}).status_code == 400
    assert api.get("/api/search").json()["busqueda"] is None
    assert api.post("/api/search", headers={"Origin": "http://localhost:3000"}).status_code == 202


# --- Ciclo de vida ---------------------------------------------------------------


def test_flujo_completo(api, data):
    assert api.get("/api/search").json() == {"busqueda": None, "ejecutor_conectado": False}
    assert api.post("/api/search").json()["busqueda"]["estado"] == "pendiente"
    assert api.post("/api/search").status_code == 409

    reclamada = api.post("/api/runner/claim", headers=AUTH).json()["trabajo"]
    assert reclamada["proveedor"] == "claude"
    assert api.get("/api/search").json()["busqueda"]["estado"] == "buscando"

    evento = {"id": reclamada["id"], "lineas": ["[agente] FASE: FILTRANDO"], "filtrando": True}
    assert api.post("/api/runner/events", headers=AUTH, json=evento).status_code == 204
    estado = api.get("/api/search").json()
    assert estado["ejecutor_conectado"] is True
    assert estado["busqueda"]["estado"] == "filtrando"
    assert estado["busqueda"]["logs"] == ["[agente] FASE: FILTRANDO"]

    (data / "results.json").write_text(json.dumps([oferta(1000001)]))
    final = finalizar(api, reclamada["id"])
    assert (final["estado"], final["total"]) == ("completado", 1)
    assert [o["id"] for o in api.get("/api/results").json()["ofertas"]] == ["linkedin-1000001"]
    assert api.post("/api/runner/events", headers=AUTH, json=evento).status_code == 409


def test_error_conserva_resultados_anteriores(api, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001)]))
    final = finalizar(api, iniciar(api), "La CLI 'claude' no está instalada")
    assert final["estado"] == "error"
    assert final["error"] == "La CLI 'claude' no está instalada"
    assert len(api.get("/api/results").json()["ofertas"]) == 1


@pytest.mark.parametrize("contenido", [None, "{no es json", '{"ofertas": []}'])
def test_results_invalido_termina_en_error(api, data, contenido):
    if contenido is not None:
        (data / "results.json").write_text(contenido)
    final = finalizar(api, iniciar(api))
    assert final["estado"] == "error"
    assert "results.json" in final["error"]


def test_ejecutor_reiniciado_cierra_la_busqueda(api):
    iniciar(api)
    assert api.post("/api/runner/claim", headers=AUTH).json() == {"trabajo": None}
    assert api.get("/api/search").json()["busqueda"]["estado"] == "error"


# --- Validación y filtros --------------------------------------------------------


@pytest.mark.parametrize(
    "cambio",
    [
        {"url": "https://linkedin.com.malo.example/jobs/view/1000002"},
        {"url": "javascript:alert(1)"},
        {"url": "https://www.linkedin.com/jobs/devops-empleos"},
        {"compatibilidad": 69},
        {"compatibilidad": 120},
        {"modalidad": "presencial"},
        {"salario_minimo": 20000, "salario_maximo": 29000},
        {"salario_minimo": 50000, "salario_maximo": 40000},
        {"fecha_publicacion": str(date.today() - timedelta(days=8))},
        {"fecha_publicacion": "ayer"},
        {"tecnologias": ["php"]},
        {"empresa": ""},
        {"url": "https://www.linkedin.com/jobs/view/1000001"},  # misma oferta, otra URL
    ],
)
def test_descarta_ofertas(api, data, cambio):
    (data / "results.json").write_text(json.dumps([oferta(1000001), oferta(1000002, **cambio)]))
    final = finalizar(api, iniciar(api))
    assert (final["estado"], final["total"]) == ("completado", 1)
    assert any("Descartada" in linea for linea in final["logs"])
    assert [o["id"] for o in json.loads((data / "results.json").read_text())] == ["linkedin-1000001"]


@pytest.mark.parametrize(("modalidades", "total"), [(["remoto", "hibrido", "presencial"], 1), (["remoto"], 0)])
def test_modalidad_no_indicada(api, data, modalidades, total):
    api.put("/api/preferences", json=PREFS | {"modalidades": modalidades})
    (data / "results.json").write_text(json.dumps([oferta(1000001, modalidad=None)]))
    assert finalizar(api, iniciar(api))["total"] == total


def test_salario_en_monedas_de_importes_altos(api):
    prefs = PREFS | {"salario_minimo": 120_000_000, "moneda": "COP"}
    assert api.put("/api/preferences", json=prefs).status_code == 200


def test_salario_no_publicado_segun_preferencia(api, data):
    api.put("/api/preferences", json=PREFS | {"aceptar_salario_no_publicado": False})
    (data / "results.json").write_text(
        json.dumps([oferta(1000001), oferta(1000002, salario_maximo=35000)])
    )
    finalizar(api, iniciar(api))
    assert [o["id"] for o in api.get("/api/results").json()["ofertas"]] == ["linkedin-1000002"]


def test_ordena_limita_y_limpia_la_url(api, data):
    ofertas = [oferta(1000000 + i, compatibilidad=70 + i) for i in range(5)]
    ofertas[4]["url"] += "?trackingId=abc"
    (data / "results.json").write_text(json.dumps(ofertas))
    finalizar(api, iniciar(api))
    finales = api.get("/api/results").json()["ofertas"]
    assert [o["compatibilidad"] for o in finales] == [74, 73, 72]
    assert "?" not in finales[0]["url"]


# --- Candidaturas --------------------------------------------------------------


@pytest.fixture
def con_cv(api, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001), oferta(1000002)]))
    subir(api)
    return api


def pedir(api: TestClient, numero: int = 1000001):
    return api.post("/api/applications", json={"oferta_id": str(numero)})


def reclamar(api: TestClient):
    return api.post("/api/runner/claim", headers=AUTH).json()["trabajo"]


def terminar(api: TestClient, **cambios) -> dict:
    cuerpo = {"id": "1000001", "error": None} | cambios
    assert api.post("/api/runner/finish", headers=AUTH, json=cuerpo).status_code == 204
    return api.get("/api/applications").json()[0]


LISTA = {"estado": "lista", "resumen": "CV adjuntado", "pendientes": []}


def test_candidatura_completa(con_cv):
    assert pedir(con_cv).json()[0]["estado"] == "pendiente"
    assert pedir(con_cv).status_code == 409
    assert reclamar(con_cv) == {"tipo": "candidatura", "id": "1000001", "modelo": "m-propuesta"}
    evento = {"id": "1000001", "lineas": ["[chrome] navigate"]}
    assert con_cv.post("/api/runner/events", headers=AUTH, json=evento).status_code == 204
    # Mientras se prepara no se puede marcar como enviada.
    assert con_cv.patch("/api/applications/1000001", json={"estado": "enviada"}).status_code == 409

    lista = terminar(con_cv, resultado=LISTA)
    assert (lista["estado"], lista["resumen"], lista["logs"]) == (
        "lista", "CV adjuntado", ["[chrome] navigate"],
    )
    for estado in ("enviada", "entrevista", "oferta"):
        r = con_cv.patch("/api/applications/1000001", json={"estado": estado})
        assert r.json()[0]["estado"] == estado
    assert [h["estado"] for h in r.json()[0]["historial"]] == [
        "pendiente", "preparando", "lista", "enviada", "entrevista", "oferta",
    ]
    assert pedir(con_cv).status_code == 409  # ya enviada: no se repite


def test_candidatura_requisitos(api, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001)]))
    assert "CV" in pedir(api).json()["detail"]
    subir(api)
    assert pedir(api, 9999999).status_code == 409
    assert api.post("/api/applications", json={"oferta_id": "1; ls"}).status_code == 422
    assert api.patch("/api/applications/1000001", json={"estado": "lista"}).status_code == 422
    assert api.get("/api/applications").json() == []


def test_candidatura_con_error_se_puede_repetir(con_cv, data):
    pedir(con_cv)
    reclamar(con_cv)
    assert terminar(con_cv, error="Chrome no está conectado")["error"] == "Chrome no está conectado"
    (data / "results.json").write_text("[]")  # no depende de que siga en los resultados
    assert pedir(con_cv).json()[0]["error"] is None
    reclamar(con_cv)
    assert terminar(con_cv)["estado"] == "error"  # sin resultado no se da por lista


def test_candidatura_abandonada_y_orden(con_cv):
    pedir(con_cv, 1000001)
    pedir(con_cv, 1000002)
    con_cv.post("/api/search")
    assert reclamar(con_cv)["tipo"] == "busqueda"
    assert reclamar(con_cv)["tipo"] == "candidatura"  # el ejecutor abandonó la búsqueda
    reclamar(con_cv)
    estados = sorted(c["estado"] for c in con_cv.get("/api/applications").json())
    assert estados == ["error", "preparando"]


def test_candidatura_con_otro_cv(con_cv):
    otro = subir(con_cv, "Otro.pdf").json()[0]["id"]
    cuerpo = {"oferta_id": "1000001", "cv_id": otro}
    assert con_cv.post("/api/applications", json=cuerpo).json()[0]["cv"] == {"id": otro, "nombre": "Otro"}
    assert con_cv.delete(f"/api/cvs/{otro}").status_code == 409  # en uso
    reclamar(con_cv)
    terminar(con_cv, error="fallo")
    assert pedir(con_cv).json()[0]["cv"]["id"] == otro  # al repetir conserva el CV


# --- Tareas de IA ----------------------------------------------------------------

REQUISITO = {
    "requisito": "Kubernetes", "obligatorio": True, "estado": "falta",
    "detalle": "No consta", "impacto": "alto", "mejora": "Despliega un proyecto",
}
CV = {
    "idioma": "es", "nombre": "Ana Peña", "titular": "Desarrolladora <b>", "contacto": ["ana@example.com"],
    "resumen": "Resumen & más",
    "experiencia": [{"puesto": "Dev", "empresa": "ACME", "ubicacion": "Madrid", "periodo": "2020 a 2024", "logros": ["Migré la API"]}],
    "proyectos": [], "habilidades": [{"categoria": "Lenguajes", "elementos": ["Python"]}],
    "educacion": [], "certificaciones": [], "idiomas": ["Español"], "avisos": ["Falta el teléfono"],
}


def tarea(api: TestClient, **cuerpo):
    return api.post("/api/tasks", json=cuerpo)


def completar(api: TestClient, resultado: dict | None, error: str | None = None) -> dict:
    id_ = reclamar(api)["id"]
    evento = {"id": id_, "lineas": ["[inicio]"]}
    assert api.post("/api/runner/events", headers=AUTH, json=evento).status_code == 204
    cuerpo = {"id": id_, "error": error, "resultado": resultado}
    assert api.post("/api/runner/finish", headers=AUTH, json=cuerpo).status_code == 204
    return next(t for t in api.get("/api/tasks").json() if t["id"] == id_)


def test_analisis(con_cv):
    cv = con_cv.get("/api/cvs").json()[0]
    assert tarea(con_cv, tipo="analisis", oferta_id="1000001").json()[0]["estado"] == "pendiente"
    assert tarea(con_cv, tipo="analisis", oferta_id="1000001").status_code == 409
    final = completar(con_cv, {
        "oferta_completa": True, "resumen": "Encaja", "compatibilidad_perfil": None, "requisitos": [REQUISITO],
        "cvs": [{"cv_id": i, "compatibilidad": 60, "motivo": ""} for i in (cv["id"], "inventado")],
    })
    assert (final["estado"], final["logs"]) == ("completada", ["[inicio]"])
    assert [c["nombre"] for c in final["resultado"]["cvs"]] == ["Mi CV"]

    # Si la repetición falla, se conserva el análisis anterior.
    tarea(con_cv, tipo="analisis", oferta_id="1000001")
    final = completar(con_cv, {"resumen": "incompleto"})
    assert final["estado"] == "error" and "no válido" in final["error"]
    assert final["resultado"]["resumen"] == "Encaja"


def test_revision(con_cv):
    cv = con_cv.get("/api/cvs").json()[0]["id"]
    tarea(con_cv, tipo="revision", cv_id=cv)
    assert con_cv.delete(f"/api/cvs/{cv}").status_code == 409
    revision = {"resumen": "Bien", "cobertura": 70, "omisiones": [], "mejoras": [], "discrepancias": []}
    assert completar(con_cv, revision)["resultado"] == revision
    con_cv.delete(f"/api/cvs/{cv}")
    assert con_cv.get("/api/tasks").json() == []


def test_genera_un_cv(con_cv, data):
    assert "perfil" in tarea(con_cv, tipo="cv").json()["detail"]
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    tarea(con_cv, tipo="cv", oferta_id="1000001")
    final = completar(con_cv, CV)
    assert final["estado"] == "completada", final["error"]
    nuevo = con_cv.get("/api/cvs").json()[0]
    assert final["resultado"] == {"cv_id": nuevo["id"]}
    assert (nuevo["generado"], nuevo["principal"], nuevo["oferta"]) == (True, False, "1000001")
    assert (nuevo["archivo"], nuevo["avisos"]) == ("CV Ana Peña.pdf", ["Falta el teléfono"])
    assert con_cv.get(f"/api/cvs/{nuevo['id']}/pdf").content.startswith(b"%PDF-")


def test_el_texto_del_cv_no_se_interpreta_como_html():
    html = crear_html(CvGenerado.model_validate(CV))
    assert "Desarrolladora &lt;b&gt;" in html and "Resumen &amp; más" in html
    assert "Formación" not in html  # sin secciones vacías


def test_tareas_no_validas(api, con_cv):
    for cuerpo in ({"tipo": "bash"}, {"tipo": "analisis", "oferta_id": "../x"}):
        assert tarea(api, **cuerpo).status_code == 422
    for cuerpo in (
        {"tipo": "analisis"}, {"tipo": "analisis", "oferta_id": "9999999"}, {"tipo": "revision", "cv_id": "x"},
    ):
        assert tarea(api, **cuerpo).status_code == 409
    assert api.get("/api/tasks").json() == []


def test_tarea_abandonada(con_cv):
    tarea(con_cv, tipo="analisis", oferta_id="1000001")
    assert reclamar(con_cv)["tipo"] == "tarea"
    assert reclamar(con_cv) is None
    assert con_cv.get("/api/tasks").json()[0]["estado"] == "error"


@pytest.mark.parametrize(("activada", "esperadas"), [(True, ["1000001"]), (False, [])])
def test_compara_solas_las_buenas_ofertas(con_cv, data, activada, esperadas):
    con_cv.put("/api/preferences", json=PREFS | {"comparar_automaticamente": activada})
    run_id = iniciar(con_cv)
    (data / "results.json").write_text(
        json.dumps([oferta(1000001, compatibilidad=80), oferta(1000002, compatibilidad=79)])
    )
    finalizar(con_cv, run_id)
    assert [t["oferta_id"] for t in con_cv.get("/api/tasks").json()] == esperadas


# --- Entrevista ------------------------------------------------------------------


def test_entrevista(api, data):
    assert tarea(api, tipo="entrevista").status_code == 409  # sin documentos ni respuestas
    assert api.delete("/api/profile/interview").status_code == 409
    primera = {"pregunta": "¿Nombre?", "respuesta": "Ana"}
    segunda = {"pregunta": "¿Idiomas?", "respuesta": ""}
    assert tarea(api, tipo="entrevista", respuestas=[primera]).status_code == 202
    assert api.post("/api/profile/interview/save").status_code == 409  # en marcha

    # Si falla, se reintenta sin perder las respuestas.
    assert completar(api, None, "sin cuota")["respuestas"] == [primera]
    assert api.post("/api/profile/interview/save").status_code == 409  # sin borrador
    tarea(api, tipo="entrevista")
    ronda = {"perfil": "# Ana " + "x" * 5000, "preguntas": [{"pregunta": "¿Idiomas?", "ayuda": ""}]}
    final = completar(api, ronda)
    assert (final["resultado"], final["respuestas"]) == (ronda, [primera])

    tarea(api, tipo="entrevista", respuestas=[segunda])
    final = completar(api, {"perfil": "# Ana", "preguntas": []})
    assert final["respuestas"] == [primera, segunda]
    assert api.get("/api/profile").json() == {"contenido": ""}  # nada se guarda sin pedirlo

    (data / "profile.md").write_text("# Anterior")
    assert api.post("/api/profile/interview/save").json() == {"contenido": "# Ana"}
    assert (data / "profile.anterior.md").read_text() == "# Anterior"
    assert api.get("/api/tasks").json() == []


def test_descartar_la_entrevista_no_toca_el_perfil(api):
    api.put("/api/profile", json={"contenido": "# Mío"})
    tarea(api, tipo="entrevista")
    completar(api, {"perfil": "# Otro", "preguntas": []})
    assert api.delete("/api/profile/interview").json() == []
    assert api.get("/api/profile").json() == {"contenido": "# Mío"}


# --- Modelos -------------------------------------------------------------------


def test_modelos_recomendados_si_no_constan(api, data):
    (data / "preferences.json").write_text(json.dumps({k: v for k, v in PREFS.items() if k != "modelos"}))
    modelos = api.get("/api/preferences").json()["modelos"]
    assert modelos["claude"]["busqueda"] == "claude-sonnet-5-5"
    assert modelos["codex"]["cv"] == "gpt-6.3-astra"


@pytest.mark.parametrize(
    ("proveedor", "esperados"),
    [
        ("claude", ["m-busqueda", "m-propuesta", "m-analisis", "m-cv", "m-cv"]),
        ("codex", ["x-busqueda", "m-propuesta", "x-analisis", "", ""]),
    ],
)
def test_cada_trabajo_lleva_su_modelo(con_cv, proveedor, esperados):
    api = con_cv
    api.put("/api/preferences", json=PREFS | {"proveedor_ia": proveedor})
    api.put("/api/profile", json={"contenido": "# Perfil"})
    cv_id = api.get("/api/cvs").json()[0]["id"]
    numero = api.get("/api/results").json()["ofertas"][0]["url"].rsplit("-", 1)[-1].rsplit("/", 1)[-1]
    assert api.post("/api/search").status_code == 202
    assert api.post("/api/applications", json={"oferta_id": numero}).status_code == 202
    for tarea in (
        {"tipo": "analisis", "oferta_id": numero},
        {"tipo": "revision", "cv_id": cv_id},
        {"tipo": "cv"},
    ):
        assert api.post("/api/tasks", json=tarea).status_code == 202
    trabajos = [api.post("/api/runner/claim", headers=AUTH).json()["trabajo"] for _ in esperados]
    assert [t["modelo"] for t in trabajos] == esperados


# --- Varias candidaturas y plantilla ---------------------------------------------


def test_varias_candidaturas_a_la_vez(con_cv, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001), oferta(1000002), oferta(1000003)]))

    def lote(*numeros):
        cuerpo = {"candidaturas": [{"oferta_id": str(n)} for n in numeros]}
        return con_cv.post("/api/applications/batch", json=cuerpo)

    assert lote().status_code == 422
    assert lote(1000001, 9999999).status_code == 409
    assert con_cv.get("/api/applications").json() == []  # o todas o ninguna
    assert [c["id"] for c in lote(1000001, 1000002, 1000003).json()] == ["1000001", "1000002", "1000003"]
    assert lote(1000001).status_code == 409

    assert len(con_cv.delete("/api/applications/1000002").json()) == 2
    assert con_cv.delete("/api/applications/1000002").status_code == 409
    en_marcha = reclamar(con_cv)["id"]
    assert con_cv.delete(f"/api/applications/{en_marcha}").status_code == 409


def test_quitar_de_la_cola_una_repeticion_la_deja_como_estaba(con_cv):
    pedir(con_cv)
    reclamar(con_cv)
    terminar(con_cv, error="Chrome no está conectado")
    pedir(con_cv)
    assert con_cv.delete("/api/applications/1000001").json()[0]["estado"] == "error"


def test_plantilla(api, data):
    def subir_plantilla(contenido=b"%PDF-1.7"):
        return api.put("/api/template", content=contenido, headers={"X-Nombre": quote("Diseño.pdf")})

    assert api.get("/api/template").json() is None
    assert api.get("/api/template/pdf").status_code == 409
    assert subir_plantilla(b"hola").status_code == 415
    assert subir_plantilla().json()["nombre"] == "Diseño"
    assert api.get("/api/template/pdf").content == b"%PDF-1.7"
    assert api.get("/api/cvs").json() == []  # no es un CV con el que aplicar
    api.delete("/api/template")
    assert api.get("/api/template").json() is None and not (data / "plantilla.pdf").exists()


def test_el_diseno_se_aplica_sin_perder_secciones():
    diseno = {
        "secciones": [
            {"clave": "idiomas", "titulo": "<Lenguas>", "columna": "lateral"},
            {"clave": "resumen", "titulo": "", "columna": "principal"},
        ],
        "lado_lateral": "derecha", "fuente": "serif", "color_principal": "#ffff00",
        "fondo_cabecera": "red; } body { display: none", "fondo_lateral": "#102030",
        "cabecera_centrada": True, "titulos_mayusculas": True, "titulos_subrayados": False,
    }
    html = crear_html(CvGenerado.model_validate(CV | {"diseno": diseno}))
    assert "<aside><h2>&lt;Lenguas&gt;</h2>" in html
    assert "display: none" not in html  # un color no válido se ignora
    assert "h2, .titular { color: #1d2126; }" in html  # el amarillo no se lee sobre blanco
    assert html.index("Perfil</h2>") < html.index("Experiencia</h2>") < html.index("Conocimientos</h2>")


# --- Portales --------------------------------------------------------------------


def test_portales(api, data):
    def guardar(*dominios):
        portales = [{"nombre": "X", "dominio": d} for d in dominios]
        return api.put("/api/preferences/portales", json={"portales": portales})

    antiguas = {k: v for k, v in PREFS.items() if k != "portales"}
    (data / "preferences.json").write_text(json.dumps(antiguas))
    assert api.get("/api/preferences").json()["portales"] == PREFS["portales"]  # por defecto

    r = guardar("linkedin.com", "https://www.InfoJobs.net/ofertas?x=1")
    assert [p["dominio"] for p in r.json()["portales"]] == ["linkedin.com", "infojobs.net"]
    assert r.json()["puestos"] == PREFS["puestos"]
    for malos in ([], ["a.com", "a.com"], ["localhost"], ["127.0.0.1"], ["x.local"], ["a.com),Bash(*"], ["com"]):
        assert guardar(*malos).status_code == 422, malos


def test_ofertas_de_otros_portales(api, data):
    infojobs = {"nombre": "InfoJobs", "dominio": "infojobs.net"}
    api.put("/api/preferences", json=PREFS | {"portales": [*PREFS["portales"], infojobs]})

    def otra(n, url):
        return oferta(1000000 + n, id=f"otro-{n}", url=url)

    (data / "results.json").write_text(json.dumps([
        oferta(1000001),
        otra(2, "https://www.infojobs.net/madrid/kam/of-i1?utm_source=x&id=7"),
        otra(3, "https://infojobs.net/madrid/kam/of-i1?id=7"),  # la misma
        otra(4, "https://www.infojobs.net/"),
        otra(5, "https://infojobs.net.malo.example/of-i2"),
        otra(6, "https://otro.com/of-i3"),
    ]))
    assert finalizar(api, iniciar(api))["total"] == 2
    primera, segunda = api.get("/api/results").json()["ofertas"]
    assert (primera["clave"], primera["portal"]) == ("1000001", "LinkedIn")
    assert (segunda["portal"], segunda["url"]) == ("InfoJobs", "https://www.infojobs.net/madrid/kam/of-i1?id=7")

    # Al quitar el portal, sus ofertas ya encontradas se conservan y se puede aplicar.
    api.put("/api/preferences/portales", json={"portales": PREFS["portales"]})
    subir(api)
    r = api.post("/api/applications", json={"oferta_id": segunda["clave"]})
    assert (r.status_code, r.json()[0]["oferta"]["portal"]) == (202, "InfoJobs")


def test_recomendar_portales(api):
    assert tarea(api, tipo="portales").status_code == 202
    bueno = {"nombre": "InfoJobs", "dominio": "www.infojobs.net", "pais": "España", "especializado": False,
             "motivo": "", "acceso": "limitado"}
    final = completar(api, {"resumen": "Dos", "portales": [bueno, bueno, bueno | {"dominio": "no vale"}]})
    assert final["estado"] == "completada", final["error"]
    assert [p["dominio"] for p in final["resultado"]["portales"]] == ["infojobs.net"]
    assert final["resultado"]["busca"] == {"puestos": PREFS["puestos"], "ubicaciones": PREFS["ubicaciones"]}


# --- Un CV para cada oferta, con aprobación o sin ella ------------------------------


def en_lote(api, *numeros, **opciones):
    cuerpo = {"candidaturas": [{"oferta_id": str(n)} for n in numeros], "crear_cv": True} | opciones
    return api.post("/api/applications/batch", json=cuerpo)


def estados(api) -> dict:
    return {c["id"]: c["estado"] for c in api.get("/api/applications").json()}


def test_un_cv_por_oferta_con_aprobacion(con_cv, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001), oferta(1000002)]))
    assert "perfil" in en_lote(con_cv, 1000001).json()["detail"]
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    assert en_lote(con_cv, 1000001, 1000002).status_code == 202
    assert estados(con_cv) == {"1000001": "creando_cv", "1000002": "creando_cv"}
    assert con_cv.patch("/api/applications/1000001", json={"estado": "enviada"}).status_code == 409

    completar(con_cv, CV)
    assert completar(con_cv, None, "sin cuota")["estado"] == "error"
    assert estados(con_cv) == {"1000001": "por_aprobar", "1000002": "error"}
    assert "sin cuota" in con_cv.get("/api/applications").json()[1]["error"]
    assert reclamar(con_cv) is None  # no avanza sin aprobación
    nuevo = con_cv.get("/api/applications").json()[0]["cv"]["id"]
    assert con_cv.delete(f"/api/cvs/{nuevo}").status_code == 409

    cuerpo = {"candidaturas": [{"oferta_id": "1000001"}]}
    assert con_cv.post("/api/applications/approve", json=cuerpo).json()[0]["estado"] == "pendiente"
    assert con_cv.post("/api/applications/approve", json=cuerpo).status_code == 409
    assert reclamar(con_cv)["id"] == "1000001"


def test_un_cv_por_oferta_sin_aprobacion(con_cv):
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    en_lote(con_cv, 1000001, aprobar=False)
    completar(con_cv, CV)
    assert estados(con_cv) == {"1000001": "pendiente"}
    con_cv.delete("/api/applications/1000001")
    # El CV ya existe: se aprovecha.
    assert en_lote(con_cv, 1000001).json()[0]["estado"] == "por_aprobar"
    con_cv.delete("/api/applications/1000001")
    assert estados(con_cv) == {}


def test_descartar_mientras_se_crea_el_cv(con_cv):
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    en_lote(con_cv, 1000001)
    assert con_cv.delete("/api/applications/1000001").json() == []
    assert con_cv.get("/api/tasks").json() == []
    en_lote(con_cv, 1000001)
    reclamar(con_cv)
    assert reclamar(con_cv) is None  # el ejecutor se reinició
    assert estados(con_cv) == {"1000001": "error"}


# --- Publicaciones del muro de LinkedIn ----------------------------------------------


def publicacion(dias: int = 1, formato="posts/ana_buscamos-kam-activity-{}-WgNJ", **cambios) -> dict:
    momento = datetime.now(timezone.utc) - timedelta(days=dias)
    numero = int(momento.timestamp() * 1000) << 22
    url = "https://es.linkedin.com/" + formato.format(numero)
    return oferta(1, id=f"linkedin-{numero}", url=url, como_aplicar="Correo a rrhh@empresa.cl") | cambios


@pytest.mark.parametrize(
    "formato",
    [
        "posts/ana_buscamos-kam-activity-{}-WgNJ",
        "posts/alvi%C3%B1a_kam-ugcPost-{}-a_B?utm_source=x",
        "feed/update/urn:li:activity:{}/",
        "feed/update/urn%3Ali%3Ashare%3A{}",
    ],
)
def test_publicacion(formato):
    o = Oferta.model_validate(publicacion(3, formato, fecha_publicacion="2020-01-01"))
    assert (o.tipo, o.portal, o.clave) == ("publicacion", "LinkedIn", o.id.removeprefix("linkedin-"))
    # La fecha sale del número, no de lo que diga la IA.
    assert o.fecha_publicacion == (datetime.now(timezone.utc) - timedelta(days=3)).date()
    assert "?" not in o.url


@pytest.mark.parametrize("ruta", ["company/rappi", "in/ana", "posts/ana", "posts/x-activity-123-a", "feed/"])
def test_enlace_que_no_es_una_publicacion(ruta):
    with pytest.raises(ValidationError):
        Oferta.model_validate(oferta(1, url=f"https://www.linkedin.com/{ruta}"))


@pytest.mark.parametrize(
    ("tipos", "portal", "aceptadas"),
    [
        (["ofertas"], "linkedin.com", ["oferta"]),
        (["publicaciones"], "linkedin.com", ["publicacion"]),
        (["ofertas", "publicaciones"], "linkedin.com", ["oferta", "publicacion"]),
        (["ofertas", "publicaciones"], "infojobs.net", ["publicacion"]),
    ],
)
def test_tipos_de_busqueda(tipos, portal, aceptadas):
    prefs = Preferences.model_validate(
        PREFS | {"tipos_busqueda": tipos, "portales": [{"nombre": "X", "dominio": portal}]}
    )
    validas, _ = validar_ofertas([oferta(1000001), publicacion(), publicacion(30)], prefs)
    assert sorted(o.tipo for o in validas) == sorted(aceptadas)


def test_tipos_de_busqueda_no_validos(api):
    for tipos in ([], ["feed"]):
        assert api.put("/api/preferences", json=PREFS | {"tipos_busqueda": tipos}).status_code == 422


def test_aplicar_a_una_publicacion_no_usa_chrome(con_cv, data):
    post = publicacion()
    (data / "results.json").write_text(json.dumps([post]))
    clave = post["id"].removeprefix("linkedin-")
    con_cv.post("/api/applications/batch", json={"candidaturas": [{"oferta_id": clave}]})
    [candidatura] = con_cv.get("/api/applications").json()
    assert (candidatura["estado"], candidatura["pendientes"]) == ("lista", ["Correo a rrhh@empresa.cl"])
    assert reclamar(con_cv) is None

    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    assert en_lote(con_cv, clave).json()[0]["estado"] == "creando_cv"
    completar(con_cv, CV)
    assert estados(con_cv) == {clave: "por_aprobar"}
    cuerpo = {"candidaturas": [{"oferta_id": clave}]}
    assert con_cv.post("/api/applications/approve", json=cuerpo).json()[0]["estado"] == "lista"
    assert con_cv.patch(f"/api/applications/{clave}", json={"estado": "enviada"}).status_code == 200


# --- Empresas de interés ---------------------------------------------------------------


def test_empresas(api):
    lista = [{"nombre": "CCU", "web": "https://www.ccu.cl/empleo"}, {"nombre": "Rappi"}]
    r = api.put("/api/preferences/empresas", json={"empresas": lista})
    assert r.json()["empresas"] == [{"nombre": "CCU", "web": "ccu.cl"}, {"nombre": "Rappi", "web": None}]
    # Formato anterior: solo el nombre.
    assert api.put("/api/preferences", json=PREFS | {"empresas": ["CCU"]}).json()["empresas"][0]["web"] is None
    for mala in ([{"nombre": "A"}, {"nombre": "a"}], [{"nombre": "A", "web": "localhost"}], [{"nombre": ""}]):
        assert api.put("/api/preferences/empresas", json={"empresas": mala}).status_code == 422


def test_ofertas_en_la_web_de_una_empresa():
    prefs = Preferences.model_validate(PREFS | {"empresas": [{"nombre": "CCU", "web": "ccu.cl"}]})
    ofertas = [oferta(n, id=str(n), url=f"https://{h}/puesto/{n}") for n, h in enumerate(("empleo.ccu.cl", "otra.cl"))]
    validas, descartes = validar_ofertas(ofertas, prefs)
    assert [o.portal for o in validas] == ["CCU"] and len(descartes) == 1


def test_recomendar_empresas(api):
    tarea(api, tipo="empresas")
    base = {"sector": "Bebidas", "pais": "Chile", "motivo": "", "vacantes_confirmadas": True}
    webs = {"CCU": "https://ccu.cl/x", "ccu": None, "Rappi": "no vale", "Otra": "cl.linkedin.com"}
    resultado = completar(api, {"resumen": "", "empresas": [base | {"nombre": n, "web": w} for n, w in webs.items()]})
    assert {e["nombre"]: e["web"] for e in resultado["resultado"]["empresas"]} == {"CCU": "ccu.cl", "Rappi": None, "Otra": None}
    assert resultado["resultado"]["busca"]["puestos"] == PREFS["puestos"]


# --- Evaluar una oferta por su enlace --------------------------------------------------

EVALUACION = {
    "error": None,
    "oferta": {
        "puesto": "KAM", "empresa": "", "ubicacion": "Santiago", "modalidad": None, "salario_minimo": None,
        "salario_maximo": None, "fecha_publicacion": None, "tecnologias": ["x" * 150], "como_aplicar": "",
        "activa": False,
    },
    "analisis": {
        "oferta_completa": True, "resumen": "Encaja", "compatibilidad_perfil": 73, "requisitos": [REQUISITO], "cvs": [],
    },
}  # fmt: skip


@pytest.mark.parametrize(
    ("enlace", "esperado"),
    [
        ("linkedin.com/jobs/collections/recommended/?currentJobId=4502742615&x=1", "https://www.linkedin.com/jobs/view/4502742615/"),
        ("http://www.infojobs.net/oferta/1?utm_source=a&id=2", "https://www.infojobs.net/oferta/1?id=2"),
        (" https://cl.linkedin.com/jobs/view/kam-at-x-4502742615?trk=a ", "https://cl.linkedin.com/jobs/view/kam-at-x-4502742615"),
    ],
)
def test_enlace_copiado(enlace, esperado):
    assert url_copiada(enlace) == esperado


def test_evaluar_oferta(con_cv):
    url = "https://www.empresa.cl/empleo/7"
    tarea(con_cv, tipo="evaluacion", url=url, texto=" TEXTO ")
    assert tarea(con_cv, tipo="evaluacion", url=url).status_code == 409
    final = completar(con_cv, EVALUACION)
    assert final["resultado"]["activa"] is False and "analisis" not in final["resultado"]
    evaluada, clave = final["resultado"]["oferta"], final["oferta_id"]
    assert (evaluada["clave"], evaluada["compatibilidad"], evaluada["empresa"]) == (clave, 73, "Empresa no indicada")
    analisis = next(t for t in con_cv.get("/api/tasks").json() if t["tipo"] == "analisis")
    assert (analisis["oferta_id"], analisis["resultado"]["resumen"]) == (clave, "Encaja")

    # Sirve para lo mismo que una oferta de la búsqueda.
    assert tarea(con_cv, tipo="analisis", oferta_id=clave).status_code == 202
    assert con_cv.post("/api/applications", json={"oferta_id": clave}).json()[0]["oferta"]["puesto"] == "KAM"
    assert [t["tipo"] for t in con_cv.delete(f"/api/evaluations/{clave}").json()] == ["analisis"]
    assert con_cv.delete(f"/api/evaluations/{clave}").status_code == 409


def test_evaluacion_no_valida(api):
    for url in (None, "https://127.0.0.1/x", "https://www.linkedin.com/company/ccu", "file:///etc/passwd", "hola"):
        assert tarea(api, tipo="evaluacion", url=url).status_code in (409, 422)
    assert tarea(api, tipo="evaluacion", url="https://a.cl/1").status_code == 409  # sin CV ni perfil


# --- Las ofertas con propuesta no vuelven a aparecer ------------------------------------


def test_las_ofertas_con_propuesta_se_ocultan(con_cv, data):
    ofertas = [oferta(1000001), oferta(1000002, ubicacion="Sevilla")]  # misma empresa y puesto
    (data / "results.json").write_text(json.dumps(ofertas))
    pedir(con_cv)
    r = con_cv.get("/api/results").json()
    assert ([o["clave"] for o in r["ofertas"]], r["aplicadas"]) == (["1000002"], 1)
    con_cv.delete("/api/applications/1000001")
    assert con_cv.get("/api/results").json()["aplicadas"] == 0


def test_la_busqueda_descarta_las_ya_aplicadas(con_cv, data):
    (data / "results.json").write_text(json.dumps([oferta(1000001, puesto="Gestión de KAM", empresa="Ñandú S.A.")]))
    pedir(con_cv)
    reclamar(con_cv)
    terminar(con_cv, resultado=LISTA)
    con_cv.patch("/api/applications/1000001", json={"estado": "rechazada"})
    run = iniciar(con_cv)
    (data / "results.json").write_text(json.dumps([
        oferta(1000001),
        oferta(1000003, puesto="GESTION de kam", empresa="Ñandú SA"),  # la misma, con otro enlace
        oferta(1, puesto="Gestión de KAM", empresa="Ñandú S.A.", ubicacion="Z", url="https://otro.cl/kam", id="o"),
        oferta(1000004, puesto="Gestión de KAM", empresa="Otra"),
    ]))  # fmt: skip
    estado = finalizar(con_cv, run)
    assert estado["total"] == 1 and sum("ya tiene una propuesta" in x for x in estado["logs"]) >= 2
    assert [o["clave"] for o in con_cv.get("/api/results").json()["ofertas"]] == ["1000004"]


def test_dos_empresas_confidenciales_no_son_la_misma(con_cv, data):
    (data / "results.json").write_text(json.dumps([oferta(n, empresa="Confidencial") for n in (1000001, 1000002)]))
    pedir(con_cv)
    assert con_cv.get("/api/results").json()["aplicadas"] == 1


# --- Perfil a partir de un CV ----------------------------------------------------------


def test_perfil_desde_un_cv(con_cv, data):
    cv = con_cv.get("/api/cvs").json()[0]["id"]
    con_cv.put("/api/profile", json={"contenido": "# Anterior"})
    tarea(con_cv, tipo="perfil", cv_id=cv)
    assert tarea(con_cv, tipo="perfil", cv_id=cv).status_code == 409
    assert con_cv.post("/api/profile/draft/save").status_code == 409  # aún no ha terminado
    completar(con_cv, {"perfil": "# Nuevo", "avisos": ["Falta una fecha."]})
    assert con_cv.get("/api/profile").json()["contenido"] == "# Anterior"  # hasta que se revise
    assert con_cv.post("/api/profile/draft/save").json()["contenido"] == "# Nuevo"
    assert (data / "profile.anterior.md").read_text() == "# Anterior"
    assert con_cv.get("/api/tasks").json() == []


def test_descartar_el_perfil_de_un_cv(con_cv):
    cv = con_cv.get("/api/cvs").json()[0]["id"]
    for _ in range(2):  # el segundo borrador sustituye al primero
        tarea(con_cv, tipo="perfil", cv_id=cv)
        completar(con_cv, {"perfil": "# Nuevo", "avisos": []})
    assert len(con_cv.get("/api/tasks").json()) == 1
    assert con_cv.delete("/api/profile/draft").json() == []
    assert con_cv.get("/api/profile").json()["contenido"] == ""
    assert tarea(con_cv, tipo="perfil", cv_id="0" * 32).status_code == 409


def test_los_metadatos_del_pdf_solo_llevan_el_titulo():
    with pypdfium2.PdfDocument(crear_pdf(CvGenerado.model_validate(CV))) as pdf:
        assert {k: v for k, v in pdf.get_metadata_dict().items() if v} == {"Title": "CV Ana Peña"}


# --- Maximizar la compatibilidad ---------------------------------------------------------


def mejora(*ids: str, **cambios) -> dict:
    ofertas = [{"oferta_id": i, "compatibilidad": 60, "motivo": "", "pendientes": []} for i in ids]
    return {"perfil": "# Ana, mejorada", "cambios": ["Negociación"], "preguntas": [], "ofertas": ofertas} | cambios


def analisis(compatibilidad: int) -> dict:
    return {
        "oferta_completa": True, "resumen": "", "compatibilidad_perfil": compatibilidad, "requisitos": [REQUISITO], "cvs": [],
    }  # fmt: skip


def empezar_mejora(api, *ids: str, **opciones):
    return api.post("/api/improvements", json={"ofertas": ids, **opciones})


@pytest.fixture
def con_perfil(con_cv):
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    return con_cv


def test_mejorar_la_compatibilidad(con_perfil, data):
    assert tarea(con_perfil, tipo="mejora").status_code == 409  # no se empieza así
    assert empezar_mejora(con_perfil, "1000001").status_code == 202
    assert empezar_mejora(con_perfil, "1000002").status_code == 409  # de una en una
    completar(con_perfil, analisis(62))  # antes se analiza la oferta
    pregunta = {"pregunta": "¿Has negociado?", "ayuda": ""}
    ronda = completar(con_perfil, mejora("1000001", preguntas=[pregunta]))
    assert ronda["tipo"] == "mejora" and ronda["resultado"]["ofertas"][0]["inicial"] == 62

    respuestas = [{"pregunta": "¿Has negociado?", "respuesta": "Sí"}]
    assert tarea(con_perfil, tipo="mejora", respuestas=respuestas).status_code == 202
    assert con_perfil.post("/api/improvements/save", json={"ofertas": []}).status_code == 409
    final = mejora("1000001")
    final["ofertas"][0]["compatibilidad"] = 81
    ronda = completar(con_perfil, final)
    assert ronda["respuestas"] == respuestas
    assert [(o["inicial"], o["compatibilidad"]) for o in ronda["resultado"]["ofertas"]] == [(62, 81)]
    assert con_perfil.get("/api/profile").json()["contenido"] == "# Ana"  # hasta que se guarde

    (data / "results.json").write_text("[]")  # una búsqueda posterior no impide terminar
    assert con_perfil.post("/api/improvements/save", json={"ofertas": ["1000009"]}).status_code == 409
    fin = con_perfil.post("/api/improvements/save", json={"ofertas": ["1000001"]}).json()
    assert fin["perfil"] == "# Ana, mejorada" and fin["propuestas"] == []
    assert [(t["tipo"], t["oferta_id"]) for t in fin["tareas"]] == [("analisis", "1000001"), ("cv", "1000001")]
    assert (data / "profile.anterior.md").read_text() == "# Ana"


def test_mejorar_y_aplicar_en_lote(con_perfil):
    # Una de las ofertas ya tenía un CV, hecho con el perfil anterior.
    tarea(con_perfil, tipo="cv", oferta_id="1000001")
    anterior = completar(con_perfil, CV)["resultado"]["cv_id"]
    empezar_mejora(con_perfil, "1000001", "1000002", "1000001", aplicar=True, aprobar=True)
    completar(con_perfil, analisis(50))
    completar(con_perfil, None, error="No se pudo leer")  # el análisis puede fallar
    ronda = completar(con_perfil, mejora("1000002", "1000001"))
    assert [(o["oferta_id"], o["inicial"]) for o in ronda["resultado"]["ofertas"]] == [("1000001", 50), ("1000002", 60)]
    fin = con_perfil.post("/api/improvements/save", json={"ofertas": ["1000001", "1000002"]}).json()
    assert [(p["id"], p["estado"]) for p in fin["propuestas"]] == [("1000001", "creando_cv"), ("1000002", "creando_cv")]
    nuevo = completar(con_perfil, CV)["resultado"]["cv_id"]
    propuesta = con_perfil.get("/api/applications").json()[0]
    assert propuesta["estado"] == "por_aprobar" and propuesta["cv"]["id"] == nuevo != anterior


def test_mejora_incompleta_y_descartada(con_perfil):
    assert con_perfil.delete("/api/improvements").status_code == 409
    empezar_mejora(con_perfil, "1000001", "1000002")
    completar(con_perfil, analisis(50))
    completar(con_perfil, analisis(50))
    ronda = completar(con_perfil, mejora("1000001"))
    assert ronda["estado"] == "error" and "todas las ofertas" in ronda["error"]
    assert "mejora" not in [t["tipo"] for t in con_perfil.delete("/api/improvements").json()]
    assert con_perfil.get("/api/profile").json()["contenido"] == "# Ana"


def test_mejorar_requiere_perfil_y_ofertas(con_cv):
    assert empezar_mejora(con_cv, "1000001").status_code == 409
    assert con_cv.get("/api/tasks").json() == []
    con_cv.put("/api/profile", json={"contenido": "# Ana"})
    assert empezar_mejora(con_cv, "1000001", "7654321").status_code == 409  # no existe
    assert empezar_mejora(con_cv).status_code == 422
    assert con_cv.get("/api/tasks").json() == []


def test_primer_arranque_sin_preferencias(tmp_path):
    api = TestClient(create_app(tmp_path, TOKEN), base_url="http://localhost:3000")
    iniciales = api.get("/api/preferences").json()
    assert iniciales["puestos"] == [] and iniciales["ubicaciones"] == []
    for ruta, datos in (("search", None), ("tasks", {"tipo": "portales"}), ("tasks", {"tipo": "empresas"})):
        r = api.post(f"/api/{ruta}", json=datos)
        assert r.status_code == 409 and "al menos un puesto" in r.json()["detail"]
    assert api.put("/api/preferences/portales", json={"portales": iniciales["portales"]}).status_code == 200
    assert api.put("/api/preferences", json=iniciales).status_code == 422
    assert api.put("/api/preferences", json=iniciales | {"puestos": ["Analista"], "ubicaciones": ["Chile"]}).status_code == 200
    assert api.post("/api/search").status_code == 202


def test_la_web_se_sirve_con_las_cabeceras_de_nginx(tmp_path):
    from app.web import CABECERAS, servir_web

    nginx = (Path(__file__).parents[2] / "frontend/nginx.conf").read_text("utf-8")
    assert all(valor in nginx for valor in CABECERAS.values())
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>hola</p>", "utf-8")
    (web / "a.js").write_text("1", "utf-8")
    (tmp_path / "data").mkdir()
    app = create_app(tmp_path / "data", TOKEN, 4321)
    servir_web(app, web)
    api = TestClient(app, base_url="http://localhost:4321")
    inicio = api.get("/")
    assert "hola" in inicio.text and inicio.headers["cache-control"] == "no-cache"
    assert api.get("/a.js").headers["content-type"].startswith("text/javascript")
    for respuesta in (inicio, api.get("/api/health")):
        assert CABECERAS.items() <= {c: respuesta.headers.get(c) for c in CABECERAS}.items()
    assert api.get("/../data/preferences.json").status_code == 404
    assert api.get("/api/health", headers={"Origin": "http://localhost:3000"}).status_code == 403
    assert api.get("/api/health", headers={"Origin": "http://localhost:4321"}).status_code == 200
    assert api.get("/", headers={"Host": "otra.web"}).status_code == 400
    propia = {"Host": "jobhunter.localhost:4321", "Origin": "http://jobhunter.localhost:4321"}
    assert api.get("/api/health", headers=propia).status_code == 200
    for ajena in ("http://otra.localhost:4321", "http://jobhunter.localhost:3000", "http://jobhunter.localhost.web:4321"):
        assert api.get("/api/health", headers={"Origin": ajena}).status_code == 403
    assert api.get("/api/health", headers={"Host": "otra.localhost:4321"}).status_code == 400


def test_las_letras_del_cv_van_con_la_aplicacion():
    pdf = pypdfium2.PdfDocument(crear_pdf(CvGenerado.model_validate(CV)))
    objetos = [o for o in pdf[0].get_objects() if isinstance(o, pypdfium2.PdfTextObj)]
    assert {o.get_font().get_family_name() for o in objetos} == {"Lato"}


def test_chrome_elegido(api, data):
    assert api.get("/api/browser").json() is None
    (data / "navegador.json").write_text('{"id": "abcdefgh", "nombre": "Portátil"}', "utf-8")
    assert api.get("/api/browser").json()["nombre"] == "Portátil"
    assert api.delete("/api/browser").status_code == 200
    assert api.get("/api/browser").json() is None


def test_comprobaciones_de_la_instalacion(api):
    agente = {"version": "2.1", "sesion": True, "problema": None}
    datos = {"sistema": "windows", "agentes": {"claude": agente, "codex": agente | {"version": None, "sesion": False}}}
    for tipo, resultado in (("diagnostico", datos), ("chrome", {"nombre": "Portátil"})):
        assert api.post("/api/tasks", json={"tipo": tipo}).status_code == 202
        trabajo = api.post("/api/runner/claim", headers=AUTH).json()["trabajo"]
        if tipo == "chrome":
            assert trabajo["proveedor"] == "claude" and trabajo["modelo"] == "m-busqueda"
        api.post("/api/runner/finish", headers=AUTH, json={"id": trabajo["id"], "resultado": resultado})
        tarea = next(t for t in api.get("/api/tasks").json() if t["tipo"] == tipo)
        assert tarea["estado"] == "completada" and tarea["resultado"] == resultado


def test_importar_desde_la_web(tmp_path, api):
    assert api.get("/api/installation").json() == {"importar": False}
    assert api.post("/api/installation/import", json={"carpeta": "/x"}).status_code == 404

    llamadas = []
    datos = tmp_path / "nueva"
    datos.mkdir()
    nueva = TestClient(create_app(datos, TOKEN, importar=llamadas.append), base_url="http://localhost:3000")
    assert nueva.get("/api/installation").json() == {"importar": True}
    nueva.post("/api/tasks", json={"tipo": "diagnostico"})
    assert nueva.post("/api/installation/import", json={"carpeta": "/x"}).status_code == 409 and not llamadas
    trabajo = nueva.post("/api/runner/claim", headers=AUTH).json()["trabajo"]
    nueva.post("/api/runner/finish", headers=AUTH, json={"id": trabajo["id"], "error": "x"})
    assert nueva.post("/api/installation/import", json={"carpeta": " /x "}).status_code == 204
    assert llamadas == [Path("/x")]


def test_ia_externa(api, data):
    ruta = "/api/external-ai"
    assert api.get(ruta).json() is None
    conexion = {"direccion": "https://api.ejemplo.com/v1/chat/completions/", "modelo": "casa/m:free", "clave": "secreta"}
    publica = {"direccion": "https://api.ejemplo.com/v1", "modelo": "casa/m:free", "con_clave": True}
    assert api.put(ruta, json=conexion).json() == publica == api.get(ruta).json()
    archivo = data / "ia-externa.json"
    if os.name == "posix":
        assert archivo.stat().st_mode & 0o077 == 0
    # Sin clave nueva se conserva, salvo si cambia el servicio.
    assert api.put(ruta, json=conexion | {"modelo": "otro", "clave": None}).json()["con_clave"]
    assert json.loads(archivo.read_text())["clave"] == "secreta"
    assert not api.put(ruta, json=conexion | {"direccion": "https://otro.com", "clave": None}).json()["con_clave"]
    assert "secreta" not in archivo.read_text()

    assert api.put(ruta, json=conexion | {"direccion": "http://localhost:11434/v1"}).status_code == 200
    for direccion in ("http://ejemplo.com/v1", "file:///etc", "https://a:b@ejemplo.com", "ejemplo.com", "https://x.com/?a=1"):
        assert api.put(ruta, json=conexion | {"direccion": direccion}).status_code == 422
    for cambio in ({"modelo": ""}, {"modelo": "--x"}, {"clave": "a\nb"}):
        assert api.put(ruta, json=conexion | cambio).status_code == 422

    assert api.put("/api/preferences/proveedor", json={"proveedor": "api"}).json()["proveedor_ia"] == "api"
    api.post("/api/tasks", json={"tipo": "conexion"})
    trabajo = api.post("/api/runner/claim", headers=AUTH).json()["trabajo"]
    assert trabajo["proveedor"] == "api" and trabajo["modelo"] == ""
    prueba = {"modelo": "m", "herramientas": True}
    api.post("/api/runner/finish", headers=AUTH, json={"id": trabajo["id"], "resultado": prueba})
    assert api.get("/api/tasks").json()[0]["resultado"] == prueba
    api.delete(ruta)
    assert api.get(ruta).json() is None and api.get("/api/tasks").json() == [] and not archivo.exists()


def test_enlaces_de_la_ventana(tmp_path, api):
    ruta = "/api/installation/open-link"
    assert api.post(ruta, json={"url": "https://x.com"}).status_code == 404
    abiertos = []
    cliente = TestClient(create_app(tmp_path, TOKEN, abrir_enlace=abiertos.append), base_url="http://localhost:3000")
    assert cliente.post(ruta, json={"url": "https://x.com/a?b=1&c"}).status_code == 204
    propio = "http://jobhunter.localhost:3000/api/cvs/1/pdf"
    assert cliente.post(ruta, json={"url": propio}).status_code == 204
    for url in ("http://x.com", "file:///etc/passwd", "javascript:alert(1)", "https://x.com/ --a", "--help"):
        assert cliente.post(ruta, json={"url": url}).status_code == 422
    assert abiertos == ["https://x.com/a?b=1&c", propio]

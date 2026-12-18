"""Texts of the alerts, in the interface language. Add a kind here when raising a new one.

`store.alerts.add(kind, **values)` stores the kind and its values; `render` turns them into text for
desktop notifications. The web app has its own copy of the texts (`alerts.*` in the frontend catalog).
"""

from typing import Any

MESSAGES: dict[str, dict[str, str]] = {
    "search_finished": {
        "en": "The job search has finished. Jobs found: {count}.",
        "es": "La búsqueda de empleo ha terminado. Ofertas encontradas: {count}.",
    },
    "search_failed": {
        "en": "The job search has failed. Open the app to see the details.",
        "es": "La búsqueda de empleo ha fallado. Abre la aplicación para ver los detalles.",
    },
    "batch_needs_attention": {
        "en": "The application for {job} at {company} needs your attention: {reason}",
        "es": "La candidatura a {job} en {company} requiere tu atención: {reason}",
    },
    "batch_daily_limit": {
        "en": "The daily limit of {limit} applications on {portal} has been reached.",
        "es": "Se ha alcanzado el límite diario de {limit} candidaturas en {portal}.",
    },
    "batch_finished": {
        "en": "The batch of applications has finished. Sent: {sent}. Skipped: {skipped}. Not sent: {failed}.",
        "es": "El lote de candidaturas ha terminado. Enviadas: {sent}. Omitidas: {skipped}. Sin enviar: {failed}.",
    },
    "batch_awaiting_review": {
        "en": "The batch of applications is waiting for you to choose the CV for {job} at {company}.",
        "es": "El lote de candidaturas espera a que elijas el CV para {job} en {company}.",
    },
}

# Why an application needs the person's attention: code -> (English, Spanish).
ATTENTION_REASONS: dict[str, tuple[str, str]] = {
    "salary": ("The form asks for your desired salary", "El formulario pide tu salario deseado"),
    "cover_letter": ("The form requires a cover letter", "El formulario exige una carta de presentación"),
    "assessment": (
        "The portal requires a test or questionnaire",
        "El portal exige una prueba o un cuestionario",
    ),
    "login_required": ("The portal requires signing in", "El portal exige iniciar sesión"),
    "captcha": ("The portal shows a verification (captcha)", "El portal muestra una verificación (captcha)"),
    "unknown_question": (
        "A required question cannot be answered from your CV or profile",
        "Una pregunta obligatoria no puede responderse con tu CV o tu perfil",
    ),
    "external_site": ("The application continues on another website", "La candidatura continúa en otro sitio web"),
    "email_application": (
        "This job is applied to by e-mail or message",
        "Esta oferta se solicita por correo electrónico o mensaje",
    ),
    "closed": ("The job no longer accepts applications", "La oferta ya no admite candidaturas"),
    "already_applied": (
        "The portal shows that you already applied to this job",
        "El portal indica que ya enviaste tu candidatura a esta oferta",
    ),
    "cv_upload": ("The portal does not accept the chosen CV", "El portal no acepta el CV elegido"),
    "no_confirmation": ("The portal did not confirm the submission", "El portal no confirmó el envío"),
    "cv_failed": ("The recommended CV could not be created", "No se pudo crear el CV recomendado"),
    "interrupted": (
        "The application was interrupted; check whether it was sent",
        "La candidatura se interrumpió; comprueba si se envió",
    ),
    "error": ("The agent could not complete the application", "El agente no pudo completar la candidatura"),
    "legacy": (
        "Prepared by an earlier version without being sent",
        "Preparada por una versión anterior sin enviarse",
    ),
    "other": ("The agent needs your help", "El agente necesita tu ayuda"),
}

# Visible name of the pacing key that stands for every portal without its own entry.
OTHER_WEBSITES = {"en": "other websites", "es": "otros sitios web"}


def attention_reason(code: str, language: str) -> str:
    texts = ATTENTION_REASONS.get(code) or ATTENTION_REASONS["other"]
    return texts[1] if language == "es" else texts[0]


class _Missing(dict):
    def __missing__(self, key: str) -> str:
        return ""


def render_alert(kind: str, values: dict[str, Any], language: str) -> str:
    texts = MESSAGES.get(kind)
    if texts is None:
        return kind
    template = texts.get(language) or texts["en"]
    return template.format_map(_Missing(values))

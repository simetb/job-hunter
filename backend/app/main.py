"""Job Hunter API."""

import os
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .models import (
    MAX_PROFILE,
    ApiConnection,
    Answer,
    ApplyPacing,
    Companies,
    Language,
    ManualStatus,
    Portals,
    Preferences,
    Provider,
    SavedPreferences,
    TaskType,
    pasted_url,
)
from .persistence import Conflict
from .store import MAX_BATCH_JOBS, Store

# Browsers resolve any name ending in .localhost to this computer, with no configuration.
ALLOWED_HOSTS = ("jobhunter.localhost", "localhost", "127.0.0.1")
MAX_CV_BYTES = 10 * 1024 * 1024

Line = Annotated[str, StringConstraints(max_length=4000)]


class RunnerEvents(BaseModel):
    id: str
    lines: list[Line] = Field(default=[], max_length=500)
    filtering: bool = False


class RunnerFinish(BaseModel):
    id: str
    error: Line | None = None
    result: dict[str, Any] | None = None


JobId = Annotated[str, Field(pattern=r"^(\d{6,20}|[0-9a-f]{16})$")]


class PortalsRequest(BaseModel):
    portals: Portals


class ProviderRequest(BaseModel):
    provider: Provider


class LanguageRequest(BaseModel):
    language: Language


class NotifyRequest(BaseModel):
    enabled: bool


class CompaniesRequest(BaseModel):
    companies: Companies


CvId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class ExistingCv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["existing"]
    cv_id: CvId


class GeneratedCv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["generated"]


class Continue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["continue"]
    cv_id: CvId


class CreateCv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["create_cv"]


ReviewDecision = Annotated[Continue | CreateCv, Field(discriminator="action")]


class MarkSent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["mark_sent"]


class Retry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["retry"]
    cv_id: CvId | None = None


Resolution = Annotated[MarkSent | Retry, Field(discriminator="action")]


class MatchChange(BaseModel):
    before: int = Field(ge=0, le=100)
    after: int = Field(ge=0, le=100)


class NewBatch(BaseModel):
    job_ids: list[JobId] = Field(min_length=1, max_length=MAX_BATCH_JOBS)
    mode: Literal["uninterrupted", "review"]
    cv: Annotated[ExistingCv | GeneratedCv, Field(discriminator="kind")] | None = None  # uninterrupted only
    first: ReviewDecision | None = None  # review: what the person already decided for the first job
    improvement: MatchChange | None = None


class PacingRequest(BaseModel):
    apply_pacing: ApplyPacing


class NewImprovement(BaseModel):
    job_ids: list[JobId] = Field(min_length=1, max_length=MAX_BATCH_JOBS)
    apply: bool = False  # when done, save only the profile and go on to apply


class FinishImprovement(BaseModel):
    job_ids: list[JobId] = Field(max_length=MAX_BATCH_JOBS)  # those a CV is created for


class NewTask(BaseModel):
    type: TaskType
    job_id: JobId | None = None
    cv_id: str | None = None
    answers: list[Answer] = Field(default=[], max_length=20)
    # Only for `evaluation`: the job link and, if it cannot be read, its text.
    url: Annotated[str, Field(max_length=2000), AfterValidator(pasted_url)] | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40_000)] = ""


class ImportRequest(BaseModel):
    folder: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class OpenLinkRequest(BaseModel):
    url: Annotated[str, Field(max_length=2000, pattern=r"^https?://[^\s\\\"'<>]+$")]


class Profile(BaseModel):
    content: str = Field(max_length=MAX_PROFILE)


class StatusUpdate(BaseModel):
    status: ManualStatus


async def read_pdf(request: Request, file_name_header: str) -> tuple[bytes, str]:
    """The PDF in the request body and its name without extension."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_CV_BYTES:
            raise HTTPException(413, "The CV exceeds 10 MB")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(415, "The file is not a PDF")
    return bytes(content), Path(unquote(file_name_header)).stem.strip()[:120] or "CV"


def create_app(
    data_dir: Path,
    token: str,
    port: int = 3000,
    import_data: Callable[[Path], object] | None = None,
    open_link: Callable[[str], object] | None = None,
    desktop_alert: Callable[[str, str], object] | None = None,
) -> FastAPI:
    """What only exists in the non-Docker version: `import_data` copies the data of another
    installation and `open_link` opens an address in the usual browser, when the web app is shown
    in its own window."""
    if len(token) < 32:
        raise RuntimeError("The runner token is missing; start the app with its start command")

    origins = {f"http://{host}:{port}" for host in ALLOWED_HOSTS}

    app = FastAPI(title="Job Hunter", docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(data_dir)
    store.alerts.desktop = desktop_alert  # only the non-Docker launcher has a desktop to notify

    @app.middleware("http")
    async def local_origin_only(request: Request, call_next):
        # Stops another web page open in the browser from triggering actions.
        origin = request.headers.get("origin")
        if origin and origin not in origins:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        return await call_next(request)

    # Stops DNS rebinding attacks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS))

    @app.exception_handler(Conflict)
    async def conflict(_: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    def runner(authorization: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Invalid runner token")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/installation")
    def installation() -> dict[str, bool]:
        return {"can_import": import_data is not None, "desktop_alerts": desktop_alert is not None}

    @app.post("/api/installation/import", status_code=204)
    def import_installation(data: ImportRequest) -> Response:
        if import_data is None:
            raise HTTPException(404, "This installation cannot import data.")
        store.import_data(lambda: import_data(Path(data.folder)))
        return Response(status_code=204)

    @app.post("/api/installation/open-link", status_code=204)
    def open_in_browser(data: OpenLinkRequest) -> Response:
        if open_link is None:
            raise HTTPException(404, "This installation cannot open links.")
        # Unencrypted only for the documents of this same app.
        if not data.url.startswith(("https://", *(f"{origin}/api/" for origin in origins))):
            raise HTTPException(422, "Address not allowed")
        open_link(data.url)
        return Response(status_code=204)

    @app.get("/api/preferences")
    def read_preferences() -> SavedPreferences:
        try:
            return store.preferences()
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"preferences.json is not valid: {exc}") from exc

    @app.put("/api/preferences")
    def save_preferences(prefs: Preferences) -> Preferences:
        if "apply_pacing" not in prefs.model_fields_set:  # not sent: the pace chosen before stays
            try:
                prefs.apply_pacing = store.preferences().apply_pacing
            except (OSError, ValueError):
                pass
        store.save_preferences(prefs)
        return prefs

    @app.put("/api/preferences/portals")
    def save_portals(data: PortalsRequest) -> SavedPreferences:
        return store.save_portals(data.portals)

    @app.put("/api/preferences/companies")
    def save_companies(data: CompaniesRequest) -> SavedPreferences:
        return store.save_companies(data.companies)

    @app.put("/api/preferences/pacing")
    def save_pacing(data: PacingRequest) -> SavedPreferences:
        return store.save_pacing(data.apply_pacing)

    @app.put("/api/preferences/provider")
    def save_provider(data: ProviderRequest) -> SavedPreferences:
        return store.save_provider(data.provider)

    @app.put("/api/preferences/language")
    def save_language(data: LanguageRequest) -> SavedPreferences:
        # Its own route: PUT /api/preferences rejects preferences without job titles and locations.
        return store.save_language(data.language)

    @app.put("/api/preferences/notify-on-search-finish")
    def save_notify_on_search_finish(data: NotifyRequest) -> SavedPreferences:
        return store.save_notify_on_search_finish(data.enabled)

    @app.get("/api/alerts")
    def alerts() -> list[dict[str, Any]]:
        """Unseen alerts and the recent ones already seen, each with its text in the interface language."""
        return [a | {"text": store.alerts.render(a["kind"], a["values"])} for a in store.alerts.list()]

    @app.post("/api/alerts/{alert_id}/seen", status_code=204)
    def alert_seen(alert_id: str) -> Response:
        if not store.alerts.mark_seen(alert_id):
            raise HTTPException(404, "Alert not found")
        return Response(status_code=204)

    @app.get("/api/external-ai")
    def external_ai() -> dict[str, Any] | None:
        return store.external_ai()

    @app.put("/api/external-ai")
    def save_external_ai(data: ApiConnection) -> dict[str, Any] | None:
        store.save_external_ai(data)
        return store.external_ai()

    @app.delete("/api/external-ai")
    def remove_external_ai() -> None:
        store.remove_external_ai()

    @app.get("/api/cvs")
    def cvs() -> list[dict[str, Any]]:
        return store.docs.cvs()

    @app.post("/api/cvs", status_code=201)
    async def upload_cv(
        request: Request, x_file_name: Annotated[str, Header(max_length=900)] = ""
    ) -> list[dict[str, Any]]:
        store.upload_cv(*await read_pdf(request, x_file_name))
        return store.docs.cvs()

    @app.get("/api/cvs/{cv_id}/pdf")
    def view_cv(cv_id: str) -> FileResponse:
        return FileResponse(
            store.docs.path(cv_id),
            media_type="application/pdf",
            filename=store.docs.cv(cv_id)["file_name"],
            content_disposition_type="inline",
        )

    @app.put("/api/cvs/{cv_id}/primary")
    def make_primary(cv_id: str) -> list[dict[str, Any]]:
        store.make_primary(cv_id)
        return store.docs.cvs()

    @app.delete("/api/cvs/{cv_id}")
    def remove_cv(cv_id: str) -> list[dict[str, Any]]:
        store.remove_cv(cv_id)
        return store.docs.cvs()

    @app.get("/api/template")
    def template() -> dict[str, Any] | None:
        return store.docs.template()

    @app.put("/api/template")
    async def upload_template(
        request: Request, x_file_name: Annotated[str, Header(max_length=900)] = ""
    ) -> dict[str, Any] | None:
        store.docs.save_template(*await read_pdf(request, x_file_name))
        return store.docs.template()

    @app.delete("/api/template")
    def remove_template() -> None:
        store.docs.remove_template()

    @app.get("/api/template/pdf")
    def view_template() -> FileResponse:
        return FileResponse(store.docs.template_path(), media_type="application/pdf")

    @app.get("/api/browser")
    def browser() -> dict[str, Any] | None:
        return store.docs.browser()

    @app.delete("/api/browser")
    def forget_browser() -> None:
        store.docs.forget_browser()

    @app.get("/api/profile")
    def profile() -> Profile:
        return Profile(content=store.docs.profile())

    @app.put("/api/profile")
    def save_profile(data: Profile) -> Profile:
        store.docs.save_profile(data.content)
        return Profile(content=store.docs.profile())

    @app.post("/api/profile/interview/save")
    def save_interview() -> Profile:
        store.finish_draft("interview", save=True)
        return Profile(content=store.docs.profile())

    @app.post("/api/profile/draft/save")
    def save_draft() -> Profile:
        store.finish_draft("profile", save=True)
        return Profile(content=store.docs.profile())

    @app.delete("/api/profile/draft")
    def discard_draft() -> list[dict[str, Any]]:
        store.finish_draft("profile", save=False)
        return store.tasks()

    @app.delete("/api/profile/interview")
    def discard_interview() -> list[dict[str, Any]]:
        store.finish_draft("interview", save=False)
        return store.tasks()

    @app.get("/api/tasks")
    def tasks() -> list[dict[str, Any]]:
        return store.tasks()

    @app.post("/api/tasks", status_code=202)
    def create_task(data: NewTask) -> list[dict[str, Any]]:
        store.create_task(data.type, data.job_id, data.cv_id, data.answers, data.url, data.text)
        return store.tasks()

    @app.delete("/api/evaluations/{job_id}")
    def remove_evaluation(job_id: str) -> list[dict[str, Any]]:
        store.remove_evaluation(job_id)
        return store.tasks()

    @app.post("/api/improvements", status_code=202)
    def improve(data: NewImprovement) -> list[dict[str, Any]]:
        store.improve(data.job_ids, data.apply)
        return store.tasks()

    @app.post("/api/improvements/save")
    def finish_improvement(data: FinishImprovement) -> dict[str, Any]:
        draft = store.finish_improvement(data.job_ids)
        return {
            "profile": store.docs.profile(),
            "tasks": store.tasks(),
            "applications": store.applications(),
            "batch_draft": draft,
        }

    @app.delete("/api/improvements")
    def discard_improvement() -> list[dict[str, Any]]:
        store.discard_improvement()
        return store.tasks()

    @app.get("/api/results")
    def results() -> dict[str, Any]:
        return store.results()

    @app.get("/api/search")
    def search_state() -> dict[str, Any]:
        return store.state()

    @app.post("/api/search", status_code=202)
    def start_search() -> dict[str, Any]:
        try:
            store.start_search()
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"preferences.json is not valid: {exc}") from exc
        return store.state()

    @app.get("/api/applications")
    def applications() -> list[dict[str, Any]]:
        return store.applications()

    @app.get("/api/batches")
    def batches() -> list[dict[str, Any]]:
        return store.batches()

    @app.post("/api/batches", status_code=202)
    def create_batch(data: NewBatch) -> dict[str, Any]:
        store.create_batch(
            data.job_ids,
            data.mode,
            data.cv.model_dump() if data.cv else None,
            data.first.model_dump() if data.first else None,
            data.improvement.model_dump() if data.improvement else None,
        )
        return store.apply_state()

    @app.post("/api/batches/{batch_id}/pause")
    def pause_batch(batch_id: str) -> dict[str, Any]:
        store.pause_batch(batch_id)
        return store.apply_state()

    @app.post("/api/batches/{batch_id}/resume")
    def resume_batch(batch_id: str) -> dict[str, Any]:
        store.resume_batch(batch_id)
        return store.apply_state()

    @app.post("/api/batches/{batch_id}/stop")
    def stop_batch(batch_id: str) -> dict[str, Any]:
        store.stop_batch(batch_id)
        return store.apply_state()

    @app.post("/api/applications/{job_id}/review")
    def review_application(job_id: JobId, data: ReviewDecision) -> dict[str, Any]:
        store.review(job_id, data.model_dump())
        return store.apply_state()

    @app.post("/api/applications/{job_id}/skip")
    def skip_application(job_id: JobId) -> dict[str, Any]:
        store.skip(job_id)
        return store.apply_state()

    @app.post("/api/applications/{job_id}/resolve")
    def resolve_application(job_id: JobId, data: Resolution) -> dict[str, Any]:
        store.resolve(job_id, data.model_dump())
        return store.apply_state()

    @app.delete("/api/applications/{job_id}")
    def remove_application(job_id: JobId) -> dict[str, Any]:
        store.remove_application(job_id)
        return store.apply_state()

    @app.patch("/api/applications/{job_id}")
    def set_application_status(job_id: JobId, data: StatusUpdate) -> dict[str, Any]:
        store.set_status(job_id, data.status)
        return store.apply_state()

    @app.post("/api/runner/claim", dependencies=[Depends(runner)])
    def claim() -> dict[str, Any]:
        return {"work": store.claim()}

    @app.post("/api/runner/events", dependencies=[Depends(runner)], status_code=204)
    def events(data: RunnerEvents) -> Response:
        store.record_events(data.id, data.lines, data.filtering)
        return Response(status_code=204)

    @app.post("/api/runner/finish", dependencies=[Depends(runner)], status_code=204)
    def finish(data: RunnerFinish) -> Response:
        store.finish(data.id, data.error, data.result)
        return Response(status_code=204)

    return app


def from_env() -> FastAPI:
    """Factory used by uvicorn (`--factory`)."""
    token_file = Path(os.environ.get("RUNNER_TOKEN_FILE", "/run/secrets/runner_token"))
    return create_app(Path(os.environ.get("DATA_DIR", "/data")), token_file.read_text("utf-8").strip())

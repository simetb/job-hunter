"""Data models and validation rules for jobs, preferences and AI results."""

import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any, Literal, get_args
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    computed_field,
    field_validator,
    model_validator,
)

Provider = Literal["claude", "codex", "api"]  # api: an external AI
WorkMode = Literal["remote", "hybrid", "onsite"]
ExperienceLevel = Literal["internship", "junior", "mid-level", "senior", "lead"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
TextList = Annotated[list[Text], Field(max_length=50)]

LINKEDIN_JOB_URL = re.compile(r"^/jobs/view/(?:[^/]*-)?(\d{6,})/?$")
# A post from a company's or a person's wall, in its two link formats.
POST_URL = re.compile(
    r"^/posts/[^/]*-(?:activity|ugcPost|share)-(\d{18,20})(?:-[\w-]*)?/?$"
    r"|^/feed/update/urn:li:(?:activity|ugcPost|share):(\d{18,20})/?$"
)
TRACKING = re.compile(r"(utm_|trk|gclid|fbclid|mc_)", re.IGNORECASE)


# Public domain names only: no IPs, ports or paths. They end up in the CLI permissions.
DOMAIN = re.compile(r"(?=.{4,100}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
LOCAL_DOMAINS = (".localhost", ".local", ".internal", ".test", ".lan")


def normalize_domain(value: Any) -> Any:
    """Also accept a full address: "https://www.infojobs.net/offers" is "infojobs.net"."""
    if not isinstance(value, str):
        return value
    host = re.sub(r"^[a-z]+://", "", value.strip().lower()).split("/")[0].removeprefix("www.")
    if not DOMAIN.fullmatch(host) or host.endswith(LOCAL_DOMAINS):
        raise ValueError("not a valid web address, such as infojobs.net")
    return host


Domain = Annotated[str, BeforeValidator(normalize_domain)]


class Portal(BaseModel):
    """A job board to search, with its subdomains."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    domain: Domain

    def contains(self, host: str) -> bool:
        return host == self.domain or host.endswith(f".{self.domain}")


LINKEDIN = Portal(name="LinkedIn", domain="linkedin.com")


def post_id(url: str) -> int | None:
    """Number of a LinkedIn post, or None if the URL is something else."""
    parts = urlsplit(url)
    if not LINKEDIN.contains(parts.hostname or ""):
        return None
    found = POST_URL.match(unquote(parts.path))
    return int(found.group(1) or found.group(2)) if found else None


def unique_portals(portals: list[Portal]) -> list[Portal]:
    if len({p.domain for p in portals}) < len(portals):
        raise ValueError("a portal is repeated")
    return portals


Portals = Annotated[list[Portal], Field(min_length=1, max_length=10), AfterValidator(unique_portals)]


class Company(BaseModel):
    """A company of interest. `website` is its careers page, where jobs are also searched."""

    model_config = ConfigDict(extra="forbid")

    name: Text
    website: Domain | None = None

    @model_validator(mode="before")
    @classmethod
    def name_only(cls, value: Any) -> Any:
        return {"name": value} if isinstance(value, str) else value

    def contains(self, host: str) -> bool:
        return self.website is not None and (host == self.website or host.endswith(f".{self.website}"))


def unique_companies(companies: list[Company]) -> list[Company]:
    if len({c.name.casefold() for c in companies}) < len(companies):
        raise ValueError("a company is repeated")
    return companies


Companies = Annotated[list[Company], Field(max_length=30), AfterValidator(unique_companies)]


# Passed to the CLI as an argument: it cannot start with a dash. Empty: the CLI default.
ModelName = Annotated[str, StringConstraints(pattern=r"^([A-Za-z0-9][A-Za-z0-9._\[\]-]{0,79})?$")]


# External services use names like "provider/model:variant". Empty: the connection's own.
ApiModelName = Annotated[str, StringConstraints(pattern=r"^([A-Za-z0-9@][A-Za-z0-9._:/@\[\]-]{0,119})?$")]


class ClaudeModels(BaseModel):
    """Model for each use. The defaults are the recommended ones."""

    model_config = ConfigDict(extra="forbid")

    search: ModelName = "claude-sonnet-5-5"
    analysis: ModelName = "claude-opus-5-5"
    cv: ModelName = "claude-opus-5-5"
    apply: ModelName = "claude-opus-5-5"


class CodexModels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: ModelName = "gpt-6.2-sol"
    analysis: ModelName = "gpt-6.3-astra"
    cv: ModelName = "gpt-6.3-astra"


class ApiModels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: ApiModelName = ""
    analysis: ApiModelName = ""
    cv: ApiModelName = ""


class Models(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claude: ClaudeModels = ClaudeModels()
    codex: CodexModels = CodexModels()
    api: ApiModels = ApiModels()


class Pacing(BaseModel):
    """How fast the agent applies on one portal: minutes between applications and a cap per day."""

    model_config = ConfigDict(extra="forbid")

    min_minutes: int = Field(ge=1, le=240)
    max_minutes: int = Field(ge=1, le=240)
    daily_cap: int | None = Field(default=None, ge=1, le=500)  # None: no cap

    @model_validator(mode="after")
    def ordered(self) -> "Pacing":
        if self.max_minutes < self.min_minutes:
            raise ValueError("the maximum minutes are below the minimum")
        return self


LINKEDIN_PACING = Pacing(min_minutes=3, max_minutes=6, daily_cap=25)
OTHER_PACING = Pacing(min_minutes=1, max_minutes=2, daily_cap=None)
OTHER_PORTALS = "other"  # pacing key of company websites and portals without an entry
MAX_PACING_PORTALS = 20


class ApplyPacing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Key: domain of a portal in the person's list (or "linkedin.com").
    portals: Annotated[dict[Domain, Pacing], Field(max_length=MAX_PACING_PORTALS)] = {
        LINKEDIN.domain: LINKEDIN_PACING
    }
    other: Pacing = OTHER_PACING  # any portal without an entry, and company websites

    def for_key(self, key: str) -> Pacing:
        if key in self.portals:
            return self.portals[key]
        return LINKEDIN_PACING if key == LINKEDIN.domain else self.other


SearchType = Literal["jobs", "posts"]
Language = Literal["en", "es"]  # language of the user interface


class SavedPreferences(BaseModel):
    """What preferences.json holds. Right after installing, still without job titles or locations."""

    model_config = ConfigDict(extra="forbid")

    # jobs: those on the portals. posts: those on companies' and recruiters' LinkedIn walls.
    search_types: list[SearchType] = Field(default=["jobs"], min_length=1)
    portals: Portals = [LINKEDIN]
    # They take priority in the search, but do not limit it.
    companies: Companies = []
    job_titles: TextList
    min_salary: int = Field(ge=0, le=100_000_000_000)  # some currencies have huge amounts (CLP, COP...)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    accept_unlisted_salary: bool
    locations: TextList
    work_modes: list[WorkMode] = Field(min_length=1)
    # Skills, tools or sectors of any profession, not just technologies.
    preferred_technologies: TextList
    excluded_technologies: TextList
    # A natural-language condition interpreted by the search agent.
    custom_filter: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    experience_levels: list[ExperienceLevel] = Field(min_length=1)
    max_age_days: int = Field(ge=1, le=90)
    min_match: int = Field(ge=0, le=100)
    max_results: int = Field(ge=1, le=50)
    ai_provider: Provider
    auto_compare: bool = True
    models: Models = Models()
    language: Language = "en"
    notify_on_search_finish: bool = True
    apply_pacing: ApplyPacing = ApplyPacing()

    def model_for(self, use: Literal["search", "analysis", "cv"]) -> str:
        return getattr(getattr(self.models, self.ai_provider), use)


class Preferences(SavedPreferences):
    """What the person saves: with everything needed to search."""

    job_titles: Annotated[TextList, Field(min_length=1)]
    locations: Annotated[TextList, Field(min_length=1)]


INITIAL_PREFERENCES = SavedPreferences(
    job_titles=[],
    min_salary=0,
    currency="EUR",
    accept_unlisted_salary=True,
    locations=[],
    work_modes=["remote", "hybrid", "onsite"],
    preferred_technologies=[],
    excluded_technologies=[],
    experience_levels=["junior", "mid-level", "senior"],
    max_age_days=30,
    min_match=60,
    max_results=20,
    ai_provider="claude",
)


def job_url(value: str) -> str:
    """Check that the URL is of a specific job or post, and strip its tracking."""
    value = value.strip()
    parts = urlsplit(value)
    host = parts.hostname or ""
    if parts.scheme != "https" or not DOMAIN.fullmatch(host) or host.endswith(LOCAL_DOMAINS):
        raise ValueError("not a valid https URL")
    if LINKEDIN.contains(host):
        if not LINKEDIN_JOB_URL.match(parts.path) and not post_id(value):
            raise ValueError("does not point to a job (/jobs/view/...) or a post (/posts/...)")
        return f"https://{host}{parts.path}"
    # On other portals the query may identify the job: only the tracking is removed.
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k)])
    if parts.path in ("", "/") and not query:
        raise ValueError("does not point to a specific job")
    return f"https://{host}{parts.path}" + (f"?{query}" if query else "")


def pasted_url(value: str) -> str:
    """Like `job_url`, for a link copied from the browser."""
    value = value.strip()
    if not re.match(r"[a-z]+://", value, re.IGNORECASE):
        value = f"https://{value}"
    parts = urlsplit(re.sub(r"^http://", "https://", value, flags=re.IGNORECASE))
    # In LinkedIn listings, the open job is in the query.
    current = dict(parse_qsl(parts.query)).get("currentJobId", "")
    if LINKEDIN.contains(parts.hostname or "") and re.fullmatch(r"\d{6,20}", current):
        return f"https://www.linkedin.com/jobs/view/{current}/"
    return job_url(parts.geturl())


def job_key(url: str) -> str:
    parts = urlsplit(url)
    if number := post_id(url):
        return str(number)
    if LINKEDIN.contains(parts.hostname or ""):
        return LINKEDIN_JOB_URL.match(parts.path).group(1)  # type: ignore[union-attr]
    without_www = url.removeprefix("https://").removeprefix("www.").rstrip("/")
    return hashlib.sha256(without_www.encode()).hexdigest()[:16]


class Job(BaseModel):
    id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    company: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
    work_mode: WorkMode | None  # None: the job does not say
    min_salary: float | None = Field(ge=0)
    max_salary: float | None = Field(ge=0)
    posted_date: date | None
    technologies: list[Text]
    match: int = Field(ge=0, le=100)
    match_reason: LongText
    missing_requirements: list[LongText]
    url: str
    status: Literal["new"]
    # Posts only: the way they say to apply.
    how_to_apply: LongText = ""
    portal: str = ""  # visible name; set by the backend

    @field_validator("url")
    @classmethod
    def url_of_a_job(cls, value: str) -> str:
        return job_url(value)

    @field_validator("posted_date")
    @classmethod
    def date_not_in_the_future(cls, value: date | None) -> date | None:
        if value and value > date.today() + timedelta(days=1):  # margin for time zones
            raise ValueError("the posted date is in the future")
        return value

    @model_validator(mode="after")
    def date_from_the_post(self) -> "Job":
        """LinkedIn embeds the posting time in the number: more reliable than the AI."""
        if number := post_id(self.url):
            self.posted_date = datetime.fromtimestamp((number >> 22) / 1000, timezone.utc).date()
            if self.posted_date > date.today() + timedelta(days=1):
                raise ValueError("the post identifier is not valid")
        return self

    @model_validator(mode="after")
    def salary_range(self) -> "Job":
        if self.min_salary is not None and self.max_salary is not None and self.min_salary > self.max_salary:
            raise ValueError("the minimum salary exceeds the maximum")
        return self

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @computed_field
    @property
    def type(self) -> Literal["job", "post"]:
        return "post" if post_id(self.url) else "job"

    @computed_field
    @property
    def key(self) -> str:
        """Identifies the job in the app: its LinkedIn number or a digest of the URL."""
        return job_key(self.url)

    @model_validator(mode="after")
    def portal_name(self) -> "Job":
        if not self.portal:
            self.portal = LINKEDIN.name if LINKEDIN.contains(self.host) else self.host.removeprefix("www.")
        return self


ManualStatus = Literal["submitted", "interview", "offer", "rejected"]


def pacing_key(job: Job, prefs: SavedPreferences) -> str:
    """Whose pace limits the job: the person's portal that contains it, LinkedIn, or `other`."""
    for portal in prefs.portals:
        if portal.contains(job.host):
            return portal.domain
    return LINKEDIN.domain if LINKEDIN.contains(job.host) else OTHER_PORTALS


# AI texts are trimmed instead of rejecting the whole result.
AiText = Annotated[str, BeforeValidator(lambda v: v.strip()[:2000] if isinstance(v, str) else v)]
RequiredAiText = Annotated[AiText, Field(min_length=1)]
Percentage = Annotated[int, Field(ge=0, le=100)]


AgentReason = Literal[
    "salary", "cover_letter", "assessment", "login_required", "captcha", "unknown_question",
    "external_site", "email_application", "closed", "already_applied", "cv_upload", "no_confirmation", "other",
]  # fmt: skip
# Besides those the agent reports, the backend sets: cv_failed, interrupted, error and legacy.
AttentionReason = AgentReason | Literal["cv_failed", "interrupted", "error", "legacy"]


class Evidence(BaseModel):
    """The confirmation the portal showed after submitting."""

    confirmation_text: AiText
    url: str = ""


class ApplyOutcome(BaseModel):
    """What the agent reports when it finishes working on an application."""

    outcome: Literal["submitted", "needs_attention"]
    # Needs_attention without a reason, or with one not on the list, is "other": a report is never lost for it.
    reason: Annotated[
        AgentReason | None,
        BeforeValidator(lambda v: v if v is None or v in get_args(AgentReason) else "other"),
    ] = None
    detail: AiText = ""
    questions: list[AiText] = []
    summary: AiText = ""
    evidence: Evidence | None = None


TaskType = Literal[
    "analysis", "review", "cv", "interview", "profile", "improvement", "portals", "companies",
    "evaluation", "diagnostics", "chrome", "connection",
]  # fmt: skip
MAX_PROFILE = 200_000


class Answer(BaseModel):
    """Empty if the person preferred not to answer."""

    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(max_length=5000)


class Question(BaseModel):
    question: RequiredAiText
    hint: AiText


class InterviewRound(BaseModel):
    """Profile draft and next questions. Without questions, it is complete."""

    profile: str = Field(min_length=1, max_length=MAX_PROFILE)
    questions: list[Question]


class CvProfile(BaseModel):
    """Profile written from a CV, waiting for the person to review it."""

    profile: str = Field(min_length=1, max_length=MAX_PROFILE)
    warnings: list[AiText]


class Gap(BaseModel):
    requirement: RequiredAiText
    reason: AiText


class ImprovedJob(BaseModel):
    """Match of a job against the profile draft, and what is still uncovered."""

    job_id: str
    match: Percentage
    reason: AiText
    gaps: list[Gap]


class ProfileImprovement(BaseModel):
    """Profile draft completed for some jobs. Without questions, it cannot be improved further."""

    profile: str = Field(min_length=1, max_length=MAX_PROFILE)
    changes: list[AiText]
    questions: list[Question]
    jobs: list[ImprovedJob]


class RecommendedPortal(BaseModel):
    name: Annotated[AiText, Field(min_length=1, max_length=60)]
    domain: Domain
    country: AiText
    specialized: bool
    reason: AiText
    # Whether the AI could read its jobs without logging in.
    access: Literal["open", "limited", "unchecked"]


class AgentStatus(BaseModel):
    version: str | None  # null if not installed
    logged_in: bool
    problem: str | None


class Diagnostics(BaseModel):
    """What is installed on the computer. Checked by the runner, without AI."""

    os: Literal["linux", "windows", "macos"]
    agents: dict[Literal["claude", "codex"], AgentStatus]


def api_base_url(value: str) -> str:
    """Base address of the API. Unencrypted only on this computer: the key and profile travel in it."""
    value = value.strip().rstrip("/").removesuffix("/chat/completions").rstrip("/")
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError as exc:
        raise ValueError("not a valid address") from exc
    if not parts.hostname or parts.username or parts.query or parts.fragment or re.search(r"\s", value):
        raise ValueError("not a valid address, such as https://api.openai.com/v1")
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise ValueError("must start with https://, unless the model runs on this computer")
    return value


class ApiConnection(BaseModel):
    """An external AI with an OpenAI-compatible API."""

    model_config = ConfigDict(extra="forbid")

    base_url: Annotated[str, Field(max_length=300), AfterValidator(api_base_url)]
    model: Annotated[ApiModelName, Field(min_length=1)]
    # Null: keep the saved one. Only characters a header accepts.
    api_key: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[!-~]{0,500}$")] | None = None


class ConnectionTest(BaseModel):
    model: str
    tools: bool  # without them it cannot consult the web


class ConnectedChrome(BaseModel):
    name: Text


class PortalScan(BaseModel):
    """Job boards recommended for the job titles and countries of the search."""

    summary: AiText
    portals: list[RecommendedPortal]

    @field_validator("portals", mode="before")
    @classmethod
    def only_valid(cls, value: Any) -> Any:
        """A misspelled domain does not invalidate the other recommendations."""
        if not isinstance(value, list):
            return value
        valid: dict[str, RecommendedPortal] = {}
        for item in value:
            try:
                portal = RecommendedPortal.model_validate(item)
            except ValidationError:
                continue
            valid.setdefault(portal.domain, portal)
        return list(valid.values())[:15]


class RecommendedCompany(BaseModel):
    name: Annotated[AiText, Field(min_length=1, max_length=100)]
    sector: AiText
    country: AiText
    website: Domain | None
    reason: AiText
    confirmed_openings: bool

    @field_validator("website", mode="wrap")
    @classmethod
    def optional_website(cls, value: Any, validate: Any) -> str | None:
        """A misspelled website does not invalidate the recommendation."""
        try:
            website = validate(value) if value else None
        except ValueError:
            return None
        return None if website and LINKEDIN.contains(website) else website


class CompanyScan(BaseModel):
    """Companies recommended for the job titles and countries of the search."""

    summary: AiText
    companies: list[RecommendedCompany]

    @field_validator("companies")
    @classmethod
    def without_repeats(cls, companies: list[RecommendedCompany]) -> list[RecommendedCompany]:
        return list({c.name.casefold(): c for c in reversed(companies)}.values())[::-1][:20]


class CvMatch(BaseModel):
    cv_id: str
    match: Percentage
    reason: AiText


class Requirement(BaseModel):
    requirement: RequiredAiText
    mandatory: bool
    # in_profile: the experience is in the profile, but no CV mentions it.
    status: Literal["met", "in_profile", "partial", "missing"]
    detail: AiText
    impact: Literal["high", "medium", "low"]
    improvement: AiText


class Analysis(BaseModel):
    """Comparison of a job against the CVs and the profile."""

    full_posting: bool
    summary: AiText
    cvs: list[CvMatch]
    profile_match: Percentage | None
    requirements: list[Requirement]


def date_or_none(value: Any) -> date | None:
    """A misspelled or future date does not invalidate the evaluation."""
    try:
        parsed = date.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed <= date.today() else None


class JobDetails(BaseModel):
    """What the AI reads from a job whose link the person gives."""

    title: RequiredAiText
    company: AiText
    location: AiText
    work_mode: WorkMode | None
    min_salary: float | None
    max_salary: float | None
    posted_date: Annotated[date | None, BeforeValidator(date_or_none)]
    technologies: list[AiText]
    how_to_apply: AiText
    active: bool | None  # None: it could not be determined


class Evaluation(BaseModel):
    job: JobDetails
    analysis: Analysis

    def as_job(self, url: str) -> Job:
        """The evaluated job, in the same format as those from the search."""
        data = self.job.model_dump(exclude={"active"})
        analysis = self.analysis
        match = analysis.profile_match
        if match is None:
            match = max((c.match for c in analysis.cvs), default=0)
        return Job.model_validate(
            data
            | {
                "id": f"evaluation-{job_key(url)}",
                "title": data["title"][:300],
                "company": data["company"][:300] or "Company not stated",
                "location": data["location"][:300],
                "technologies": [t[:100] for t in data["technologies"] if t][:10],
                "match": match,
                "match_reason": "",
                "missing_requirements": [],
                "url": url,
                "status": "new",
            }
        )


class Omission(BaseModel):
    experience: RequiredAiText
    suggestion: AiText


class ReviewImprovement(BaseModel):
    problem: RequiredAiText
    fix: AiText


class Review(BaseModel):
    """How much of the experience a CV expresses and how to improve it."""

    summary: AiText
    coverage: Percentage | None
    omissions: list[Omission]
    improvements: list[ReviewImprovement]
    discrepancies: list[AiText]


class Experience(BaseModel):
    title: RequiredAiText
    company: AiText
    location: AiText
    period: AiText
    achievements: list[AiText]


class Project(BaseModel):
    name: RequiredAiText
    description: AiText


class SkillGroup(BaseModel):
    category: RequiredAiText
    items: list[AiText]


class Education(BaseModel):
    degree: RequiredAiText
    institution: AiText
    period: AiText


COLOR = re.compile(r"#[0-9a-fA-F]{6}")
SectionKey = Literal[
    "contact", "summary", "experience", "projects", "skills",
    "education", "certifications", "languages",
]  # fmt: skip
# A misspelled color does not invalidate the CV: the default one is used.
Color = Annotated[
    str | None,
    BeforeValidator(lambda v: v if isinstance(v, str) and COLOR.fullmatch(v) else None),
]


class Section(BaseModel):
    key: SectionKey
    title: Annotated[str, BeforeValidator(lambda v: v.strip()[:60] if isinstance(v, str) else v)]
    column: Literal["main", "sidebar"]


class Design(BaseModel):
    """Look of the CV. With a template, the AI deduces it from the template."""

    sections: list[Section] = []
    sidebar_side: Literal["left", "right"] = "left"
    font: Literal["sans", "serif"] = "sans"
    accent_color: Color = None
    header_background: Color = None
    sidebar_background: Color = None
    centered_header: bool = False
    uppercase_headings: bool = False
    underlined_headings: bool = True


class GeneratedCv(BaseModel):
    language: Literal["es", "en"]
    name: RequiredAiText
    headline: AiText
    contact: list[AiText]
    summary: AiText
    experience: list[Experience]
    projects: list[Project]
    skills: list[SkillGroup]
    education: list[Education]
    certifications: list[AiText]
    languages: list[AiText]
    warnings: list[AiText]
    design: Design | None = None


def rejection_reason(job: Job, prefs: SavedPreferences) -> str | None:
    """Check the filters that can be verified without the AI."""
    if job.type == "post":
        if "posts" not in prefs.search_types:
            return "it is a post and posts were not requested"
    elif "jobs" not in prefs.search_types:
        return "it is not a post, the only thing requested"
    elif not any(p.contains(job.host) for p in [*prefs.portals, *prefs.companies]):
        return f'"{job.host}" is neither one of your portals nor the website of one of your companies'
    if job.match < prefs.min_match:
        return f"match {job.match}% below the minimum"
    if job.work_mode is None:
        if len(set(prefs.work_modes)) < len(get_args(WorkMode)):
            return "work mode not stated"
    elif job.work_mode not in prefs.work_modes:
        return f'work mode "{job.work_mode}" not accepted'
    salary = job.max_salary if job.max_salary is not None else job.min_salary
    if salary is None:
        if not prefs.accept_unlisted_salary:
            return "salary not listed"
    elif salary < prefs.min_salary:
        return "salary below the minimum"
    if job.posted_date:
        days = (date.today() - job.posted_date).days
        if days > prefs.max_age_days:
            return f"posted {days} days ago"
    excluded = {t.casefold() for t in prefs.excluded_technologies}
    for technology in job.technologies:
        if technology.casefold() in excluded:
            return f'asks for something excluded: "{technology}"'
    return None


def _simplify(text: str) -> str:
    without_accents = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in without_accents if c.isalnum())


# Simplified placeholder company names. The Spanish ones stay because portals still publish them.
_PLACEHOLDER_COMPANIES = (
    "confidencial", "empresaconfidencial", "empresanoindicada",
    "confidential", "confidentialcompany", "companynotstated",
)  # fmt: skip


class AlreadyApplied:
    """Recognizes jobs that already have an application, even if their link changed or they are on another portal."""

    def __init__(self, jobs: list[dict[str, Any]]) -> None:
        self._keys = {job_key(j["url"]) for j in jobs}
        # Where each vacancy (title and company) is published: portal and location.
        self._vacancies: dict[tuple[str, str], set[tuple[str, str]]] = {}
        for j in jobs:
            vacancy = _simplify(j["title"]), _simplify(j["company"])
            self._vacancies.setdefault(vacancy, set()).add(self._place(j["url"], j["location"]))

    @staticmethod
    def _place(url: str, location: str) -> tuple[str, str]:
        portal = ".".join((urlsplit(url).hostname or "").split(".")[-2:])
        return portal, _simplify(location)

    def __contains__(self, job: Job) -> bool:
        if job.key in self._keys:
            return True
        company = _simplify(job.company)
        # Without the company name it cannot be claimed to be the same vacancy.
        if not company or company.startswith(_PLACEHOLDER_COMPANIES):
            return False
        portal, location = self._place(job.url, job.location)
        # On the same portal, another location is another vacancy. Across portals it is written differently.
        return any(
            portal != other or location == where
            for other, where in self._vacancies.get((_simplify(job.title), company), ())
        )


def validate_jobs(
    data: Any, prefs: SavedPreferences | None = None, applied: AlreadyApplied | None = None
) -> tuple[list[Job], list[str]]:
    """Return the valid jobs, sorted, and the reason for each rejection.

    With `prefs` it also applies the search filters.
    """
    if not isinstance(data, list):
        raise ValueError("results.json must contain a list of jobs")

    valid: list[Job] = []
    rejected: list[str] = []
    ids: set[str] = set()
    for index, item in enumerate(data, start=1):
        label = f"job {index}"
        if isinstance(item, dict) and item.get("title"):
            label = f'"{str(item["title"])[:100]}" ({str(item.get("company"))[:100]})'
        try:
            job = Job.model_validate(item)
        except ValidationError as exc:
            error = exc.errors()[0]
            field = ".".join(str(p) for p in error["loc"]) or "job"
            rejected.append(f"{label}: {field}: {error['msg']}")
            continue
        reason = rejection_reason(job, prefs) if prefs else None
        if reason is None and applied and job in applied:
            reason = "already has an application"
        if reason is None and (job.id in ids or job.key in ids):
            reason = "duplicate"
        if reason:
            rejected.append(f"{label}: {reason}")
            continue
        ids.update((job.id, job.key))
        if prefs:
            job.portal = next(
                (p.name for p in [*prefs.portals, *prefs.companies] if p.contains(job.host)),
                LINKEDIN.name,
            )
        valid.append(job)

    valid.sort(key=lambda j: j.match, reverse=True)
    if prefs and len(valid) > prefs.max_results:
        rejected.append(f"{len(valid) - prefs.max_results} jobs above the maximum")
        valid = valid[: prefs.max_results]
    return valid, rejected

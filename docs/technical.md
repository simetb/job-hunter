<img src="../brand/job_hunter_logo.png" alt="Job Hunter" width="420">

# Job Hunter: technical documentation

A proof of concept that searches for jobs on LinkedIn and on the portals you choose, with the AI you choose (Claude Code, Codex or an external one through its API), and shows the jobs in a local web app.

## Language

The code, documentation and AI prompts are in English. The user interface is available in English (the default) and Spanish. Change it in the settings; the choice is saved in `data/preferences.json` (`language`: `en` or `es`).

## Install

| System | File | How |
|---|---|---|
| Windows 10 and 11 | `JobHunter-<version>-setup.exe` | Double-click. It does not ask for administrator permissions |
| Debian 12 or later, Ubuntu 22.04 or later | `job-hunter_<version>_all.deb` | `sudo apt install ./job-hunter_<version>_all.deb` |
| Arch and derivatives | `job-hunter-<version>-1-any.pkg.tar.zst` | `sudo pacman -U job-hunter-<version>-1-any.pkg.tar.zst` |
| Others | Code | With Docker, or without it as explained below |

They add "Job Hunter" to the menu, which opens it in its own window, and "Close Job Hunter". Closing the window also closes the program; if work is in progress, it closes when the work finishes.

The window uses the engine of Chrome, Edge, Chromium or Brave, with a separate profile; jobs open in your usual browser. If none is available, for example if you only have Firefox, it opens as a web page. `job-hunter open --browser` always opens it that way, and `JOB_HUNTER_BROWSER` sets which program to use.

- **Windows.** The installer is not signed: SmartScreen may warn that the app is not recognized ("More info" → "Run anyway"). It includes Python and Pango.
- **Linux.** The first launch needs internet and can take a few minutes: it installs the Python dependencies in your data folder. It is also opened and closed with `job-hunter open` and `job-hunter close`.
- **Updating.** Install the new version over the old one. If work is running on Linux, the previous version stays open until it finishes and you open the app again; on Windows, the installer closes it. Installations made before the files were renamed are updated the same way.
- **Uninstalling.** Like any other program. Your data is kept in the folder given below.

To build the installers: `python3 installers/build.py`. They end up in `installers/output`. `installers/test-linux.sh` tests the Linux ones in clean Debian 12 and 13, Ubuntu 22.04 and Arch containers. The version is in `VERSION`.

## Using the code directly

There are two ways to use it, with the same features and at the same address, http://jobhunter.localhost:3000. It is an address on your own machine: current browsers recognize it without any configuration. If yours does not open it, use http://localhost:3000. They cannot be open at the same time.

| | Without Docker | With Docker |
|---|---|---|
| Open | `python3 launcher.py open` | `python3 job_hunter.py start` or `./start.sh` |
| Close (interrupts the work in progress) | `python3 launcher.py close` | `python3 job_hunter.py stop` or `./stop.sh` |
| Data | The user's data folder (see below) | `data/`, next to the code |
| Log | `runtime/launcher.log` | `.runtime/worker.log` and `docker compose logs` |

### Requirements

- Python 3.10 or later (on Debian and Ubuntu, also the `python3-venv` package).
- An AI, whichever you prefer: `claude` or `codex` in the PATH, logged in (`claude auth login` or `codex login`), or an [external one through its API](#external-ai-through-an-api). Applying in Chrome requires Claude Code.
- Without Docker: Pango, which lays out the CVs (`libpango-1.0-0`, `libpangoft2-1.0-0` and `libharfbuzz-subset0` on Debian; `pango` on Arch), and the built web app: `cd frontend && npm ci && npm run build`.
- With Docker: Docker with Compose.

The first launch installs the Python dependencies in its own environment. Tested on Linux and, without Docker, on Windows 11; there, with Chrome, only opening and reading a page has been tested, not a complete application. Nothing has been tested on macOS.

The first time, "Getting started" opens: it checks the installed AI agents and their sessions, lets you add your CV or profile, or import the data of another installation (without Docker only), and checks the connection with Chrome. Afterwards it opens from "Settings" → "Check the installation".

## Data of the version without Docker

| System | Folder |
|---|---|
| Linux | `~/.local/share/job-hunter` |
| Windows | `%LOCALAPPDATA%\JobHunter` |
| macOS | `~/Library/Application Support/JobHunter` |

Inside are `data/` and `runtime/`, which is the equivalent of `.runtime/` in the rest of this document. To bring in the data of another installation, with both closed:

```bash
python3 launcher.py import <folder of the other installation>
```

The other installation does not change. If there is already data, `--replace` is needed, which keeps the previous data in `data.previous-<date>`.

`JOB_HUNTER_HOME` changes the folder and `JOB_HUNTER_PORT`, the port. Both must have the same value when opening and closing.

Data written by earlier versions with Spanish file and field names is converted when the app starts and when it is imported.

## How it works

```text
Browser ──> frontend (nginx, 127.0.0.1:3000) ──> backend (FastAPI) ──> data/*.json
                                                       ▲                     ▲
                    runner/worker.py (host) ───────────┘                     │
                         └── agent.py ──> claude | codex ────────────────────┘
```

Without Docker, `launcher.py` acts as frontend and backend in a single process and keeps `worker.py` running. If the program disappears, the runner ends.

1. "Search for jobs" creates a pending search with the provider saved in `preferences.json`.
2. `worker.py` asks the backend every 2 seconds, claims it and runs `agent.py search <provider> <model>`.
3. `agent.py` joins `prompts/agent-prompt.md`, the preferences, the text of the default CV and the profile, calls the CLI and saves the jobs in `data/results.json`.
4. The backend validates each job, applies the checkable filters again and removes duplicates. Discarded jobs are kept in the log.

A failed search ends in "Error" with the real message and keeps the previous results.

| File | Contents |
|---|---|
| `data/preferences.json` | Preferences, editable in the web app or by hand |
| `data/results.json` | Jobs of the last successful search |
| `data/run.json` | Status and log of the last search |
| `data/applications.json` | Applications, their progress and their history |
| `data/batches.json` | Batches of applications and the time of the last application on each portal |
| `data/cvs/`, `data/cvs.json` | CVs as PDF, uploaded and generated, and their index |
| `data/template.pdf`, `data/template.json` | Reference CV for the format of the CVs created |
| `data/profile.md` | Professional profile, editable in the web app or by hand |
| `data/tasks.json` | Job analyses, CV reviews and generations, with their result |
| `.runtime/last-task/` | Same as `last-run/`, for the last CV task |
| `.runtime/last-apply/` | Same as `last-run/`, for the last application |
| `.runtime/last-run/` | Prompt, events and stderr of the last run; includes the CV text |
| `.runtime/worker.log` | Runner log |

## Search types

In "Search type" you can enable one or both (`search_types` in `data/preferences.json`):

- **Job listings** (`jobs`): the ads of the chosen portals. It is the default.
- **LinkedIn posts** (`posts`): vacancies announced on the feed of companies and recruiters. The agent looks for them on the internet and on public company pages, without logging in. It starts with the "Companies of interest"; if there are none, the AI chooses them.

Each post shows the way it indicates to apply. "Apply" does not open Chrome in this case: it records the application with your CV, and you send the email or message yourself. The date is calculated by the backend from the number of the post.

Coverage is partial. On 17 December 2026, Codex found and read individual posts; Claude Code could only read the feed of some companies and ended without results. Codex is recommended for this type. The instructions are in `prompts/posts-prompt.md`.

## Job portals

By default only LinkedIn is searched. In "Settings" you can add or remove websites (up to 10) and ask the AI to recommend portals for your job titles and countries. The recommendation searches the internet, tells general portals from specialized ones and checks whether it can read their jobs. It uses the search model and only receives the filters, never the CV or the profile.

The search agent can only open the chosen portals and the career pages of your companies, and the backend discards the jobs from any other website. The list is in `portals`, inside `data/preferences.json`.

## Companies of interest

In "Settings" you can enter up to 30 companies, each with the domain of its career page if you know it, or ask the AI to recommend them for your job titles and countries. It works like the portal recommendation: it searches the internet, does not receive the CV or the profile, and nothing is added until you say so, one at a time or all at once.

They take priority but do not limit the search. Their vacancies are searched on the portals, on their career page and, with posts enabled, on their feed. They are in `companies`, inside `data/preferences.json`.

## Evaluating a job

In "Evaluate job" you enter the link of a job or post, from any website. The AI extracts its data and compares it with your profile (or with your CVs, if you have no profile). From there you can create a CV or apply, as with the jobs of the search. Only the domain of the link is opened. If the portal blocks the AI, paste the text of the job. The instructions are in `prompts/evaluation-prompt.md`, which is added to `analysis-prompt.md`.

## CV and profile

In "CV and profile" you can upload several CVs and your **professional profile**: a Markdown file with your complete résumé. It has no required format; the more detail (dates, tools, results), the better.

| Action | Where | What it does |
|---|---|---|
| Create or complete from a PDF CV | CV and profile | The AI converts the CV to Markdown. If you already have a profile, it adds what is missing without deleting anything. You review it before saving; the PDF also stays in "My CVs" |
| Create or complete with questions | CV and profile | Interview to write the profile (see below) |
| Compare with my profile / Analyze unmet requirements | Each job | Compares the job with your profile and also scores what each CV says. Without a profile, it uses the CVs. It separates what you meet, what you have but your CV does not say, and the experience you lack, with how to get it. It is the same analysis: below 80% it is shown as "unmet requirements" |
| Create CV for this job | Each job | Generates a tailored PDF from the profile |
| Maximize match | Each job, or several when applying in a batch | Asks about what the jobs require and your profile does not say, and creates the CVs (see below) |
| Create general CV | CV and profile | The same, without a specific job |
| Review and improve | Each CV | Says which part of your profile the CV expresses, what it omits and how to word it better |

**Interview.** The AI reads your profile and the CVs you have uploaded, writes a draft and asks up to 5 questions per round about what is missing. If there is no document, it starts with some fixed questions. You can leave questions blank, stop whenever you want and continue another day: the submitted answers are saved. Nothing goes into your profile until you click "Save as my profile"; the previous one stays in `data/profile.previous.md`. Each round consumes quota.

When a search ends, the 3 best jobs from 80% up are compared automatically. It can be turned off in the settings; each comparison consumes quota.

**Maximize match.** It works for one job or for a batch of up to 50 ("Improve the match" in the batch dialog). First the jobs without an analysis are analyzed. Then the AI asks, only once even if it affects several, about the experience they require that your profile does not include. With your answers it completes a draft of the profile and shows the match of each job before and after, and what is still not covered. When you save, the draft becomes your profile and a new CV is created for each selected job; when it was started from the batch dialog, only the profile is saved and the dialog opens again with the average match before and after.

Only what you answer is added: experience is not invented to reach a percentage. The target you choose is a reference on screen and is not sent to the AI. The percentages are estimates. Only one improvement can be in progress; to see the new percentage on the job itself, repeat its analysis. The instructions are in `prompts/improvement-prompt.md`.

**Template.** You can upload a reference CV so that the ones the AI creates resemble it. The AI receives its text and an image of the first two pages, and returns a description of the design (columns, colors, order and name of the sections, typeface) that the backend applies. It is not an exact copy: photos, icons and charts are not reproduced, and the typeface is Lato or Liberation Serif, included in `backend/app/fonts`. The content comes only from your profile. It is saved in `data/template.pdf`.

Tasks are run by `runner/agent.py task` with the chosen provider, one at a time. The AI returns the CV content as JSON and the backend lays it out as a PDF with WeasyPrint. The prompts are in `prompts/{analysis,evaluation,review,cv,profile,improvement,interview,portals,companies}-prompt.md`.

**Natural wording.** The CVs avoid stock phrases, use words close to those of your profile in a professional tone and do not copy phrases from the job. It always applies; the instructions are in `prompts/cv-prompt.md`.

**Review each generated CV before sending it.** The prompt forbids adding experience that is not recorded and the app shows warnings, but there is no automatic check that each sentence is true.

## Applications

"Apply", on a job, asks which of your CVs to use (the default one is preselected) or offers to create a recommended CV for that job. You can also select several jobs (up to 50) and apply to all of them as a **batch**, in a dialog with two steps:

1. **Match.** The average match of the selected jobs, with an optional "Improve the match" that runs one "Maximize match" session for all of them and shows the average before and after.
2. **How to proceed.** "Continue without interruptions", with one of your CVs for every job or a CV created for each job, or "Review each job", where for each job, in order, you choose the CV (or ask for a recommended one) and then continue, skip that job or stop the batch. The same step shows the **pacing** of each portal of the selected jobs.

`runner/agent.py apply` launches Claude Code with Claude in Chrome, which opens the job in your browser, attaches the chosen CV in the portal's own form (on LinkedIn, the simple application), fills in only what appears literally in the CV or the profile and **submits the application**. It reports it as sent only when the portal shows a confirmation, whose text and address are kept as evidence. If a required field cannot be answered literally (salary, cover letter, a test, any other question), the portal asks to sign in or shows a captcha, the application continues on another website, the portal shows that you already applied, or no confirmation appears, it does not invent anything and does not submit: the application goes to "Needs your attention" with the reason, the batch pauses and an alert is shown. You can complete it in the browser and mark it as sent, retry it, or skip it, and then resume the batch. The agent never contacts recruiters or the company, never ticks newsletters or job alerts, and applies only to the job it was given. When the run was interrupted, the portal showed no confirmation or the agent failed, the application may have been sent: check the portal before retrying, so that it is not sent twice. An interrupted application is never retried by itself.

Only one batch runs at a time, and its jobs are applied to in strict order. In "Applications" you see its progress (sent, skipped, needing attention, queued) and can pause, resume or stop it, or skip a job. Pausing or stopping never interrupts the application in progress.

**Pacing.** Between two applications on the same portal the agent waits a random time between a minimum and a maximum, and each portal can have a daily limit of applications sent by the agent. By default LinkedIn waits 3 to 6 minutes, with at most 25 per day, and any other website 1 to 2 minutes with no daily limit. The values are saved in `apply_pacing`, inside `preferences.json`. When the daily limit is reached the batch pauses, an alert is shown and it resumes by itself the next day if the app is open, or when you press "Resume" after raising the limit; "Keep paused" stops it from resuming by itself. Applications the agent may have sent without a confirmation also count towards the limit. A failed or interrupted application also makes the portal wait, and if the computer's clock is turned back the wait never exceeds the portal's maximum.

Additional requirements:

- Chrome open with the [Claude extension](https://claude.ai/chrome), connected to the same account as Claude Code and with permission for the job's portal.
- A logged-in session of the portal in that Chrome.

If your account has several connected Chrome browsers, for example on two machines, a question appears in each one the first time: click "Connect" in the one you want to use. The choice is saved in `data/browser.json` and changed in "Settings".

Statuses: Creating the CV → Awaiting your decision (review mode) → Queued → Applying → Submitted, or Needs your attention / Skipped. From Submitted you set them yourself: Interview, Offer received or Rejected. The app does not check them on the portal.

Jobs with an application stop appearing in the results, also in later searches, except skipped ones. They are recognized by their link or by having the same title and the same company on another portal; within the same portal, also the same location. If you remove a skipped application, or one that needs your attention, the job is shown again.

Posts are never applied to by the agent: they are recorded with the instructions of the post and go to "Needs your attention", so you send the e-mail or message yourself. If the apply button of a job leads to another website, for example a LinkedIn job that sends you to the company's own system, the agent stops instead of applying there. The prompt is in `prompts/apply-prompt.md` and Claude is always used, even if you search with another AI. The full design is in `docs/batch-apply.md`.

Applications created by an earlier version that were prepared but not sent are moved to "Needs your attention" when the app is updated, and those still waiting in the queue are placed in a paused batch, so nothing is submitted without your action.

## Models

In the settings, "Model for each task" lets you choose a different one for each use:

| Use | Claude Code | Codex |
|---|---|---|
| Search jobs (`search`) | `claude-sonnet-5-5` | `gpt-6.2-sol` |
| Compare and analyze (`analysis`) | `claude-opus-5-5` | `gpt-6.3-astra` |
| Create and review CV and profile (`cv`) | `claude-opus-5-5` | `gpt-6.3-astra` |
| Apply to jobs (`apply`) | `claude-opus-5-5` | Always Claude |

Fable 5.2 is also offered, but some accounts need usage credits to use it with Claude Code.

These are the default values, chosen for the characteristics of each model and not from a benchmark. "Other model…" accepts any name your CLI supports; if it does not exist or your account does not include it, the work ends with the CLI's error. They are saved in `models`, inside `preferences.json`; an empty value uses the CLI's default. The change applies to new work, not to what is already queued.

The list the web app shows is in `frontend/src/types.ts` (`MODELS`) and the default values are in `backend/app/models.py`.

## External AI through an API

It is chosen in "Getting started" or in the settings and connected in "Settings", with the address, the model and the key. Any service with an OpenAI-compatible API (`/chat/completions`) works, including a local model. The code is in `runner/api.py` and `runner/web.py`.

- **What it does.** Everything except applying to jobs in Chrome. To search, analyze links and recommend, the model must support tools; "Save and check" verifies it with a minimal request.
- **How it searches.** It has no search engine: it opens the public pages of the chosen portals, up to 40 per job, identifying itself as `JobHunter/1.0`. It waits a random 3 to 6 seconds between pages and, on `HTTP 429`, backs off 30, 60 and then 120 seconds per website (longer if `Retry-After` asks for it, up to 300 seconds). It finds less than Claude Code or Codex, especially posts. In a test on 17 December 2026, LinkedIn was read, with waits because of the request limit, and Tecnoempleo; InfoJobs and Indeed rejected the reading.
- **Invented jobs.** Jobs with a link that was not in any opened page are discarded. Profiles and CVs have no such check: in a test, a very small local model (`qwen2.5:1.5b`) invented a whole career. Use a capable model and review the result.
- **Data and cost.** The service receives your profile, your CVs and the jobs, and may charge for the use. The log of each job ends with the tokens consumed.
- **The key** is saved unencrypted in `data/external-ai.json`, with permissions only for your user (on Windows, those of your personal folder). The web app does not show it, and it is deleted if you change the address without entering another.
- **Ollama** silently truncates texts that exceed its context. Increase it with `OLLAMA_CONTEXT_LENGTH`, for example to 32768.

Tested with a simulated service and with Ollama: connection and creating a profile. It has not been tested with any paid service or a complete search.

## CLI invocation

Tested with Claude Code 2.1.351 and codex-cli 0.178.0. The arguments are in `runner/cli.py`; what depends on the operating system, in `runner/system.py`.

- **Claude Code**: `claude --print` with `--json-schema`, only with `WebSearch`, with `WebFetch` limited to the chosen portals and companies and with `wait`. CV review and generation use no tools.
- **Codex**: `codex exec` with `--output-schema`, web search enabled, read-only sandbox and without shell, apps or plugins.

`wait` is a 10-second pause offered by `runner/wait_mcp.py`, a local MCP server with no parameters and no access to files or the network.

Each CLI's existing authentication is used, but not your MCP servers, hooks or project settings. Codex also ignores `config.toml`. Each search consumes quota of your account.

To try a search without the web app: `.runtime/venv/bin/python runner/agent.py search claude [model]`.

Optional variables, read when the runner starts: `JOB_HUNTER_TIMEOUT`, limit per search in seconds (1800 by default).

## Security

- Only `127.0.0.1:3000` is published. The backend rejects other hosts and origins.
- The runner authenticates with a random token (`.runtime/runner-token`, permissions 600) and only accepts `claude`, `codex`, `api`, a model name, a job number or a task identifier, all with a checked format. It receives no commands.
- Without Docker, the backend runs as your user, without the isolation of a container. It only listens on `127.0.0.1`.
- The containers have no access to the Docker socket or to the CLIs' credentials.
- The search agent cannot run commands or receive tools to read your text files, so the content of a website cannot be used to act on your machine.
- The application agent does act in your Chrome, with your session. It has no shell, JavaScript or file reading, but that it does not click "Submit" depends on the instructions in the prompt, not on a technical block. Watch the first runs.
- The text of the CVs and the profile is sent to the chosen AI provider. When the agent applies, the PDF is uploaded to the portal, which may keep it in your account even if the application is not submitted.

## Limitations

- **The custom filter is interpreted by the AI.** The backend cannot check it. Each job explains why it meets it or warns that it is unconfirmed.
- **Any profession.** In `preferences.json` and `results.json`, the `technologies*` fields keep their name for compatibility, but they hold skills, tools or sectors of any kind.
- The minimum salary is gross annual. If it is published monthly in your country, multiply it by 12; the web app shows the monthly equivalent.
- **Some portals block the AI.** It depends on the agent: in a test on 16 December 2026, InfoJobs blocked Claude and Codex could read it.
- **The analysis can be partial.** If the portal does not allow reading the complete job, even after waiting, the data of the search is used and the app says so.
- **LinkedIn and other portals restrict automation** in their terms of use. Applying with an agent may lead to limits or restrictions on your account. Slower pacing and a daily limit reduce that risk, but do not remove it.
- **LinkedIn limits requests.** Claude Code's `WebFetch` often receives `HTTP 429`. The agent waits between pages and, on a 429, waits 30, 60 and then 120 seconds before retrying, and moves to the next one if it still fails, without stopping the search. Jobs that cannot be read are assessed with the data of the listing and the job itself says so. Codex queries an indexed copy that may be hours or days old, and some pages are not available.
- **Some portals block the AI** with captchas or ask you to log in. The agent does not bypass it: from those portals it uses only what the search engine shows, and may find nothing.
- **Some portals submit the application with a single click.** The agent looks for signs that the button opens a form first; if it is not sure, it does not press it and asks for your attention.
- **Only public jobs are seen.** There is no login on the portals. Complete coverage would require access authorized by LinkedIn, which this proof of concept does not include. Check their terms of use on automated access.
- **The data is extracted by an AI.** The backend checks format, URL and filters, but cannot confirm that each piece of data matches the job. Review it before applying.
- Results vary between runs and can be zero.
- A scanned CV, without text, is ignored with a warning.

## Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt -r runner/requirements.txt
(cd backend && ../.venv/bin/python -m pytest)
.venv/bin/python -m pytest runner/tests   # uses fake CLIs, without network
```

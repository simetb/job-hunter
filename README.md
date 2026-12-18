<img src="brand/job_hunter_logo.png" alt="Job Hunter" width="420">

# Job Hunter

Job Hunter searches for jobs on LinkedIn and the job portals you choose, compares each job with your CV and applies for you, one job at a time or in batches. It uses the AI you prefer: Claude Code, Codex or any AI with an OpenAI-compatible API.

It runs on your own computer, in its own window. The interface is in English or Spanish.

> [!WARNING]
> **Read this before you apply in batches.**
> - **Job portals may block your account.** LinkedIn and other portals forbid automated applications in their terms of use. If they detect them, they can limit, restrict or close your account. Job Hunter waits between applications and has a daily limit, but that only lowers the risk; it does not remove it.
> - **Job Hunter submits applications in your name.** It only sends what is written in your CV and profile, and stops when a question needs anything else. Still, review your CVs before you start, and watch the first applications.
> - **Your data goes to the AI you choose.** Your CV and profile are sent to that AI service. Everything else stays on your computer.
> - **AI can make mistakes.** Check every job and every generated CV before you trust them.

## Install

Follow the step-by-step guide: **[INSTALL.md](INSTALL.md)**. It covers Windows 10 and 11, Debian, Ubuntu and Arch Linux.

## What it does

- **Search.** It finds jobs that match your job titles, locations, salary and skills, and gives each one a match percentage with the reason.
- **Evaluate a job.** Paste the link of any job and it compares the job with your profile.
- **CVs.** It creates a CV tailored to each job from your real experience, and says what each job asks for that your profile does not show.
- **Maximize match.** It asks you about the experience the jobs require, so your profile and CVs can include it if it is true.
- **Apply.** It fills in the portal's form with your CV and submits it, in Chrome. In a batch you choose whether it continues without interruptions or asks you about each job.
- **Alerts.** It notifies you when a search finishes or when an application needs you.

The first time you open it, **Getting started** guides you through the setup, and the **Guide** button explains each part of the screen.

## License

Free to use, copy and modify for **non-commercial** purposes only, under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). Selling it or using it in a business is not allowed. Fonts and other bundled components keep their own licenses.

## For developers

Architecture, data files, configuration, tests and building the installers: [docs/technical.md](docs/technical.md).

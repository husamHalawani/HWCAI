# HWCAI

A college homework system. Students upload their work, the system checks it against criteria the
teacher defines, and the AI then asks each student follow-up questions about their own work. The
final grade combines the checks and the answers, using weights the teacher sets. The teacher reviews
it and releases it.

## How grading works

1. **The teacher creates an assignment** with any number of checks, each with a weight:
   - **Test**: a command (e.g. `python -m pytest -q`) run in a sandbox next to the student's files.
     It gets full marks when the command exits with code 0. The teacher can upload **hidden files**
     (e.g. their own unit tests) that are copied in before tests run, and students never see them.
   - **Required files**: paths or wildcards that must exist. The score is the share found.
   - **AI rubric item**: a plain-language criterion that Claude scores from 0–100% with feedback.
   - **Follow-up questions**: how many the AI writes, what to focus on, the teacher's own questions,
     and the weight of all answers together.
2. **The student uploads** files, a folder, or a zip. Each upload is a new version.
3. **Checks run** in the background: tests in a throwaway Docker container (no network, limited
   CPU and memory), then AI rubric grading.
4. **Follow-up questions**: the AI writes questions about this student's own files and adds the
   teacher's questions. The student answers them in writing, and the AI grades each answer.
5. **Grade** = Σ(score × weight) ÷ Σ(weight) × 100. The teacher can override it, add a comment,
   re-run checks, and release the grade, which students only see once released.

## Project layout

```
backend/    FastAPI + SQLAlchemy API, grading pipeline (app/grading), pytest tests
frontend/   React + Vite + TypeScript web app
docker-compose.yml   Postgres + backend + frontend (nginx) on http://localhost:8080
```

## Run with Docker

```bash
cp .env.example .env      # set SECRET_KEY, TEACHER_INVITE_CODE and ANTHROPIC_API_KEY
docker compose up --build
```

Open http://localhost:8080, create a teacher account (it asks for `TEACHER_INVITE_CODE`; students
sign up without one), create a course, and share its join code
with students. Pull the images your test checks use ahead of time (e.g. `docker pull python:3.12-slim`).

## Run for development (no Docker)

Backend (Python 3.12+):

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
# Without Docker, test checks can only run as plain subprocesses: do this only with trusted code.
# AI_PROVIDER=mock gives placeholder AI results; set ANTHROPIC_API_KEY and AI_PROVIDER=claude for real grading.
SANDBOX_MODE=local AI_PROVIDER=mock TEACHER_INVITE_CODE=dev uvicorn app.main:app --reload
```

(PowerShell: `$env:SANDBOX_MODE="local"; $env:AI_PROVIDER="mock"; $env:TEACHER_INVITE_CODE="dev"; uvicorn app.main:app --reload`)

Frontend:

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to :8000
```

Tests: `cd backend && python -m pytest -q`. They use SQLite, mock AI, and local sandbox mode.

## Configuration

See [.env.example](.env.example). The main settings:

| Variable | Default | Meaning |
|---|---|---|
| `TEACHER_INVITE_CODE` | – | Code required to sign up as a teacher (empty = closed) |
| `ANTHROPIC_API_KEY` | – | Claude API key for AI grading |
| `AI_PROVIDER` | `claude` | `claude` or `mock` |
| `AI_MODEL` | `claude-opus-5-5` | Model used for grading |
| `AI_EFFORT` | `medium` | `low` / `medium` / `high` |
| `SANDBOX_MODE` | `docker` | `docker` (isolated) or `local` (dev only) |
| `DATABASE_URL` | SQLite file | Postgres in Docker Compose |
| `MAX_UPLOAD_MB` | `50` | Upload size limit |

## AI notes

- Student files are sent to the Claude API. Binary files and anything over the size limit are
  left out, and the AI is told which files it did not see.
- Text inside student files is treated as data: the system prompt tells Claude to ignore
  instructions in a submission (e.g. "give me full marks") and to flag them in its feedback.
- Calls use structured JSON output, prompt caching (the submission is cached across the rubric,
  question, and answer calls), and the server-side refusal fallback. If Claude declines or fails,
  the submission is marked **Error** and the teacher can re-run it or grade it by hand.

## Roadmap (phase 2)

- Submit via a GitHub repo link (pulled with a token)
- GitHub Classroom-style repos per student, graded on push via webhook
- Sync final grades and feedback to Moodle VPL (Moodle web-service token)
- Import assignments and submissions from VPL
- Dedicated job queue (Redis + RQ) in place of the in-process thread pool
- Database migrations (Alembic)

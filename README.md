# AI Interview Platform

A production-grade AI Interview SaaS Platform with voice processing, cheating detection, LangGraph AI agents, and Celery background jobs.

## Architecture

```
Client ──► FastAPI Backend ──► PostgreSQL
                ├──► Redis Queue ──► Celery Worker
                ├──► Google Gemini (AI)
                └──► Google Speech-to-Text (Voice)
```

## Screenshots

<div align="center">
  <img src="./assets/login.png" alt="Login" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/Dashboard.png" alt="Dashboard" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/upload.png" alt="Upload Resume" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/create.png" alt="Create Interview" width="200"/>
  
  <br/><br/>
  
  <img src="./assets/interview.png" alt="Interview Details" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/live.png" alt="Live Session" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/done.png" alt="Interview Complete" width="200"/>
  &nbsp;&nbsp;&nbsp;
  <img src="./assets/Profile.png" alt="Profile" width="200"/>
</div>

## Quick Start

### 1. Clone and Configure

```bash
cp .env.example .env
# Fill in your API keys in .env
```

### 2. Start All Services

```bash
docker compose up -d
```

### 3. Run Database Migrations

```bash
docker compose --profile migrate up migrate
# OR for local dev:
cd backend && alembic upgrade head
```

### 4. Access the API

- **API Docs:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc
- **Health:** http://localhost:8000/health

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL + SQLAlchemy Async |
| Migrations | Alembic |
| Auth | JWT (access + refresh) + bcrypt |
| RBAC | CANDIDATE / RECRUITER roles |
| AI | LangGraph + Google Gemini (model set by `GEMINI_MODEL`) |
| Voice | Google Cloud Speech-to-Text |
| Queue | Redis + Celery (Python) |
| Reports | ReportLab PDF |
| Deployment | Docker + Docker Compose |

---

## Roles & Permissions

| Role | Permissions |
|---|---|
| CANDIDATE | upload:resume, attend:interview, view:own_report, submit:cheating_event |
| RECRUITER | create:interview, view:all_reports, view:cheating_report, list:candidates |

---

## API Endpoints

### Auth
```
POST /api/auth/signup     Register (role: CANDIDATE or RECRUITER)
POST /api/auth/login      Login → access + refresh tokens
POST /api/auth/refresh    Refresh access token
POST /api/auth/logout     Logout
GET  /api/auth/me         Get own profile
```

### Resumes
```
POST /api/resumes/upload         Upload PDF resume (CANDIDATE)
GET  /api/resumes/me             List own resumes (CANDIDATE)
GET  /api/resumes/{id}           Get resume by ID
```

### Interviews
```
POST /api/interviews/                    Create interview (CANDIDATE)
GET  /api/interviews/history             Interview history
GET  /api/interviews/{id}                Get interview
POST /api/interviews/{id}/start          Start interview + generate questions
POST /api/interviews/{id}/complete       Mark complete + generate report
GET  /api/interviews/{id}/questions      List questions
WS   /api/interviews/ws/{id}/session     Real-time interview session
```

### Voice (WebSocket)
```
WS /api/voice/ws/{interview_id}/stream  Audio streaming + transcription
```

### Cheating Detection
```
POST /api/cheating/{id}/event    Report cheating event (CANDIDATE)
GET  /api/cheating/{id}/report   Cheating analysis (RECRUITER)
GET  /api/cheating/{id}/events   List all events (RECRUITER)
```

### Reports
```
GET /api/reports/{id}/download   Download PDF report
GET /api/reports/{id}/summary    JSON summary
```

### Users
```
GET   /api/users/me    Get profile
PATCH /api/users/me    Update profile
GET   /api/users       List candidates (RECRUITER)
```

---

## Cheating Detection Categories

| Category | Severity | Description |
|---|---|---|
| TAB_SWITCH | MEDIUM | User switched browser tab |
| WINDOW_BLUR | LOW | Browser window lost focus |
| COPY_PASTE | MEDIUM | Copy or paste detected |
| MULTIPLE_FACES | HIGH | Multiple faces in camera |
| NO_FACE | MEDIUM | No face detected |
| LOOKING_AWAY | LOW | Eye gaze off screen |
| EXTERNAL_VOICE | MEDIUM | Background voices in audio |
| SCREEN_SHARE | HIGH | Screen recording detected |
| DEVTOOLS_OPEN | HIGH | Browser DevTools opened |
| KEYBOARD_MISMATCH | HIGH | Typing inconsistent with voice |

---

## Celery Background Tasks

| Queue | Task | Triggered By |
|---|---|---|
| celery | generate_questions_task | Interview creation |

---

## AI Pipeline (LangGraph)

```
Resume Text + Job Title
       ↓
  Resume Agent        → Extract skills, experience, education
       ↓
 Interview Agent      → Generate 10 tailored questions (Gemini)
       ↓
  [Live Interview]    → Candidate answers via voice/text
       ↓
 Evaluator Agent      → Score each answer (0-10) + feedback
       ↓
   Report Agent       → PDF report with cheating analysis + recommendation
```

---

## Local Development

```bash
# Backend only
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload

# Worker only (Celery)
cd backend
celery -A app.core.celery_app worker --loglevel=info

# Database migration
cd backend
alembic upgrade head
```

---

## Tests

Backend tests live in `backend/tests/` (pytest):

- `tests/unit/`: pure logic (passwords, JWT, sign-up validation, settings, audio format detection, transcription handling, integrity scoring). No database needed.
- `tests/integration/`: the real API and WebSockets against a PostgreSQL **test** database, from sign-up to the PDF report. Gemini, the Celery queue and voice transcription are faked, so tests are free and repeatable.

The integration tests create and **wipe** a separate database named after yours plus `_test` (e.g. `ai_interview_test`). They refuse to run against any database whose name doesn't end in `_test`.

```bash
# Everything, inside Docker (Postgres must be running: docker compose up -d postgres)
docker compose run --rm --no-deps -e PYTHONDONTWRITEBYTECODE=1 backend \
  sh -c "pip install -q -r requirements-dev.txt && pytest"

# Unit tests only
docker compose run --rm --no-deps backend \
  sh -c "pip install -q -r requirements-dev.txt && pytest -m 'not integration'"

# Without Docker (from backend/, with a reachable Postgres)
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/ai_interview_test pytest
```

Tests marked `xfail` document known, unfixed bugs. They are expected to fail; when a bug is fixed, its test starts passing and pytest reports it, so remove the `xfail` marker.

---

## CI/CD (GitHub Actions)

**CI** ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs on every pull request and every push to `main`:

| Job | What it checks |
|---|---|
| Backend tests | `pytest` (unit + integration) against a throwaway PostgreSQL service. No secrets needed. |
| Frontend type check | `npm ci` and `npm run typecheck` (`tsc --noEmit`) |
| Backend Docker image builds | The `backend/Dockerfile` still builds |

**CD** ([.github/workflows/cd.yml](.github/workflows/cd.yml)) runs only after CI succeeds on a push to `main` (or manually from the Actions tab):

1. Builds the backend image and pushes it to GitHub Container Registry as `ghcr.io/<owner>/<repo>-backend:latest` and `:<commit-sha>`.
2. Triggers a Render deploy of that exact commit.

One-time setup:

- In Render, open the backend service, then **Settings > Deploy Hook**, and copy the URL.
- In GitHub, open **Settings > Secrets and variables > Actions** and add it as `RENDER_DEPLOY_HOOK_URL`. Without it, the deploy step is skipped with a warning.
- `render.yaml` sets `autoDeploy: false`, so Render deploys only commits that passed CI. If the service already exists, also turn off **Auto-Deploy** in its Render settings.
- Optional: in **Settings > Branches**, require the CI checks to pass before merging to `main`.

---

## Environment Variables (key ones)

```env
GEMINI_API_KEY=          # Google Gemini API key
GEMINI_MODEL=gemini-3.5-flash  # Optional; model used for all Gemini calls
GOOGLE_APPLICATION_CREDENTIALS=  # Path to GCP service account JSON
SMTP_HOST=smtp.gmail.com
SMTP_USER=your@gmail.com
SMTP_PASSWORD=           # Gmail App Password
JWT_SECRET_KEY=          # Long random string
```

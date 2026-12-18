# CareerProof NP

**An Evidence-Aware NLP System for Job Readiness, Skill-Gap Analysis and CV Optimization.**

CareerProof NP compares a candidate's CV with one target internship or entry-level job description and reports, for every
requirement in that job, what the CV actually *proves*. It is built for fresh graduates in Nepal, whose strongest evidence is
usually academic and personal projects rather than years of employment.

It is not an ATS score checker. A skill listed in a Skills section is treated as a claim, not as proof. Each requirement is
linked to the exact CV text behind it and given one of four statuses:

| Status | Meaning |
|---|---|
| **Strongly Supported** | Concrete evidence: the skill is used in described work (a project, internship, job, hackathon). |
| **Partially Supported** | Some evidence, but indirect: a course or certificate, a brief mention, a related tool, or practical use that never names the skill. |
| **Claimed Only** | Listed or self-described, with no example. |
| **Missing** | Not found in the submitted CV. This does **not** mean the candidate lacks the ability. |

Gaps are then separated into **skill gaps** (develop it), **evidence gaps** (prove it) and **presentation gaps** (the
evidence is already there; show it), and turned into a prioritised plan and evidence-constrained CV suggestions.

---

## Features

- **Upload or paste**: PDF, DOCX or plain text CVs, with drag-and-drop, validation, upload progress, replace and remove.
- **Job description analysis**: required vs preferred, decided per clause ("SQL (PostgreSQL preferred)" makes only
  PostgreSQL optional); "Django or Flask" becomes one requirement with two accepted options; degrees, years of experience,
  named certifications and languages are recognised. Title and company are detected and editable.
- **Candidate profile**: contact details, education (level, field, institution, in progress or completed), skills listed vs
  shown elsewhere, academic and personal projects, internships, experience, certifications, coursework, training,
  achievements, hackathons, volunteering, languages, GitHub and portfolio links.
- **Skill normalisation**: nearly 200 skills (183 technical, 16 soft) with equivalent names and abbreviations (JS = JavaScript,
  OOPs = OOP), case-sensitive traps (Excel vs "excel in", LED vs led, Spring 2024 vs Spring Boot), and two relations kept
  apart: *implies* (a Django project uses Python) and *related* (MySQL is not PostgreSQL).
- **Evidence mapping and trace**: every piece of evidence is the exact CV sentence or bullet, its section, page and line,
  and whether it is direct, indirect or a keyword-only claim.
- **Explainable report**: overview counts, a transparent readiness index with its formula, requirement-by-requirement cards
  with filters, search and sorting, a three-column gap analysis, a prioritised checklist (saved in the browser), CV
  suggestions with before/after text and copy buttons, an annotated **evidence map** of the CV, and the extracted profile.
- **Evidence-constrained suggestions**: an automatic check rejects any suggestion that adds a skill the CV gives no grounds
  for, or a number the CV does not contain. Missing facts are left as `[placeholders]` for the candidate to fill truthfully.
- **Guest and registered access**: anyone can analyse **one CV** without an account (enforced on the server). Registered
  users can upload **multiple CVs**; every CV and report is saved to their account in **MongoDB**, where they can reopen,
  download, re-analyse against a new job, or delete it. Users can only ever reach their own records.
- **Dashboard interface**: a sidebar + top-bar dashboard with a score ring header, card grid (requirement evidence chart,
  top fixes, gaps to close, how the index adds up, what was read from the CV) and the detailed report tabs below.
- **Privacy**: files are processed in memory and never written to disk; logs contain no document text. Guest reports live
  only in the browser tab (session storage); only a one-way fingerprint of the guest's CV is stored, to enforce the limit.
- **Optional AI refinement** (off by default): with an Anthropic API key, Claude proposes requirements the lexicon missed.
  Each must quote the job description exactly or it is discarded. Evidence and classification stay deterministic.

---

## Quick start

Requirements: **Python 3.11+** (tested on 3.14) and **Node.js 18+** (tested on 24).

### 1. Backend

```bash
cd backend
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

macOS / Linux:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

### 2. Frontend

```bash
cd frontend
npm install
```

### 3a. Run for development (two terminals)

Terminal 1, the API on http://127.0.0.1:8000 (Windows path shown; use `.venv/bin/python` elsewhere). Without
`MONGODB_URI` it uses a temporary in-memory database (from `mongomock` in `requirements-dev.txt`), so accounts and saved
CVs work locally but are lost when the server stops. Put a real `MONGODB_URI` in `backend/.env` to keep them:

```bash
cd backend
.venv\Scripts\python -m careerproof --reload
```

Terminal 2, the web app on http://localhost:5173 (it proxies `/api` to the backend):

```bash
cd frontend
npm run dev
```

### 3b. Run as a single server (production build)

```bash
cd frontend
npm run build
```

```bash
cd backend
.venv\Scripts\python -m careerproof
```

Then open http://127.0.0.1:8000. FastAPI serves the built frontend from `frontend/dist` and the API under `/api`.
Interactive API docs: http://127.0.0.1:8000/api/docs.

### 3c. Deploy to Vercel

**Can everything run on Vercel? Yes.** The NLP pipeline is pure Python (FastAPI, pypdf, python-docx, a JSON skill
lexicon, no ML models or system packages), so it fits comfortably in a Vercel Python Function. The React app is served
from Vercel's CDN and the FastAPI backend (NLP + accounts) runs as one function. No separate backend host is needed.
The only external service is **MongoDB** (MongoDB Atlas recommended), because Vercel functions have no persistent disk.

**If you have downloaded this project as a ZIP**

Run this command from the project folder on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\package-for-vercel.ps1
```

The script creates `careerproof-vercel.zip` beside the project folder and excludes `node_modules`, `frontend/dist`,
`.venv`, `.git`, `.env` files and test caches. Vercel does not deploy a ZIP archive directly. Unzip the package and
deploy the extracted project folder. GitHub import is recommended; as a ZIP workflow, use:

```powershell
cd C:\path\to\careerproof-vercel
npx vercel deploy --prod
```

Set `MONGODB_URI` and `CAREERPROOF_AUTH_SECRET` in the Vercel project environment before production use. Never put real
credentials in the ZIP or in `.env.example`.

**1. Create the database (MongoDB Atlas, free tier is enough)**

1. Create a cluster at https://cloud.mongodb.com. Choose the **AWS Mumbai (ap-south-1)** region so it sits next to the
   Vercel function region (`bom1`).
2. **Database Access** → add a database user with a strong password (role: *Read and write to any database*, or scoped to
   the `careerproof` database).
3. **Network Access** → add `0.0.0.0/0`. Vercel functions do not have fixed outbound IPs, so Atlas cannot allow-list them
   individually (alternatively, install the official *MongoDB Atlas* integration from the Vercel Marketplace, which sets
   `MONGODB_URI` for you).
4. **Connect → Drivers** → copy the `mongodb+srv://...` connection string and put the user's password in it.

Collections and indexes (`users`, `cvs`, `analyses`, `guests`) are created automatically on first use.

**2. Create the Vercel project**

1. Push the repository to GitHub (or GitLab / Bitbucket).
2. In Vercel, **Add New → Project** and import the repository. Leave **Root Directory** empty: in this repository
   `vercel.json`, `main.py` and `pyproject.toml` are at the repository root.
   Vercel then reads `vercel.json` and `pyproject.toml`, so no build settings need changing: the framework preset is
   **FastAPI**, the build command builds the frontend, and Python 3.14 comes from `.python-version`.
3. **Settings → Environment Variables** (Production, and Preview if you use preview deployments):

   | Name | Required | Value |
   |---|---|---|
   | `MONGODB_URI` | **Yes** | The Atlas connection string from step 1. |
   | `CAREERPROOF_AUTH_SECRET` | **Yes** | A long random string: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Signs login and guest cookies. |
   | `MONGODB_DB` | No | Database name (default `careerproof`). Use a different name for Preview to keep test data apart. |
   | `CAREERPROOF_MAX_CVS_PER_USER` | No | CVs per account (default 20). |
   | `CAREERPROOF_GUEST_IP_LIMIT` | No | `1` to also tie the guest limit to the client IP (default off). |
   | `BLOB_READ_WRITE_TOKEN` | For CVs over 4 MB | Added automatically when a Vercel Blob store is connected (see below). |
   | `CAREERPROOF_LLM_PROVIDER`, `ANTHROPIC_API_KEY` | No | Optional AI requirement check. |

4. Deploy. Check `https://<your-app>.vercel.app/api/health` (`"status": "ok"`, `"database": {"mode": "mongodb"}`), then
   register an account and run an analysis.

Or from a terminal with the [Vercel CLI](https://vercel.com/docs/cli), in the repository root (where `vercel.json`
is):

```bash
npx vercel env add MONGODB_URI
npx vercel env add CAREERPROOF_AUTH_SECRET
npx vercel deploy --prod
```

If `MONGODB_URI` or `CAREERPROOF_AUTH_SECRET` is missing on Vercel, the site still loads and the sample still works, but
analysing a real CV and logging in return a clear `503` error instead of silently running without the guest limit or
without saving accounts.

What the configuration does:

| File | Purpose |
|---|---|
| `main.py` | Entry point Vercel detects. It adds `backend/` to the import path and exposes the FastAPI `app`. |
| `pyproject.toml` | Runtime dependencies for the function (including `pymongo`; no uvicorn, mongomock or test tools), and `[tool.vercel.fastapi.static] cdn = true` so the built frontend is promoted to the CDN even though the app has middleware. |
| `.python-version` | Python 3.14, the version the test suite runs on. |
| `vercel.json` | FastAPI preset; builds the frontend (`npm ci` + `npm run build` in `frontend/`); runs the function in **`bom1` (Mumbai)**, the closest Vercel region to Nepal; a 60-second limit for the optional AI call; trims tests, sources and samples from the function bundle; caches hashed `/assets/*` files for a year; and sets a strict Content-Security-Policy and security headers on pages. |
| `.vercelignore` | Keeps local virtualenvs, `.env` files, `node_modules`, build output and zip files out of CLI uploads. |

Vercel-specific behaviour:

- **CV files up to 12 MB, through Vercel Blob.** Vercel Functions reject request bodies over 4.5 MB, so a CV up to 4 MB
  is sent directly, and a larger one (up to 12 MB) is uploaded from the browser straight to **Vercel Blob**:
  1. The browser asks `POST /api/uploads/token` for a short-lived token (10 minutes) that allows exactly one upload, to a
     random path under `cv-uploads/`, of a PDF, DOCX or TXT file, up to 12 MB.
  2. The browser uploads the file to Blob with that token, then sends only the blob URL to `/api/analyze`.
  3. The server accepts only URLs in this project's own Blob store, downloads the file (size-capped), deletes it from
     Blob straight away, and analyses it like any upload. Guest CVs are not kept; registered users' CVs are saved to
     MongoDB as before (12 MB fits inside MongoDB's 16 MB document limit).

  To enable it: in Vercel, **Storage → Create → Blob**, choose **Private** access and connect the store to the project
  (Production and Preview). That adds `BLOB_READ_WRITE_TOKEN`; redeploy afterwards. Without a Blob store the site still
  works, with a 4 MB upload limit. Locally there is no 4.5 MB limit, so 12 MB files are sent directly.
- **Pages and assets come from the CDN.** The function handles `/api/*`. `/report`, `/cvs`, `/reports`, `/login` and other
  app routes fall back to `index.html`.
- **Progress streaming works.** Vercel Python functions support streamed responses, so `/api/analyze/stream` reports each stage
  as it finishes.
- **One MongoDB client per function instance** is created lazily and reused across invocations (small pool, 6-second
  timeouts), which is the recommended pattern for serverless functions.
- **Cookies are `Secure`, `HttpOnly` and `SameSite=Lax`** on Vercel. Nothing secret is stored in JavaScript.
- **No analytics or tracking scripts are added.** Vercel Web Analytics and Speed Insights are left off to keep the privacy
  promise; enable them in the dashboard only if you also update the privacy text.

### Try it

Click **Try a sample** on the home page to load a fictional CV and job description, or upload one of the files in
[`samples/`](samples/) (`sample_cv_aarati_shrestha.pdf` / `.docx` with `sample_job_description.txt`). The sample runs through
the same pipeline as a real upload and is labelled "Sample data (fictional)" in the report.

---

## Tests and checks

```bash
cd backend
.venv\Scripts\python -m pytest
```

```bash
cd frontend
npm test
```

```bash
cd frontend
npm run build
```

Results at the time of writing: **134 backend tests passed** (including account and guest-limit coverage), **10 frontend tests
passed**, type-check and production build passed. `backend/tests/test_accounts.py` covers registration and login, the
guest one-CV limit (and that re-using the same CV is allowed), saved CVs and reports, the per-account CV limit, forged
cookies, deployments without a database, and that one user can never read, download, change or delete another user's
records. `backend/tests/test_vercel.py` checks the Vercel entry point, the frontend fallback, the 4 MB direct / 12 MB total upload limits and that the
deployment pins in `pyproject.toml` match `backend/requirements.txt`. The backend tests cover the five evidence cases from the project brief, plus normalisation traps, clause-level
priority, alternatives, soft skills, degrees, experience, certifications, languages, PDF/DOCX/scanned/encrypted/corrupt/oversized uploads, API
validation and streaming, "logs never contain CV text", the no-fabrication guard on every suggestion, and the optional LLM
layer (missing credentials, provider failure, fabricated quotes, malformed output). `backend/tests/test_blob.py` covers
large uploads: the upload token matches the format of the official `@vercel/blob` library, only this project's own Blob
store is ever fetched (other hosts, stores, paths and URL tricks are refused), size caps, deleting the blob after
analysis, the guest limit, and saving large CVs for registered users.

---

## Configuration

Copy `backend/.env.example` to `backend/.env` or set environment variables. `MONGODB_URI` and
`CAREERPROOF_AUTH_SECRET` are required in deployments (see "Deploy to Vercel"); everything else is optional.

| Variable | Default | Purpose |
|---|---|---|
| `MONGODB_URI` | (unset) | MongoDB connection string. Unset locally: temporary in-memory database. |
| `MONGODB_DB` | `careerproof` | Database name. |
| `CAREERPROOF_AUTH_SECRET` | (random per process locally) | Secret that signs login and guest cookies. |
| `CAREERPROOF_SESSION_DAYS` | `14` | How long a login lasts. |
| `CAREERPROOF_MAX_CVS_PER_USER` | `20` | CVs a registered account can keep. |
| `CAREERPROOF_GUEST_IP_LIMIT` | `0` | `1` also ties the guest one-CV limit to a keyed hash of the client IP. |
| `CAREERPROOF_COOKIE_SECURE` | `1` on Vercel | Mark cookies `Secure` (HTTPS only). |
| `CAREERPROOF_REQUIRE_DB` | `1` on Vercel | Refuse the in-memory fallback. |
| `CAREERPROOF_LLM_PROVIDER` | (unset) | Set to `anthropic` to enable the optional AI requirement check. |
| `ANTHROPIC_API_KEY` | (unset) | Key for the AI step. Read on the server only; never sent to the browser. |
| `CAREERPROOF_LLM_MODEL` | `claude-opus-5-5` | Claude model used for the AI step. |
| `CAREERPROOF_LLM_TIMEOUT` | `45` | Seconds before the AI step gives up (the baseline result is used). |
| `CAREERPROOF_MAX_UPLOAD_MB` | `12` | Maximum CV file size. On Vercel, files over 4 MB need a Vercel Blob store. |
| `BLOB_READ_WRITE_TOKEN` | (unset) | Vercel Blob token, added by Vercel when a Blob store is connected. Enables uploads over 4 MB on Vercel. |
| `CAREERPROOF_BLOB_ACCESS` | `private` | Access type of the Blob store (`private` or `public`); must match the store. |
| `CAREERPROOF_MAX_PDF_PAGES` | `15` | Maximum PDF pages. |
| `CAREERPROOF_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Browser origins allowed to call the API (CORS). |
| `CAREERPROOF_FRONTEND_DIST` | `frontend/dist` | Where the built frontend is served from. |

Without any of these, the full baseline analysis, accounts and the guest limit run locally with no external calls
(accounts are kept in memory until the server stops). The AI step, when enabled, uses
Claude's structured JSON output and the server-side refusal fallback (`fallbacks="default"`); it sends **only the job
description**, never the CV.

---

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Status, limits, pipeline stages and whether the AI step is configured. |
| `POST` | `/api/job/preview` | JSON `{text}` → detected title, company and requirement names. |
| `GET` | `/api/demo` | The fictional sample CV and job description. |
| `POST` | `/api/analyze` | Multipart: `cv_file` (PDF/DOCX/TXT) **or** `cv_text` **or** `cv_id` (a saved CV, logged-in users), `job_description`, optional `job_title`, `company`, `demo`. Returns the full report as JSON. |
| `POST` | `/api/analyze/stream` | Same input. Streams NDJSON: one `stage` event as each pipeline stage finishes, then `result` (with `saved: {analysis_id, cv_id}` for logged-in users) or `error`. |
| `GET` | `/api/auth/session` | The current user (or `null`) and the guest's one-CV status. |
| `POST` | `/api/auth/register` | JSON `{name, email, password}`. Creates the account and sets the session cookie. |
| `POST` | `/api/auth/login` | JSON `{email, password}`. Sets the session cookie. |
| `POST` | `/api/auth/logout` | Clears the session cookie. |
| `GET` | `/api/cvs` | The user's saved CVs. |
| `GET` | `/api/cvs/{id}` | One saved CV and its reports. |
| `GET` | `/api/cvs/{id}/file` | Download the original file (or the pasted text). |
| `DELETE` | `/api/cvs/{id}` | Delete a CV and its reports. |
| `GET` | `/api/analyses` | The user's saved reports (summaries), optionally `?cv_id=`. |
| `GET` | `/api/analyses/{id}` | One saved report in full. |
| `PATCH` | `/api/analyses/{id}/job` | JSON `{title, company}`: correct the job title/company of a saved report. |
| `DELETE` | `/api/analyses/{id}` | Delete a saved report. |

Account endpoints return `401 login_required` for guests. Every CV and report lookup is filtered by the signed-in
user's id, so another user's id returns `404`.

Errors are JSON `{"error": {"code", "message"}}` with codes such as `cv_required`, `job_description_required`,
`job_description_too_short`, `unsupported_file`, `legacy_doc`, `no_text_layer` (scanned PDF), `encrypted_pdf`,
`unreadable_pdf`, `file_too_large`, `too_many_pages`, `cv_too_short`, `no_requirements_found`, `guest_limit_reached`
(403), `login_required` (401), `cv_limit_reached` (409), `email_taken` (409), `invalid_credentials` (401) and
`database_unavailable` (503).

---

## Architecture

```
careerproof-np/
├── main.py, pyproject.toml,        Vercel deployment (see "Deploy to Vercel")
│   vercel.json, .python-version, .vercelignore
├── backend/
│   ├── careerproof/
│   │   ├── api/app.py              HTTP API, upload limits, streaming, static frontend
│   │   ├── api/accounts.py         Auth, saved CVs/reports endpoints, guest one-CV rule
│   │   ├── auth.py                 Password hashing (PBKDF2) and signed HttpOnly cookies
│   │   ├── db.py                   MongoDB store (users, cvs, analyses, guests), all queries scoped by user id
│   │   ├── models.py               Typed data models (CandidateProfile, JobRequirement, EvidenceItem, RequirementEvaluation, ...)
│   │   ├── config.py               Settings from environment variables
│   │   ├── nlp/
│   │   │   ├── text.py             Cleaning, tokenising, Porter stemmer, sentence splitting, TF-IDF
│   │   │   ├── lexicon.py          Section headings, action verbs, weak phrasing, self-description
│   │   │   └── education.py        Degree levels and fields (Nepali and international naming)
│   │   ├── data/
│   │   │   ├── skills_taxonomy.json   183 technical skills: aliases, implies, related
│   │   │   └── soft_skills.json       16 soft skills: phrases and activity cues
│   │   ├── pipeline/
│   │   │   ├── documents.py        Stage 2  PDF / DOCX / text extraction, scanned-PDF detection, line repair
│   │   │   ├── structure.py        Stage 2  Sections, entries (one project, one job) and addressable segments
│   │   │   ├── profile.py          Stage 3  Candidate profile extraction
│   │   │   ├── requirements.py     Stage 4  Job requirement extraction, priorities, alternatives, title/company
│   │   │   ├── normalization.py    Stage 5  Skill and entity normalisation
│   │   │   ├── evidence.py         Stage 6  Evidence mapping and grading
│   │   │   ├── classification.py   Stage 7  The four statuses
│   │   │   ├── gaps.py             Stage 8  Skill / evidence / presentation gaps
│   │   │   ├── recommendations.py  Stage 9  Prioritised actions
│   │   │   ├── optimization.py     Stage 10 Evidence-constrained CV suggestions and the no-fabrication guard
│   │   │   ├── report.py           Stage 11 Summary and readiness index
│   │   │   └── orchestrator.py     Runs the stages and emits real progress events
│   │   ├── llm/                    Optional provider abstraction (Anthropic) and validated requirement refinement
│   │   └── samples/                Fictional demo CV and job description
│   ├── tests/                      pytest suite (fixtures are generated in code)
│   └── scripts/make_samples.py     Regenerates samples/ (PDF, DOCX)
├── frontend/
│   └── src/
│       ├── api/                    Typed client (XHR upload progress + NDJSON stream) and types mirroring models.py
│       ├── state/AnalysisContext   Form state, analysis run, report persistence (session storage)
│       ├── state/AuthContext       Current user / guest status (mirrors /api/auth/session)
│       ├── components/             Top bar, sidebar, footer, analyzer, charts (ring, status bars), badges, dialogs
│       ├── pages/                  Dashboard home, report, login/register, My CVs, Saved reports, not found
│       └── report/                 Overview, requirements, evidence trace, gaps, action plan, suggestions, evidence map, profile
├── docs/methodology.md             How every decision is made
└── samples/                        Sample CV (PDF, DOCX) and job description for manual testing
```

The backend is Python (FastAPI, pypdf, python-docx) because the analysis is NLP. The frontend is React + TypeScript (Vite),
with hand-written CSS: `global.css` (design tokens, report components) and `dashboard.css` (the sidebar dashboard shell,
glass panels, icon tiles and charts). The four status colours always come with an icon and label. See [docs/methodology.md](docs/methodology.md) for the analysis rules.

---

## Privacy

- Uploads are read into memory (the multipart spool threshold is raised above the upload limit so files never go to a
  temporary file), analysed, and discarded when the request ends.
- File type is checked from the bytes, not the file name. ZIP-bomb style DOCX files, oversized bodies and long PDFs are refused.
- Server logs record type, size, counts and timings only. A test asserts that CV text never appears in the logs.
- API responses are sent with `Cache-Control: no-store`.
- **Guests:** the report, including excerpts of the CV, is stored only in the browser's session storage; checklist progress
  in local storage. **Clear report** removes both. The server keeps only a random guest id (in a signed cookie) and a
  SHA-256 fingerprint of the guest's CV text, which is what enforces the one-CV limit.
- **Registered users:** the uploaded CV file (or pasted text) and each report are stored in MongoDB under the user's
  account and can be deleted from **My CVs** / **Saved reports**. Passwords are stored only as salted PBKDF2-SHA256 hashes.
- **Guest limit honesty:** the limit is tied to a signed cookie. Clearing cookies or using another browser creates a new
  guest; enabling `CAREERPROOF_GUEST_IP_LIMIT=1` makes that harder at the cost of blocking people who share a public IP.

---

## Known limitations

- **No OCR.** Scanned or image-only PDFs are rejected with a clear message.
- **English only**, and multi-column PDF layouts may be read out of order (pypdf text order).
- **Lexicon coverage.** Skills outside the 199-skill lexicon are matched by shared content words and marked as lower
  confidence. Domain coverage is strongest for IT, data, design, business and office roles.
- **Heuristic structure detection.** Unusual headings or CVs without headings are handled (with a warning), but evidence
  types are then inferred from sentence content.
- **Soft skills** are inferred from activity phrases ("led a team of 4", "presented the findings to..."); this is a signal,
  not a judgement of character.
- **No semantic embeddings.** Similarity is lexical (aliases, stems, TF-IDF overlap). A neural embedding model was left
  out deliberately to keep the system local, fast and explainable; it is a documented extension.
- **Certification recommendations** are limited to certifications the job description itself names. There is no
  certification catalogue, so no providers, courses or prices are suggested (see the project definition's scope boundary).
- The readiness index is a transparent summary of evidence coverage. It is not an ATS score and does not predict hiring.

---

## Project definition coverage

| Criterion | Status |
|---|---|
| Upload a CV (PDF, DOCX) or paste text | Done |
| Paste a target job description; detect and edit title and company | Done |
| Extract CV content, sections, bullets, page and line numbers | Done |
| Extract required and preferred job requirements with their context | Done |
| Structure candidate information into categories (projects as first-class evidence) | Done |
| Normalise skills, abbreviations and synonyms without merging related technologies | Done |
| Map each requirement to actual CV evidence | Done |
| Four evidence classifications, consistently applied | Done |
| Distinguish skill gaps, evidence gaps and presentation gaps | Done |
| Prioritised recommendations (highlight → strengthen → wording → develop → named certifications) | Done |
| Evidence-constrained CV optimisation, with an automatic no-fabrication check | Done |
| Evidence trace for every classification | Done (requirement cards and the evidence map) |
| Readable, responsive, interactive dashboard | Done (checked at 1366 px and 375 px) |
| Graceful handling of invalid, empty, scanned, encrypted, oversized and unsupported documents | Done |
| Clean white, Enhancv-inspired design with a distinct identity | Done |
| Runs with documented commands; tests and build executed | Done |
| Vercel deployment (CDN frontend, Python function in Mumbai, 12 MB uploads through Vercel Blob, caching and security headers) | Configured and checked locally through the same entry point; **not yet deployed to a Vercel account** |
| Optional LLM integration with provider abstraction, validation and fallback | Done, but **not tested against the live API** (no key was available); covered by tests with a fake provider |
| Certification recommendation from a reliable external source | Not implemented by design: only JD-named certifications |

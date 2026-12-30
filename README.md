# GradeOps

**AI-powered exam grading system with a TA review dashboard.**

GradeOps automates the grading of handwritten or scanned exam submissions using an LLM pipeline, and surfaces results in a structured review interface for instructors and teaching assistants.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Environment Variables](#environment-variables)
  - [Running with Docker](#running-with-docker)
  - [Running Locally](#running-locally)
- [Grading Pipeline](#grading-pipeline)
- [API Reference](#api-reference)
- [Database Migrations](#database-migrations)
- [OCR Service](#ocr-service)
- [Contributing](#contributing)

---

## Overview

GradeOps is a full-stack web application that lets instructors upload exam PDFs, define rubrics, and trigger an AI grading pipeline. Teaching assistants can then review, approve, or override AI-generated grades through a dedicated queue interface. Final grades can be exported in bulk.

---

## Architecture

```
┌─────────────────┐     ┌──────────────────────┐     ┌─────────────────┐
│   React Client  │────▶│  FastAPI Backend      │────▶│  Supabase       │
│   (Vite + TW)   │     │  (Python 3.11+)       │     │  (Postgres +    │
│                 │     │                      │     │   Storage)      │
└─────────────────┘     │  ┌────────────────┐  │     └─────────────────┘
                        │  │ LangGraph      │  │
                        │  │ Grading        │  │     ┌─────────────────┐
                        │  │ Pipeline       │──┼────▶│  LLM Provider   │
                        │  └────────────────┘  │     │  Groq (free) /  │
                        │                      │     │  Claude         │
                        └──────────────────────┘     └─────────────────┘
                                   │
                                   ▼
                        ┌──────────────────────┐
                        │  OCR Microservice    │
                        │  (FastAPI, port 8001)│
                        └──────────────────────┘
```

---

## Features

- **Exam management** — upload exam PDFs and organise by course
- **Rubric builder** — define question-level criteria and maximum marks
- **Answer splitting** — reads the uploaded PDF and cuts it into one answer per question when the answers are numbered like the rubric (`Q1`, `Q2`, …); otherwise the whole paper is graded as one answer
- **AI grading pipeline** — LangGraph graph that preprocesses, grades, scores confidence, justifies, and checks for plagiarism
- **Handwriting OCR** — free engine that runs on your own machine, or optionally Claude
- **Multi-provider LLM support** — Groq (free plan) by default, with Anthropic (Claude) as an optional paid fallback
- **TA review queue** — approve or override AI grades with keyboard shortcuts and inline image preview
- **Plagiarism detection** — semantic similarity check using vector embeddings (pgvector)
- **Text correction** — TAs can fix what the OCR misread and have the AI grade the answer again
- **Accuracy check** — compare the AI's marks with a teacher's blind marks (export page)
- **Grade export** — bulk CSV export of all grades with their review status
- **Role-based access control** — Instructor and TA roles with protected routes
- **Dark mode** — full UI dark mode support

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 19, Vite, Tailwind CSS 4, Zustand, TanStack Query, React Router 7 |
| Backend | FastAPI, SQLAlchemy 2, LangGraph, LangChain |
| LLM | Groq `openai/gpt-oss-120b` (default) · Anthropic Claude (optional) |
| Database | PostgreSQL via Supabase (with pgvector extension) |
| Storage | Supabase Storage (exam PDFs + answer images) |
| Auth | JWT (PyJWT + bcrypt) |
| OCR | Standalone FastAPI microservice: PP-OCRv6 through RapidOCR (default) or Claude (optional) |
| Containerisation | Docker + Docker Compose |

---

## Project Structure

```
gradeOps-new/
├── client/                     # React frontend
│   ├── src/
│   │   ├── api/                # Axios API clients
│   │   ├── components/         # Shared UI components
│   │   │   ├── dashboard/      # Grade review UI (ReviewCard, AnswerImagePane, etc.)
│   │   │   └── ui/             # Primitives (Button, Modal, Sidebar, etc.)
│   │   ├── hooks/              # Custom hooks (useWebSocket, useGradeQueue, etc.)
│   │   ├── pages/              # Route-level pages
│   │   │   ├── Dashboard.jsx
│   │   │   ├── ExamUpload.jsx
│   │   │   ├── GradeExport.jsx
│   │   │   ├── Login.jsx
│   │   │   ├── ReviewQueue.jsx
│   │   │   └── RubricSetup.jsx
│   │   └── store/              # Zustand state (auth, exam, grade)
│   └── package.json
│
├── server/                     # FastAPI backend
│   ├── main.py                 # App entry point, pipeline worker loop
│   ├── app/
│   │   ├── api/routes/         # REST endpoints (auth, exams, grades, etc.)
│   │   ├── core/               # Config, Supabase client, security, deps
│   │   ├── models/             # SQLAlchemy ORM models
│   │   ├── pipeline/           # LangGraph grading graph
│   │   │   ├── graph.py        # Graph definition
│   │   │   ├── nodes/          # preprocessor, grader, confidence, justifier,
│   │   │   │                   #   plagiarism, output
│   │   │   ├── prompts/        # Grading & justification prompt templates
│   │   │   └── state.py        # GradeState TypedDict
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   └── services/           # Business logic (grade, exam, submission, etc.)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── ocr-service/                # Standalone OCR microservice
│   ├── app.py                  # FastAPI app (POST /infer)
│   ├── inference.py            # PP-OCRv6 engine, chooses the engine
│   ├── claude_engine.py        # Optional Claude engine
│   └── requirements.txt
│
└── supabase/
    ├── migrations/             # Ordered SQL migrations (001–012)
    └── seed.sql
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- Docker & Docker Compose (recommended)
- A [Supabase](https://supabase.com) project with:
  - PostgreSQL database
  - Storage buckets: `exam-pdfs` and `answer-images`
  - `pgvector` extension enabled (migration `001_pgvector.sql`)

---

### Environment Variables

```bash
cd server
cp .env.example .env
```

Then fill in `.env`; every setting is explained there. You need:

| Setting | What it is |
|---|---|
| `DATABASE_URL` | Postgres connection string of the Supabase project |
| `SUPABASE_URL`, `SUPABASE_KEY` | Project address and **service role** key |
| `SECRET_KEY` | Long random text that signs the logins |
| `GROQ_API_KEY` | Free key from [console.groq.com](https://console.groq.com) for the grading |

Groq's free plan limits requests and tokens per minute and per day. When a minute limit is reached the pipeline waits; when the daily limit is reached the job fails with a message and can be started again later.

**Set up the database and storage** (also after every update that adds a migration, it is safe to repeat):

```bash
python setup_db.py          # runs supabase/migrations/*.sql in order
python create_buckets.py    # creates the two storage buckets
```

These need the Python packages from "Running Locally" below.

---

### Running with Docker

```bash
cd server
docker compose up --build
```

This starts the API and the OCR service. The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

---

### Running Locally

**Backend**

```bash
cd server
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

**Frontend**

```bash
cd client
npm install
npm run dev
```

The client will start on `http://localhost:5173`.

**OCR Service**

```bash
cd ocr-service
pip install -r requirements.txt
uvicorn app:app --port 8001
```

The first grading run also downloads the small embedding model for the plagiarism check.

---

## Grading Pipeline

The AI grading pipeline is built with **LangGraph** and runs as a background worker inside the FastAPI process. The graph executes the following nodes in order:

```
preprocess → grade → confidence ──(needs re-eval?)──▶ grade (loop)
                                  │
                                  └──▶ justify → plagiarism → output
```

| Node | Responsibility |
|------|---------------|
| `preprocessor` | Cleans the OCR text; sends unreadable or doubtful answers to manual review |
| `grader` | Sends the answer and its rubric criteria to the LLM; marks are limited to the rubric |
| `confidence` | Evaluates LLM confidence; triggers re-evaluation if below threshold |
| `justifier` | Generates a human-readable justification for the awarded marks |
| `plagiarism` | Computes semantic embedding similarity against other submissions |
| `output` | Final confidence: the lower one of LLM and OCR |

Before the graph runs, the worker downloads the PDF, reads each page with the OCR service and stores one answer per question. Afterwards it saves the grades.

Jobs are polled from a `pipeline_jobs` table every 1.5 seconds.

---

## API Reference

Interactive Swagger docs are available at `/docs` when the server is running.

| Resource | Base Path |
|----------|-----------|
| Auth | `/api/auth` |
| Exams | `/api/exams` |
| Rubrics | `/api/rubrics` |
| Submissions | `/api/submissions` |
| Answer Regions | `/api/answer-regions` |
| Grades | `/api/grades` |
| Pipeline | `/api/pipeline` |
| Export | `/api/export` |
| Accuracy | `/api/accuracy` |
| Health | `/health` |

---

## Database Migrations

Migrations are plain SQL files in `supabase/migrations/` and are run in numbered order by `python setup_db.py` (or paste them into the Supabase SQL editor).

```
001_pgvector.sql            — Enable pgvector extension
002_users.sql               — Users table
003_exams.sql               — Exams table
004_rubrics.sql             — Rubrics table
005_submissions.sql         — Submissions table
006_answer_regions.sql      — Answer regions table
007_grades.sql              — Grades table
008_pipeline_jobs_and_grade_audit.sql
009_fix_users_rls.sql
010_add_password_hash_to_users.sql
011_ocr_confidence_and_access.sql — OCR confidence, exam description, closes the users table to the public API
012_text_correction.sql — keeps the first OCR text when a TA corrects it
```

---

## Checking the Accuracy

1. Grade an exam, then open **Export Grades** and download the marking sheet (CSV).
2. A teacher fills in `teacher_marks` from the original papers. The AI's marks are left out of the sheet on purpose, so they do not influence the teacher. Rows can stay empty, but mark at least 30 answers, picked at random.
3. Upload the sheet. The page shows how often the AI gave the same mark or was within one mark, the average difference, whether it is stricter or more generous, and the answers that differ most.

The comparison uses the marks the AI gave before any TA override. Answers that went to a TA without AI marks are not included. Nothing from the sheet is stored.

---

## OCR Service

The OCR microservice is a separate FastAPI app on port `8001`. It has two engines:

| Engine | Setting | Cost |
|---|---|---|
| PP-OCRv6 (default) | `OCR_ENGINE=local` | Free, runs on the CPU, pages stay on your machine |
| Claude (optional) | `OCR_ENGINE=claude` + `ANTHROPIC_API_KEY` | Billed per page, pages are sent to Anthropic |

If Claude cannot be used, the service falls back to the local engine. See [ocr-service/README.md](ocr-service/README.md) for the endpoint, all settings and measured accuracy.

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/your-feature`)
3. Commit your changes (`git commit -m 'Add your feature'`)
4. Push to the branch (`git push origin feature/your-feature`)
5. Open a Pull Request

Please run `black` and `flake8` on backend changes, and `eslint` on frontend changes before submitting.

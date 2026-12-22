# Scripts — Every step deserves a mark.

**Scripts** is an AI-assisted examination management, handwritten answer sheet evaluation, and academic performance analytics platform built for CBSE Class 12 tuition students and teachers.

## Architecture

- **Frontend (`frontend/`)**: Next.js 15 App Router, TypeScript, Tailwind CSS, Motion, GSAP, Recharts, KaTeX, TanStack Query, Supabase SSR Auth.
- **Backend (`backend/`)**: Python FastAPI, Pydantic, Supabase Python SDK, OpenCV, Pillow, SymPy (restricted symbolic math validation), PyMuPDF, Celery + Redis, Google GenAI SDK (`google-genai`).
- **Database & Storage (`supabase/migrations/`)**: PostgreSQL with Row Level Security (RLS) across all tables and 5 private storage buckets (`question-papers`, `answer-banks`, `student-submissions`, `processed-pages`, `evaluated-papers`).

## Local Development

### 1. Supabase Setup
Run the SQL migrations in `supabase/migrations/0001_initial_schema.sql` and `supabase/migrations/0002_rls_and_storage.sql` against your Supabase project.

### 2. Backend & Worker
```bash
cd backend
cp .env.example .env
# Fill SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, GEMINI_API_KEY, REDIS_URL
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Start Redis and Celery worker (or use `docker compose up`):
```bash
celery -A app.workers.celery_app worker --loglevel=info --concurrency=4
```

### 3. Frontend
```bash
cd frontend
cp .env.example .env.local
# Fill NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, NEXT_PUBLIC_API_URL
npm install
npm run dev
```

### 4. Development Demo Mode
To explore the UI with clearly labelled synthetic CBSE Class 12 data without Supabase/AI credentials, set `ENABLE_DEMO_MODE=true` in `backend/.env` and `NEXT_PUBLIC_ENABLE_DEMO_MODE=true` in `frontend/.env.local` (never enable in production).

## Automated Tests

```bash
# Backend unit & API tests
cd backend
pytest -v

# Frontend TypeScript & production build
cd frontend
npm run typecheck
npm run build
```

## Deployment
- **Frontend**: Deploy `frontend/` to Vercel using `frontend/vercel.json`.
- **Backend & Worker**: Deploy to Render using `render.yaml` (FastAPI web service, Celery worker, managed Redis).
- **Database & Storage**: Supabase PostgreSQL + Auth + Private Storage.

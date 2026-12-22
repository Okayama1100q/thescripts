# BACKEND AUDIT — Scripts

## 1. Configured Connections & URLs
- **Frontend (Student & Teacher/Admin)**: `http://localhost:3000` (`NEXT_PUBLIC_APP_URL`)
- **Backend API**: `http://localhost:8000` (`NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`)
- **Supabase Project URL**: `https://pxhdbvdgekgheyvvmklg.supabase.co`
- **Database Direct URL (`DATABASE_URL`)**: Not configured in `backend/.env` (REST/Admin access via `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`).
- **Redis URL**: `redis://localhost:6379/0` (not running locally; `/health/worker` returns `503`).

## 2. Credential Presence (Values Redacted)
- `NEXT_PUBLIC_SUPABASE_URL` / `SUPABASE_URL`: Present (aligned on `https://pxhdbvdgekgheyvvmklg.supabase.co`)
- `NEXT_PUBLIC_SUPABASE_ANON_KEY` / `SUPABASE_ANON_KEY`: Present (publishable key)
- `SUPABASE_SERVICE_ROLE_KEY`: Present (backend-only; never exposed to `frontend/`)
- `SUPABASE_JWT_SECRET`: Present (backend-only)
- `GEMINI_API_KEY`: Present (backend-only; `/health/ai` returns `200 healthy`)
- `ENABLE_DEMO_MODE` / `NEXT_PUBLIC_ENABLE_DEMO_MODE`: `false`

## 3. Supabase Client Separation
1. **Browser Authentication**: `frontend/src/lib/supabase.ts` (`createSupabaseBrowserClient`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` only).
2. **Authenticated User Operations**: `backend/app/core/supabase_client.py` -> `get_supabase_user_client(access_token)` (uses `SUPABASE_ANON_KEY` + user Bearer token).
3. **Trusted Backend Administration**: `backend/app/core/supabase_client.py` -> `get_supabase_admin()` (singleton `service_role` client, never overridden by user sessions).

## 4. Subject Restriction (Physics & Mathematics Only)
- `backend/app/routers/auth.py` (`GET /api/v1/auth/subjects`, `POST /api/v1/auth/register-student`) restricts subjects to `Physics` (`PHYS-12`) and `Mathematics` (`MATH-12`).
- `backend/app/routers/examinations.py` (`GET /api/v1/examinations/metadata`, `POST /api/v1/examinations`) restricts new exams to active `MATH-12` and `PHYS-12`.
- `backend/app/routers/teacher.py` (`PUT /api/v1/teacher/students/{student_id}`) & `backend/app/routers/student.py` (`PUT /api/v1/student/profile`) enforce Physics/Mathematics only.
- `backend/app/services/evaluation/subject_modules.py` limits active evaluation modules to `mathematics` and `physics`.

## 5. Health Endpoints Implemented & Observed
- `GET /health` -> `200 {"status":"ok","service":"scripts-api","environment":"development"}`
- `GET /health/database` -> `503` (blocked by `42501 permission denied for table profiles` until `SUPABASE_EXISTING_REPAIR.sql` is executed)
- `GET /health/storage` -> `200 {"status":"healthy","buckets":["answer-banks","evaluated-papers","processed-pages","question-papers","student-submissions"]}`
- `GET /health/ai` -> `200 {"status":"healthy","provider":"gemini","eligible":true,...}`
- `GET /health/worker` -> `503` (Redis not running on `localhost:6379`)

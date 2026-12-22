# SYNC TEST RESULTS — Scripts

## Implemented Synchronisation Architecture
- **Shared Source of Truth**: Both Teacher (`/teacher/*`) and Student (`/student/*`) routes read/write via FastAPI (`http://localhost:8000/api/v1`) backed by Supabase PostgreSQL + Private Storage.
- **Realtime Subscriptions**: `frontend/src/hooks/use-realtime-sync.ts` subscribes to `postgres_changes` on `profiles`, `student_profiles`, `examinations`, `submissions`, `evaluations`, `result_publications`, and `notifications`, invalidating TanStack Query caches automatically with a 15-second fallback poll.
- **Reconciliation Service**: `backend/app/services/reconciliation.py` + `GET /api/v1/teacher/diagnostics` + `POST /api/v1/teacher/diagnostics/reconcile` detect and recover `auth.users` missing `profiles`/`student_profiles` without resetting passwords or inferring teacher roles from untrusted metadata.

## Observed Sync State
- **Auth Users vs Profiles**: `1` user exists in `auth.users`, `profiles` table is currently inaccessible (`42501 permission denied`) until `SUPABASE_EXISTING_REPAIR.sql` is executed in Supabase SQL Editor.
- **Multi-session Realtime Browser Sync**: **BLOCKED** pending execution of `SUPABASE_EXISTING_REPAIR.sql` in Supabase SQL Editor.

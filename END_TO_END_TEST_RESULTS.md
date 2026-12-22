# END-TO-END TEST RESULTS — Scripts

| TEST | EXPECTED | ACTUAL | STATUS | EVIDENCE |
| :--- | :--- | :--- | :--- | :--- |
| 01. Backend starts & `/health` | HTTP 200 `status: ok` | HTTP 200 `{"status":"ok","service":"scripts-api"}` | PASS | `verify-e2e.ps1` |
| 02. Database connection (`/health/database`) | HTTP 200 `status: healthy` | HTTP 503 (`42501 permission denied for table profiles`) | BLOCKED | `task-444` & `verify-e2e.ps1` |
| 03. Storage connection (`/health/storage`) | 5 private buckets found | HTTP 200 `healthy`, all 5 buckets present | PASS | `verify-e2e.ps1` |
| 04. AI provider check (`/health/ai`) | Eligible Gemini models | HTTP 200 `healthy`, `gemini-2.5-flash` / `2.5-pro` | PASS | `verify-e2e.ps1` |
| 05. Worker/Redis check (`/health/worker`) | Redis ping true | HTTP 503 (`redis_connected: false`) | BLOCKED | `verify-e2e.ps1` |
| 06. Backend unit & SymPy/Grading tests | All pytest pass | 9/9 passed (`python -m pytest -v`) | PASS | `task-483` |
| 07. Frontend TypeScript check | 0 errors | `tsc --noEmit` exited 0 | PASS | `task-483` |
| 08. Student registration & profile persistence | Creates `auth.users` + `profiles` + `student_profiles` | Blocked by `42501` on `profiles` until `SUPABASE_EXISTING_REPAIR.sql` runs | BLOCKED | `task-444` |
| 09. Teacher & Student E2E workflow (04–36) | Full exam, PDF upload, OCR, eval, release | Blocked on `42501` DB `GRANT`s & Redis | BLOCKED | Requires running `SUPABASE_EXISTING_REPAIR.sql` |

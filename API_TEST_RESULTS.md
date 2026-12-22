# API TEST RESULTS — Scripts

## Registered Endpoints (from FastAPI OpenAPI Schema)
- Health: `GET /`, `GET /health`, `GET /health/database`, `GET /health/storage`, `GET /health/worker`, `GET /health/ai`
- Auth: `GET /api/v1/auth/subjects`, `GET /api/v1/auth/batches`, `POST /api/v1/auth/register-student`, `GET /api/v1/auth/me`, `POST /api/v1/auth/invitations`, `GET /api/v1/auth/invitations/{token}`, `POST /api/v1/auth/invitations/accept`
- Teacher: `GET /api/v1/teacher/dashboard`, `GET /api/v1/teacher/batches`, `POST /api/v1/teacher/batches`, `GET /api/v1/teacher/students`, `PUT /api/v1/teacher/students/{student_id}`, `GET /api/v1/teacher/review-queue`, `POST /api/v1/teacher/review-queue/{flag_id}/resolve`, `GET /api/v1/teacher/analytics`, `GET /api/v1/teacher/announcements`, `POST /api/v1/teacher/announcements`, `GET /api/v1/teacher/diagnostics`, `POST /api/v1/teacher/diagnostics/reconcile`, `POST /api/v1/teacher/diagnostics/retry-failed-jobs`
- Examinations: `GET /api/v1/examinations/metadata`, `GET /api/v1/examinations`, `POST /api/v1/examinations`, `GET /api/v1/examinations/{exam_id}`, `POST /api/v1/examinations/{exam_id}/question-paper`, `PUT /api/v1/examinations/{exam_id}/questions`, `POST /api/v1/examinations/{exam_id}/publish`
- Answer Bank: `GET /api/v1/answer-bank/{exam_id}`, `POST /api/v1/answer-bank/{exam_id}/generate`, `PUT /api/v1/answer-bank/{exam_id}/questions/{question_id}`, `POST /api/v1/answer-bank/{exam_id}/approve`
- Submissions: `POST /api/v1/submissions/start/{exam_id}`, `POST /api/v1/submissions/{submission_id}/pages`, `POST /api/v1/submissions/{submission_id}/submit`, `POST /api/v1/submissions/{submission_id}/reopen`
- Evaluation: `GET /api/v1/evaluation/studio/{submission_id}`, `PUT /api/v1/evaluation/studio/{submission_id}/questions/{question_id}/marks`, `POST /api/v1/evaluation/studio/{submission_id}/questions/{question_id}/approve`, `POST /api/v1/evaluation/studio/{submission_id}/approve-paper`, `POST /api/v1/evaluation/studio/{submission_id}/annotations`, `PUT /api/v1/evaluation/studio/{submission_id}/questions/{question_id}/remap`, `POST /api/v1/evaluation/studio/{submission_id}/re-evaluate`
- Results: `POST /api/v1/results/release`, `POST /api/v1/results/withdraw`, `GET /api/v1/results/student/{submission_id}`
- Student: `PUT /api/v1/student/profile`, `GET /api/v1/student/dashboard`, `GET /api/v1/student/examinations/{exam_id}/viewer`

## Executed Test Summary
- `backend/tests/test_api_workflow.py` + `backend/tests/test_evaluation_engine.py`: **9 passed** (`python -m pytest -v`).
- Live `GET /health`: `200 OK` (**PASS**).
- Live `GET /health/storage`: `200 healthy` (**PASS** — all 5 private buckets verified).
- Live `GET /health/ai`: `200 healthy` (**PASS** — Gemini models & compliance verified).
- Live `GET /health/database`: `503` (**FAIL / BLOCKED** — `42501 permission denied for table profiles` until `SUPABASE_EXISTING_REPAIR.sql` is run in Supabase SQL Editor).
- Live `GET /health/worker`: `503` (**FAIL / BLOCKED** — Redis not running on `localhost:6379`).

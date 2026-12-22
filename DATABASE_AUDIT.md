# DATABASE AUDIT — Scripts

## 1. Live Schema Inspection (`https://pxhdbvdgekgheyvvmklg.supabase.co`)
- **OpenAPI Status**: `200 OK`
- **All 34 Tables Present**: `profiles`, `teacher_profiles`, `student_profiles`, `student_invitations`, `batches`, `batch_members`, `subjects`, `chapters`, `examinations`, `exam_assignments`, `exam_sections`, `question_choice_groups`, `questions`, `question_files`, `answer_banks`, `answer_bank_versions`, `answer_solutions`, `marking_rubrics`, `rubric_steps`, `submissions`, `submission_pages`, `ocr_results`, `student_answers`, `evaluation_jobs`, `evaluations`, `question_evaluations`, `step_evaluations`, `teacher_overrides`, `annotations`, `review_flags`, `result_publications`, `announcements`, `notifications`, `audit_logs`.
- **All 5 Private Storage Buckets Present**: `question-papers`, `answer-banks`, `student-submissions`, `processed-pages`, `evaluated-papers`.
- **Auth Users Count**: `1` (incomplete registration created before schema `GRANT`s were applied).

## 2. Root Cause of `42501 permission denied for table profiles`
Direct query of `GET /rest/v1/profiles?select=id&limit=1` and `GET /rest/v1/subjects?select=code,name` with `service_role` returned:
```json
{
  "code": "42501",
  "hint": "Grant the required privileges to the current role with: GRANT SELECT ON public.profiles TO service_role;",
  "message": "permission denied for table profiles"
}
```
The tables exist in `public`, but `service_role` and `authenticated` lack `USAGE ON SCHEMA public` and `SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public` / `USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public`.

## 3. Consolidated Repair Script
- **[supabase/SUPABASE_EXISTING_REPAIR.sql](file:///c:/Users/grpra/The%20Scripts/supabase/SUPABASE_EXISTING_REPAIR.sql)**:
  - Grants `USAGE ON SCHEMA public` and table/sequence/function privileges to `service_role` and `authenticated` (never `anon`, never disables RLS, never drops tables or deletes data).
  - Adds `subjects.is_active`, marks `MATH-12` and `PHYS-12` active, and marks `BIOL-12`, `CHEM-12`, `ENGL-12`, `ECON-12` as `is_active = FALSE` while preserving historical rows.
  - Adds `student_profiles.subjects_enrolled` and `student_profiles.batch_timing`.
- **[supabase/SUPABASE_FRESH_SETUP.sql](file:///c:/Users/grpra/The%20Scripts/supabase/SUPABASE_FRESH_SETUP.sql)**: Updated with the same `GRANT`s and Physics/Mathematics-only active subjects for new projects.

> **Action Required**: Because `DATABASE_URL` / `psql` is not available locally, execute `supabase/SUPABASE_EXISTING_REPAIR.sql` in the Supabase SQL Editor for `pxhdbvdgekgheyvvmklg`.

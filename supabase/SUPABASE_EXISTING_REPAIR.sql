-- ============================================================================
-- Scripts: SUPABASE_EXISTING_REPAIR.sql
-- Safe, non-destructive, idempotent repair script for an EXISTING Supabase
-- project. Fixes 42501 permission denied errors, adds missing columns,
-- sets Physics & Mathematics as the only active subjects, and repairs RLS.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Enums (idempotent)
DO $$ BEGIN
  CREATE TYPE user_role AS ENUM ('teacher', 'admin', 'student');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE exam_status AS ENUM ('DRAFT', 'SCHEDULED', 'ACTIVE', 'COMPLETED', 'ARCHIVED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE submission_status AS ENUM (
    'DRAFT', 'SUBMITTED', 'PROCESSING', 'OCR_COMPLETED', 'EVALUATING',
    'REVIEW_REQUIRED', 'EVALUATED', 'APPROVED', 'RELEASED', 'FAILED'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE verification_status AS ENUM ('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'REJECTED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE review_severity AS ENUM ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- 2. Ensure required columns exist on existing tables (non-destructive)
ALTER TABLE IF EXISTS profiles ADD COLUMN IF NOT EXISTS avatar_url TEXT;
ALTER TABLE IF EXISTS profiles ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE IF EXISTS profiles ADD COLUMN IF NOT EXISTS username TEXT UNIQUE;
ALTER TABLE IF EXISTS profiles ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE IF EXISTS student_profiles ADD COLUMN IF NOT EXISTS subjects_enrolled TEXT[] DEFAULT '{}';
ALTER TABLE IF EXISTS student_profiles ADD COLUMN IF NOT EXISTS batch_timing TEXT;

ALTER TABLE IF EXISTS subjects ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE IF EXISTS notifications ADD COLUMN IF NOT EXISTS recipient_id UUID REFERENCES profiles(id) ON DELETE CASCADE;
ALTER TABLE IF EXISTS notifications ADD COLUMN IF NOT EXISTS link_url TEXT;

ALTER TABLE IF EXISTS audit_logs ADD COLUMN IF NOT EXISTS actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL;

-- 3. Set ONLY Physics and Mathematics as active subjects (preserve historical rows)
INSERT INTO subjects (code, name, evaluation_module, class_level, is_active)
VALUES
  ('MATH-12', 'Mathematics', 'mathematics', 'Class 12', TRUE),
  ('PHYS-12', 'Physics', 'physics', 'Class 12', TRUE)
ON CONFLICT (code) DO UPDATE SET is_active = TRUE;

UPDATE subjects
SET is_active = FALSE
WHERE code NOT IN ('MATH-12', 'PHYS-12');

-- 4. Helper functions (compatible with both user_role enum and text)
DROP FUNCTION IF EXISTS public.current_user_role();
CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT role::text FROM public.profiles WHERE id = auth.uid();
$$;

CREATE OR REPLACE FUNCTION public.is_teacher_or_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role::text IN ('teacher', 'admin')
  );
$$;

-- 5. FIX 42501 PERMISSIONS: Grant schema, table, sequence & function privileges
-- Note: service_role bypasses RLS; authenticated is strictly governed by RLS.
-- anon is NOT granted table write/read access.
GRANT USAGE ON SCHEMA public TO service_role, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

GRANT EXECUTE ON FUNCTION public.current_user_role() TO service_role, authenticated;
GRANT EXECUTE ON FUNCTION public.is_teacher_or_admin() TO service_role, authenticated;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO service_role, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO service_role, authenticated;

-- 6. Ensure RLS is enabled on all application tables
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE teacher_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE batch_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE chapters ENABLE ROW LEVEL SECURITY;
ALTER TABLE examinations ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_choice_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_files ENABLE ROW LEVEL SECURITY;
ALTER TABLE answer_banks ENABLE ROW LEVEL SECURITY;
ALTER TABLE answer_bank_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE answer_solutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE marking_rubrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE rubric_steps ENABLE ROW LEVEL SECURITY;
ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE submission_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE ocr_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluation_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE step_evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE teacher_overrides ENABLE ROW LEVEL SECURITY;
ALTER TABLE annotations ENABLE ROW LEVEL SECURITY;
ALTER TABLE review_flags ENABLE ROW LEVEL SECURITY;
ALTER TABLE result_publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE announcements ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- 7. Idempotent RLS Policies
DROP POLICY IF EXISTS "Users read own profile" ON profiles;
CREATE POLICY "Users read own profile" ON profiles FOR SELECT USING (id = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Users update own profile" ON profiles;
CREATE POLICY "Users update own profile" ON profiles FOR UPDATE USING (id = auth.uid()) WITH CHECK (id = auth.uid());

DROP POLICY IF EXISTS "Teachers read teacher profiles" ON teacher_profiles;
CREATE POLICY "Teachers read teacher profiles" ON teacher_profiles FOR SELECT USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage own teacher profile" ON teacher_profiles;
CREATE POLICY "Teachers manage own teacher profile" ON teacher_profiles FOR ALL USING (profile_id = auth.uid());

DROP POLICY IF EXISTS "Students read own student profile" ON student_profiles;
CREATE POLICY "Students read own student profile" ON student_profiles FOR SELECT USING (profile_id = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Students update own student profile" ON student_profiles;
CREATE POLICY "Students update own student profile" ON student_profiles FOR UPDATE USING (profile_id = auth.uid()) WITH CHECK (profile_id = auth.uid());
DROP POLICY IF EXISTS "Teachers manage student profiles" ON student_profiles;
CREATE POLICY "Teachers manage student profiles" ON student_profiles FOR ALL USING (is_teacher_or_admin());

DROP POLICY IF EXISTS "Authenticated read active subjects" ON subjects;
CREATE POLICY "Authenticated read active subjects" ON subjects FOR SELECT USING (auth.uid() IS NOT NULL AND is_active = TRUE);

DROP POLICY IF EXISTS "Teachers manage own batches" ON batches;
CREATE POLICY "Teachers manage own batches" ON batches FOR ALL USING (teacher_id = auth.uid());
DROP POLICY IF EXISTS "Students read joined batches" ON batches;
CREATE POLICY "Students read joined batches" ON batches FOR SELECT USING (
  EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = batches.id AND bm.student_id = auth.uid())
);

DROP POLICY IF EXISTS "Teachers manage batch members" ON batch_members;
CREATE POLICY "Teachers manage batch members" ON batch_members FOR ALL USING (
  EXISTS (SELECT 1 FROM batches b WHERE b.id = batch_members.batch_id AND b.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Students read own batch membership" ON batch_members;
CREATE POLICY "Students read own batch membership" ON batch_members FOR SELECT USING (student_id = auth.uid());

-- 8. Ensure private storage buckets exist
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
  ('question-papers', 'question-papers', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('answer-banks', 'answer-banks', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('student-submissions', 'student-submissions', FALSE, 52428800, ARRAY['application/pdf']),
  ('processed-pages', 'processed-pages', FALSE, 20971520, ARRAY['image/png', 'image/jpeg']),
  ('evaluated-papers', 'evaluated-papers', FALSE, 52428800, ARRAY['application/pdf'])
ON CONFLICT (id) DO NOTHING;

DROP POLICY IF EXISTS "Authenticated upload own student submissions" ON storage.objects;
CREATE POLICY "Authenticated upload own student submissions"
ON storage.objects FOR INSERT
WITH CHECK (
  bucket_id = 'student-submissions'
  AND auth.uid() IS NOT NULL
  AND (storage.foldername(name))[1] = auth.uid()::text
);

DROP POLICY IF EXISTS "Students read own student submissions" ON storage.objects;
CREATE POLICY "Students read own student submissions"
ON storage.objects FOR SELECT
USING (
  bucket_id = 'student-submissions'
  AND auth.uid() IS NOT NULL
  AND (storage.foldername(name))[1] = auth.uid()::text
);

DROP POLICY IF EXISTS "Teachers access all private buckets" ON storage.objects;
CREATE POLICY "Teachers access all private buckets"
ON storage.objects FOR ALL
USING (
  bucket_id IN ('question-papers', 'answer-banks', 'student-submissions', 'processed-pages', 'evaluated-papers')
  AND public.is_teacher_or_admin()
)
WITH CHECK (
  bucket_id IN ('question-papers', 'answer-banks', 'student-submissions', 'processed-pages', 'evaluated-papers')
  AND public.is_teacher_or_admin()
);

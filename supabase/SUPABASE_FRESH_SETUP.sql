-- ============================================================================
-- Scripts: SUPABASE_FRESH_SETUP.sql
-- Complete database schema, RLS policies, and private storage buckets
-- for a BRAND-NEW empty Supabase project.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. CUSTOM ENUMS
-- ============================================================================

DO $$ BEGIN
  CREATE TYPE user_role AS ENUM ('teacher', 'admin', 'student');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE exam_status AS ENUM ('DRAFT', 'SCHEDULED', 'ACTIVE', 'COMPLETED', 'ARCHIVED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE submission_status AS ENUM (
    'DRAFT',
    'SUBMITTED',
    'PROCESSING',
    'OCR_COMPLETED',
    'EVALUATING',
    'REVIEW_REQUIRED',
    'EVALUATED',
    'APPROVED',
    'RELEASED',
    'FAILED'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE verification_status AS ENUM ('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'REJECTED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE review_severity AS ENUM ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ============================================================================
-- 2. PROFILES, BATCHES & INVITATIONS
-- ============================================================================

CREATE TABLE IF NOT EXISTS profiles (
  id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email TEXT NOT NULL UNIQUE,
  username TEXT UNIQUE,
  full_name TEXT NOT NULL,
  role user_role NOT NULL DEFAULT 'student',
  avatar_url TEXT,
  phone TEXT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS teacher_profiles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  profile_id UUID NOT NULL UNIQUE REFERENCES profiles(id) ON DELETE CASCADE,
  department TEXT,
  subjects_taught TEXT[] DEFAULT '{}',
  qualification TEXT,
  bio TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS student_profiles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  profile_id UUID NOT NULL UNIQUE REFERENCES profiles(id) ON DELETE CASCADE,
  roll_number TEXT,
  class_level TEXT NOT NULL DEFAULT 'Class 12',
  board TEXT NOT NULL DEFAULT 'CBSE',
  guardian_name TEXT,
  guardian_phone TEXT,
  date_of_birth DATE,
  subjects_enrolled TEXT[] DEFAULT '{}',
  batch_timing TEXT,
  ai_consent_verified BOOLEAN NOT NULL DEFAULT FALSE,
  invited_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS batches (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  academic_year TEXT NOT NULL DEFAULT '2026-2027',
  class_level TEXT NOT NULL DEFAULT 'Class 12',
  description TEXT,
  teacher_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  is_archived BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS batch_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  batch_id UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(batch_id, student_id)
);

CREATE TABLE IF NOT EXISTS student_invitations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT NOT NULL,
  full_name TEXT NOT NULL,
  roll_number TEXT,
  batch_id UUID REFERENCES batches(id) ON DELETE SET NULL,
  token TEXT NOT NULL UNIQUE DEFAULT encode(gen_random_bytes(24), 'hex'),
  invited_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  accepted_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 3. SUBJECTS & CHAPTERS
-- ============================================================================

CREATE TABLE IF NOT EXISTS subjects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  evaluation_module TEXT NOT NULL CHECK (evaluation_module IN ('mathematics', 'physics', 'chemistry', 'biology', 'theory')),
  class_level TEXT NOT NULL DEFAULT 'Class 12',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chapters (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_id UUID NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  chapter_number INTEGER NOT NULL,
  title TEXT NOT NULL,
  syllabus_notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(subject_id, chapter_number)
);

-- ============================================================================
-- 4. EXAMINATIONS, SECTIONS, QUESTIONS & FILES
-- ============================================================================

CREATE TABLE IF NOT EXISTS examinations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title TEXT NOT NULL,
  subject_id UUID NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
  batch_id UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
  teacher_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  class_level TEXT NOT NULL DEFAULT 'Class 12',
  chapter_ids UUID[] DEFAULT '{}',
  exam_date DATE NOT NULL,
  start_time TIME NOT NULL,
  duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
  grace_period_minutes INTEGER NOT NULL DEFAULT 15 CHECK (grace_period_minutes >= 0),
  maximum_marks NUMERIC(7, 2) NOT NULL CHECK (maximum_marks > 0),
  pass_marks NUMERIC(7, 2) NOT NULL CHECK (pass_marks >= 0 AND pass_marks <= maximum_marks),
  instructions TEXT,
  status exam_status NOT NULL DEFAULT 'DRAFT',
  published_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS exam_assignments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  extended_until TIMESTAMPTZ,
  UNIQUE(examination_id, student_id)
);

CREATE TABLE IF NOT EXISTS exam_sections (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  section_code TEXT NOT NULL,
  title TEXT NOT NULL,
  instructions TEXT,
  display_order INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(examination_id, section_code)
);

CREATE TABLE IF NOT EXISTS question_choice_groups (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  section_id UUID REFERENCES exam_sections(id) ON DELETE SET NULL,
  group_label TEXT NOT NULL,
  required_count INTEGER NOT NULL DEFAULT 1 CHECK (required_count >= 1),
  maximum_marks NUMERIC(7, 2) NOT NULL CHECK (maximum_marks > 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS questions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  section_id UUID REFERENCES exam_sections(id) ON DELETE SET NULL,
  choice_group_id UUID REFERENCES question_choice_groups(id) ON DELETE SET NULL,
  parent_question_id UUID REFERENCES questions(id) ON DELETE CASCADE,
  question_number TEXT NOT NULL,
  question_text TEXT NOT NULL,
  latex_expressions JSONB NOT NULL DEFAULT '[]',
  diagram_refs JSONB NOT NULL DEFAULT '[]',
  maximum_marks NUMERIC(7, 2) NOT NULL CHECK (maximum_marks >= 0),
  permitted_increment NUMERIC(4, 2) NOT NULL DEFAULT 0.50 CHECK (permitted_increment IN (0.25, 0.50, 1.00)),
  chapter_id UUID REFERENCES chapters(id) ON DELETE SET NULL,
  question_type TEXT NOT NULL DEFAULT 'subjective',
  display_order INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS question_files (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  file_name TEXT NOT NULL,
  storage_bucket TEXT NOT NULL DEFAULT 'question-papers',
  storage_path TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size_bytes BIGINT NOT NULL,
  page_count INTEGER,
  ocr_extracted_json JSONB,
  uploaded_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 5. ANSWER BANK & MARKING RUBRICS (VERSIONED)
-- ============================================================================

CREATE TABLE IF NOT EXISTS answer_banks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL UNIQUE REFERENCES examinations(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  current_version INTEGER NOT NULL DEFAULT 1,
  status verification_status NOT NULL DEFAULT 'DRAFT',
  created_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  approved_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  approved_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS answer_bank_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  answer_bank_id UUID NOT NULL REFERENCES answer_banks(id) ON DELETE CASCADE,
  version_number INTEGER NOT NULL,
  change_summary TEXT,
  snapshot_json JSONB NOT NULL DEFAULT '{}',
  created_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(answer_bank_id, version_number)
);

CREATE TABLE IF NOT EXISTS answer_solutions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  answer_bank_id UUID NOT NULL REFERENCES answer_banks(id) ON DELETE CASCADE,
  question_id UUID NOT NULL UNIQUE REFERENCES questions(id) ON DELETE CASCADE,
  expected_answer TEXT NOT NULL,
  detailed_solution TEXT NOT NULL,
  mathematical_expressions JSONB NOT NULL DEFAULT '[]',
  important_concepts JSONB NOT NULL DEFAULT '[]',
  required_formulas JSONB NOT NULL DEFAULT '[]',
  alternative_methods JSONB NOT NULL DEFAULT '[]',
  diagram_requirements TEXT,
  common_mistakes JSONB NOT NULL DEFAULT '[]',
  unit_requirements TEXT,
  teacher_instructions TEXT,
  answer_source TEXT NOT NULL CHECK (answer_source IN ('teacher_upload', 'ai_generated', 'hybrid', 'manual')),
  verification_status verification_status NOT NULL DEFAULT 'DRAFT',
  version_number INTEGER NOT NULL DEFAULT 1,
  source_file_path TEXT,
  updated_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS marking_rubrics (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id UUID NOT NULL UNIQUE REFERENCES questions(id) ON DELETE CASCADE,
  answer_solution_id UUID NOT NULL REFERENCES answer_solutions(id) ON DELETE CASCADE,
  total_marks NUMERIC(7, 2) NOT NULL CHECK (total_marks >= 0),
  allow_error_carry_forward BOOLEAN NOT NULL DEFAULT TRUE,
  allow_inferred_steps BOOLEAN NOT NULL DEFAULT FALSE,
  permitted_increment NUMERIC(4, 2) NOT NULL DEFAULT 0.50,
  verification_status verification_status NOT NULL DEFAULT 'DRAFT',
  version_number INTEGER NOT NULL DEFAULT 1,
  approved_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  approved_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rubric_steps (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  rubric_id UUID NOT NULL REFERENCES marking_rubrics(id) ON DELETE CASCADE,
  step_key TEXT NOT NULL,
  step_order INTEGER NOT NULL,
  description TEXT NOT NULL,
  expected_expression TEXT,
  maximum_marks NUMERIC(7, 2) NOT NULL CHECK (maximum_marks >= 0),
  is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
  keywords JSONB NOT NULL DEFAULT '[]',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(rubric_id, step_key)
);

-- ============================================================================
-- 6. SUBMISSIONS, PAGES, OCR & QUESTION MAPPING
-- ============================================================================

CREATE TABLE IF NOT EXISTS submissions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  status submission_status NOT NULL DEFAULT 'DRAFT',
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  submitted_at TIMESTAMPTZ,
  is_locked BOOLEAN NOT NULL DEFAULT FALSE,
  reopened_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  reopened_at TIMESTAMPTZ,
  typed_answers_json JSONB DEFAULT '{}',
  page_count INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(examination_id, student_id)
);

CREATE TABLE IF NOT EXISTS submission_pages (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  page_number INTEGER NOT NULL,
  original_bucket TEXT NOT NULL DEFAULT 'student-submissions',
  original_path TEXT NOT NULL,
  processed_bucket TEXT DEFAULT 'processed-pages',
  processed_path TEXT,
  rotation_degrees INTEGER NOT NULL DEFAULT 0,
  quality_metrics JSONB NOT NULL DEFAULT '{}',
  is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
  is_unreadable BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(submission_id, page_number)
);

CREATE TABLE IF NOT EXISTS ocr_results (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  page_id UUID NOT NULL REFERENCES submission_pages(id) ON DELETE CASCADE,
  page_number INTEGER NOT NULL,
  raw_json JSONB NOT NULL,
  extracted_text TEXT,
  latex_blocks JSONB NOT NULL DEFAULT '[]',
  uncertain_spans JSONB NOT NULL DEFAULT '[]',
  diagrams JSONB NOT NULL DEFAULT '[]',
  tables JSONB NOT NULL DEFAULT '[]',
  provider TEXT NOT NULL,
  model_name TEXT NOT NULL,
  confidence_score NUMERIC(4, 3),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(submission_id, page_id)
);

CREATE TABLE IF NOT EXISTS student_answers (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  question_number TEXT NOT NULL,
  extracted_answer_text TEXT,
  extracted_latex JSONB NOT NULL DEFAULT '[]',
  page_numbers INTEGER[] NOT NULL DEFAULT '{}',
  bounding_boxes JSONB NOT NULL DEFAULT '[]',
  mapping_confidence NUMERIC(4, 3) NOT NULL DEFAULT 1.0,
  is_crossed_out BOOLEAN NOT NULL DEFAULT FALSE,
  is_missing BOOLEAN NOT NULL DEFAULT FALSE,
  manually_remapped BOOLEAN NOT NULL DEFAULT FALSE,
  remapped_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(submission_id, question_id)
);

-- ============================================================================
-- 7. EVALUATION JOBS, EVALUATIONS, OVERRIDES, ANNOTATIONS & REVIEWS
-- ============================================================================

CREATE TABLE IF NOT EXISTS evaluation_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  celery_task_id TEXT,
  status TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'PREPROCESSING', 'OCR', 'MAPPING', 'EVALUATING', 'COMPLETED', 'FAILED', 'CANCELLED')),
  current_stage TEXT,
  total_questions INTEGER NOT NULL DEFAULT 0,
  completed_questions INTEGER NOT NULL DEFAULT 0,
  retry_count INTEGER NOT NULL DEFAULT 0,
  error_message TEXT,
  ai_tokens_input INTEGER NOT NULL DEFAULT 0,
  ai_tokens_output INTEGER NOT NULL DEFAULT 0,
  estimated_cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS evaluations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL UNIQUE REFERENCES submissions(id) ON DELETE CASCADE,
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  ai_total_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  final_total_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  maximum_marks NUMERIC(7, 2) NOT NULL,
  percentage NUMERIC(5, 2) NOT NULL DEFAULT 0,
  evaluated_pdf_bucket TEXT DEFAULT 'evaluated-papers',
  evaluated_pdf_path TEXT,
  approved_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  approved_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS question_evaluations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluation_id UUID NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
  question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  question_number TEXT NOT NULL,
  maximum_marks NUMERIC(7, 2) NOT NULL,
  ai_awarded_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  teacher_awarded_marks NUMERIC(7, 2),
  final_awarded_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('correct', 'partially_correct', 'incorrect', 'unattempted', 'pending', 'skipped_choice')),
  review_required BOOLEAN NOT NULL DEFAULT FALSE,
  has_teacher_override BOOLEAN NOT NULL DEFAULT FALSE,
  is_approved BOOLEAN NOT NULL DEFAULT FALSE,
  ai_feedback TEXT,
  teacher_comments TEXT,
  errors_json JSONB NOT NULL DEFAULT '[]',
  sympy_validation_json JSONB DEFAULT '{}',
  raw_ai_response JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(evaluation_id, question_id)
);

CREATE TABLE IF NOT EXISTS step_evaluations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_evaluation_id UUID NOT NULL REFERENCES question_evaluations(id) ON DELETE CASCADE,
  rubric_step_id TEXT NOT NULL,
  description TEXT NOT NULL,
  maximum_marks NUMERIC(7, 2) NOT NULL,
  ai_awarded_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  teacher_awarded_marks NUMERIC(7, 2),
  final_awarded_marks NUMERIC(7, 2) NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK (status IN ('correct', 'partially_correct', 'incorrect', 'missing')),
  evidence TEXT,
  page_number INTEGER,
  feedback TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(question_evaluation_id, rubric_step_id)
);

CREATE TABLE IF NOT EXISTS teacher_overrides (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_evaluation_id UUID NOT NULL REFERENCES question_evaluations(id) ON DELETE CASCADE,
  teacher_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  previous_marks NUMERIC(7, 2) NOT NULL,
  new_marks NUMERIC(7, 2) NOT NULL,
  reason TEXT,
  step_changes JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS annotations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  page_number INTEGER NOT NULL,
  question_id UUID REFERENCES questions(id) ON DELETE SET NULL,
  annotation_type TEXT NOT NULL CHECK (annotation_type IN ('tick', 'cross', 'highlight', 'freehand', 'comment', 'mark_badge')),
  coordinates JSONB NOT NULL,
  color TEXT DEFAULT '#16865D',
  text_content TEXT,
  created_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS review_flags (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  question_id UUID REFERENCES questions(id) ON DELETE SET NULL,
  flag_type TEXT NOT NULL,
  severity review_severity NOT NULL DEFAULT 'MEDIUM',
  description TEXT NOT NULL,
  is_resolved BOOLEAN NOT NULL DEFAULT FALSE,
  resolved_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  resolved_at TIMESTAMPTZ,
  resolution_notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 8. RESULT PUBLICATIONS, ANNOUNCEMENTS, NOTIFICATIONS & AUDIT LOGS
-- ============================================================================

CREATE TABLE IF NOT EXISTS result_publications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  examination_id UUID NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  submission_id UUID NOT NULL UNIQUE REFERENCES submissions(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  is_published BOOLEAN NOT NULL DEFAULT FALSE,
  published_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  published_at TIMESTAMPTZ,
  withdrawn_at TIMESTAMPTZ,
  withdrawn_reason TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS announcements (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  batch_id UUID REFERENCES batches(id) ON DELETE CASCADE,
  examination_id UUID REFERENCES examinations(id) ON DELETE SET NULL,
  author_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recipient_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  link_url TEXT,
  is_read BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id UUID,
  metadata JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 9. INDEXES & SEED SUBJECTS
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_profiles_role ON profiles(role);
CREATE INDEX IF NOT EXISTS idx_batch_members_student ON batch_members(student_id);
CREATE INDEX IF NOT EXISTS idx_examinations_batch ON examinations(batch_id);
CREATE INDEX IF NOT EXISTS idx_examinations_status ON examinations(status);
CREATE INDEX IF NOT EXISTS idx_questions_exam ON questions(examination_id);
CREATE INDEX IF NOT EXISTS idx_submissions_exam_student ON submissions(examination_id, student_id);
CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status);
CREATE INDEX IF NOT EXISTS idx_evaluation_jobs_submission ON evaluation_jobs(submission_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_student ON evaluations(student_id);
CREATE INDEX IF NOT EXISTS idx_review_flags_unresolved ON review_flags(is_resolved) WHERE is_resolved = FALSE;
CREATE INDEX IF NOT EXISTS idx_result_publications_student ON result_publications(student_id, is_published);
CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_id, is_read);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id);

INSERT INTO subjects (code, name, evaluation_module, class_level, is_active)
VALUES
  ('MATH-12', 'Mathematics', 'mathematics', 'Class 12', TRUE),
  ('PHYS-12', 'Physics', 'physics', 'Class 12', TRUE)
ON CONFLICT (code) DO UPDATE SET is_active = TRUE;

GRANT USAGE ON SCHEMA public TO service_role, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO service_role, authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO service_role, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO service_role, authenticated;

-- ============================================================================
-- 10. SECURITY DEFINER HELPERS & ROW LEVEL SECURITY
-- ============================================================================

CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS user_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT role FROM public.profiles WHERE id = auth.uid();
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
    WHERE id = auth.uid() AND role IN ('teacher', 'admin')
  );
$$;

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

CREATE POLICY "Users read own profile" ON profiles FOR SELECT USING (id = auth.uid() OR is_teacher_or_admin());
CREATE POLICY "Users update own profile" ON profiles FOR UPDATE USING (id = auth.uid()) WITH CHECK (id = auth.uid());

CREATE POLICY "Teachers read teacher profiles" ON teacher_profiles FOR SELECT USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage own teacher profile" ON teacher_profiles FOR ALL USING (profile_id = auth.uid());

CREATE POLICY "Students read own student profile" ON student_profiles FOR SELECT USING (profile_id = auth.uid() OR is_teacher_or_admin());
CREATE POLICY "Teachers manage student profiles" ON student_profiles FOR ALL USING (is_teacher_or_admin());

CREATE POLICY "Teachers manage invitations" ON student_invitations FOR ALL USING (invited_by = auth.uid() OR is_teacher_or_admin());

CREATE POLICY "Authenticated read subjects" ON subjects FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated read chapters" ON chapters FOR SELECT USING (auth.uid() IS NOT NULL);

CREATE POLICY "Teachers manage own batches" ON batches FOR ALL USING (teacher_id = auth.uid());
CREATE POLICY "Students read joined batches" ON batches FOR SELECT USING (
  EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = batches.id AND bm.student_id = auth.uid())
);

CREATE POLICY "Teachers manage batch members" ON batch_members FOR ALL USING (
  EXISTS (SELECT 1 FROM batches b WHERE b.id = batch_members.batch_id AND b.teacher_id = auth.uid())
);
CREATE POLICY "Students read own batch membership" ON batch_members FOR SELECT USING (student_id = auth.uid());

CREATE POLICY "Teachers manage own exams" ON examinations FOR ALL USING (teacher_id = auth.uid());
CREATE POLICY "Students read assigned published exams" ON examinations FOR SELECT USING (
  status IN ('SCHEDULED', 'ACTIVE', 'COMPLETED')
  AND (
    EXISTS (SELECT 1 FROM exam_assignments ea WHERE ea.examination_id = examinations.id AND ea.student_id = auth.uid())
    OR EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = examinations.batch_id AND bm.student_id = auth.uid())
  )
);

CREATE POLICY "Teachers manage exam assignments" ON exam_assignments FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = exam_assignments.examination_id AND e.teacher_id = auth.uid())
);
CREATE POLICY "Students read own exam assignments" ON exam_assignments FOR SELECT USING (student_id = auth.uid());

CREATE POLICY "Teachers manage exam sections" ON exam_sections FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = exam_sections.examination_id AND e.teacher_id = auth.uid())
);
CREATE POLICY "Students read active exam sections" ON exam_sections FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM examinations e
    JOIN batch_members bm ON bm.batch_id = e.batch_id
    WHERE e.id = exam_sections.examination_id AND bm.student_id = auth.uid() AND e.status IN ('ACTIVE', 'COMPLETED')
  )
);

CREATE POLICY "Teachers manage questions" ON questions FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = questions.examination_id AND e.teacher_id = auth.uid())
);
CREATE POLICY "Students read active exam questions" ON questions FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM examinations e
    JOIN batch_members bm ON bm.batch_id = e.batch_id
    WHERE e.id = questions.examination_id AND bm.student_id = auth.uid() AND e.status IN ('ACTIVE', 'COMPLETED')
  )
);

CREATE POLICY "Teachers manage choice groups" ON question_choice_groups FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = question_choice_groups.examination_id AND e.teacher_id = auth.uid())
);
CREATE POLICY "Teachers manage question files" ON question_files FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = question_files.examination_id AND e.teacher_id = auth.uid())
);

CREATE POLICY "Teachers manage answer banks" ON answer_banks FOR ALL USING (created_by = auth.uid() OR is_teacher_or_admin());
CREATE POLICY "Teachers manage answer bank versions" ON answer_bank_versions FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage answer solutions" ON answer_solutions FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage marking rubrics" ON marking_rubrics FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage rubric steps" ON rubric_steps FOR ALL USING (is_teacher_or_admin());

CREATE POLICY "Students manage own draft submissions" ON submissions FOR ALL USING (student_id = auth.uid());
CREATE POLICY "Teachers manage exam submissions" ON submissions FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = submissions.examination_id AND e.teacher_id = auth.uid())
);

CREATE POLICY "Students manage own submission pages" ON submission_pages FOR ALL USING (
  EXISTS (SELECT 1 FROM submissions s WHERE s.id = submission_pages.submission_id AND s.student_id = auth.uid())
);
CREATE POLICY "Teachers read exam submission pages" ON submission_pages FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM submissions s JOIN examinations e ON e.id = s.examination_id
    WHERE s.id = submission_pages.submission_id AND e.teacher_id = auth.uid()
  )
);

CREATE POLICY "Teachers manage ocr results" ON ocr_results FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage student answers" ON student_answers FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage evaluation jobs" ON evaluation_jobs FOR ALL USING (is_teacher_or_admin());

CREATE POLICY "Teachers manage evaluations" ON evaluations FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = evaluations.examination_id AND e.teacher_id = auth.uid())
);
CREATE POLICY "Students read released evaluations only" ON evaluations FOR SELECT USING (
  student_id = auth.uid()
  AND EXISTS (
    SELECT 1 FROM result_publications rp
    WHERE rp.submission_id = evaluations.submission_id AND rp.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

CREATE POLICY "Teachers manage question evaluations" ON question_evaluations FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Students read released question evaluations" ON question_evaluations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM evaluations ev
    JOIN result_publications rp ON rp.submission_id = ev.submission_id
    WHERE ev.id = question_evaluations.evaluation_id AND ev.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

CREATE POLICY "Teachers manage step evaluations" ON step_evaluations FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Students read released step evaluations" ON step_evaluations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM question_evaluations qe
    JOIN evaluations ev ON ev.id = qe.evaluation_id
    JOIN result_publications rp ON rp.submission_id = ev.submission_id
    WHERE qe.id = step_evaluations.question_evaluation_id AND ev.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

CREATE POLICY "Teachers manage overrides" ON teacher_overrides FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Teachers manage annotations" ON annotations FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Students read released annotations" ON annotations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM result_publications rp
    WHERE rp.submission_id = annotations.submission_id AND rp.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

CREATE POLICY "Teachers manage review flags" ON review_flags FOR ALL USING (is_teacher_or_admin());

CREATE POLICY "Teachers manage result publications" ON result_publications FOR ALL USING (is_teacher_or_admin());
CREATE POLICY "Students read own published results" ON result_publications FOR SELECT USING (
  student_id = auth.uid() AND is_published = TRUE
);

CREATE POLICY "Teachers manage announcements" ON announcements FOR ALL USING (author_id = auth.uid() OR is_teacher_or_admin());
CREATE POLICY "Students read batch announcements" ON announcements FOR SELECT USING (
  batch_id IS NULL OR EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = announcements.batch_id AND bm.student_id = auth.uid())
);

CREATE POLICY "Users manage own notifications" ON notifications FOR ALL USING (recipient_id = auth.uid());
CREATE POLICY "Teachers read audit logs" ON audit_logs FOR SELECT USING (is_teacher_or_admin());

-- ============================================================================
-- 11. PRIVATE STORAGE BUCKETS & POLICIES
-- ============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
  ('question-papers', 'question-papers', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('answer-banks', 'answer-banks', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('student-submissions', 'student-submissions', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg', 'image/webp']),
  ('processed-pages', 'processed-pages', FALSE, 20971520, ARRAY['image/png', 'image/jpeg']),
  ('evaluated-papers', 'evaluated-papers', FALSE, 52428800, ARRAY['application/pdf'])
ON CONFLICT (id) DO NOTHING;

CREATE POLICY "Authenticated upload own student submissions"
ON storage.objects FOR INSERT
WITH CHECK (
  bucket_id = 'student-submissions'
  AND auth.uid() IS NOT NULL
  AND (storage.foldername(name))[1] = auth.uid()::text
);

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

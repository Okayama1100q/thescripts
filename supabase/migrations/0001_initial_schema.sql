-- ============================================================================
-- Scripts: Core Database Schema (Migration 0001)
-- CBSE Class 12 Examination Management & AI-Assisted Evaluation Platform
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Custom enums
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
-- 1. PROFILES & ROLE TABLES
-- ============================================================================

CREATE TABLE IF NOT EXISTS profiles (
  id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  role user_role NOT NULL DEFAULT 'student',
  avatar_url TEXT,
  phone TEXT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE profiles ADD COLUMN IF NOT EXISTS avatar_url TEXT;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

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
  ai_consent_verified BOOLEAN NOT NULL DEFAULT FALSE,
  invited_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Student invitations (teacher-issued only; never allow public teacher registration)
CREATE TABLE IF NOT EXISTS student_invitations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT NOT NULL,
  full_name TEXT NOT NULL,
  roll_number TEXT,
  batch_id UUID,
  token TEXT NOT NULL UNIQUE DEFAULT encode(gen_random_bytes(24), 'hex'),
  invited_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  accepted_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. BATCHES, SUBJECTS & CHAPTERS
-- ============================================================================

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

DO $$ BEGIN
  ALTER TABLE student_invitations
    ADD CONSTRAINT fk_invitations_batch FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS batch_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  batch_id UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(batch_id, student_id)
);

CREATE TABLE IF NOT EXISTS subjects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  evaluation_module TEXT NOT NULL CHECK (evaluation_module IN ('mathematics', 'physics', 'chemistry', 'biology', 'theory')),
  class_level TEXT NOT NULL DEFAULT 'Class 12',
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
-- 3. EXAMINATIONS, SECTIONS, QUESTIONS & FILES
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
-- 4. ANSWER BANK & MARKING RUBRICS (VERSIONED)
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
-- 5. SUBMISSIONS, PAGES, OCR & QUESTION MAPPING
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
-- 6. EVALUATION JOBS, EVALUATIONS, OVERRIDES, ANNOTATIONS & REVIEWS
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
-- 7. RESULT PUBLICATIONS, ANNOUNCEMENTS, NOTIFICATIONS & AUDIT LOGS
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

ALTER TABLE notifications ADD COLUMN IF NOT EXISTS recipient_id UUID REFERENCES profiles(id) ON DELETE CASCADE;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS link_url TEXT;

CREATE TABLE IF NOT EXISTS audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id UUID,
  metadata JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL;

-- ============================================================================
-- 8. INDEXES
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

-- Seed CBSE Class 12 Subjects
INSERT INTO subjects (code, name, evaluation_module, class_level)
VALUES
  ('MATH-12', 'Mathematics', 'mathematics', 'Class 12'),
  ('PHYS-12', 'Physics', 'physics', 'Class 12'),
  ('CHEM-12', 'Chemistry', 'chemistry', 'Class 12'),
  ('BIOL-12', 'Biology', 'biology', 'Class 12'),
  ('ENGL-12', 'English Core', 'theory', 'Class 12'),
  ('ECON-12', 'Economics', 'theory', 'Class 12')
ON CONFLICT (code) DO NOTHING;

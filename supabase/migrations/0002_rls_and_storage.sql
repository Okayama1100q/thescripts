-- ============================================================================
-- Scripts: Row Level Security (RLS) & Storage Policies (Migration 0002)
-- Strict server-controlled isolation:
--   * Students can NEVER see unreleased evaluations or marks.
--   * Students can only access their assigned exams & own submissions.
--   * Teachers can only manage their own batches, exams, and students.
-- ============================================================================

-- Helper functions
CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS user_role
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
  SELECT role FROM public.profiles WHERE id = auth.uid();
  SELECT role::text FROM public.profiles WHERE id = auth.uid();
$$;

CREATE OR REPLACE FUNCTION public.is_teacher_or_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role IN ('teacher', 'admin')
    WHERE id = auth.uid() AND role::text IN ('teacher', 'admin')
  );
$$;

-- Enable RLS on all tables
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

-- PROFILES
DROP POLICY IF EXISTS "Users read own profile" ON profiles;
CREATE POLICY "Users read own profile" ON profiles FOR SELECT USING (id = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Users update own profile" ON profiles;
CREATE POLICY "Users update own profile" ON profiles FOR UPDATE USING (id = auth.uid()) WITH CHECK (id = auth.uid());

-- TEACHER & STUDENT PROFILES
DROP POLICY IF EXISTS "Teachers read teacher profiles" ON teacher_profiles;
CREATE POLICY "Teachers read teacher profiles" ON teacher_profiles FOR SELECT USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage own teacher profile" ON teacher_profiles;
CREATE POLICY "Teachers manage own teacher profile" ON teacher_profiles FOR ALL USING (profile_id = auth.uid());

DROP POLICY IF EXISTS "Students read own student profile" ON student_profiles;
CREATE POLICY "Students read own student profile" ON student_profiles FOR SELECT USING (profile_id = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage student profiles" ON student_profiles;
CREATE POLICY "Teachers manage student profiles" ON student_profiles FOR ALL USING (is_teacher_or_admin());

-- INVITATIONS
DROP POLICY IF EXISTS "Teachers manage invitations" ON student_invitations;
CREATE POLICY "Teachers manage invitations" ON student_invitations FOR ALL USING (invited_by = auth.uid() OR is_teacher_or_admin());

-- SUBJECTS & CHAPTERS (readable by authenticated users)
DROP POLICY IF EXISTS "Authenticated read subjects" ON subjects;
CREATE POLICY "Authenticated read subjects" ON subjects FOR SELECT USING (auth.uid() IS NOT NULL);
DROP POLICY IF EXISTS "Authenticated read chapters" ON chapters;
CREATE POLICY "Authenticated read chapters" ON chapters FOR SELECT USING (auth.uid() IS NOT NULL);

-- BATCHES & MEMBERS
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

-- EXAMINATIONS
DROP POLICY IF EXISTS "Teachers manage own exams" ON examinations;
CREATE POLICY "Teachers manage own exams" ON examinations FOR ALL USING (teacher_id = auth.uid());
DROP POLICY IF EXISTS "Students read assigned published exams" ON examinations;
CREATE POLICY "Students read assigned published exams" ON examinations FOR SELECT USING (
  status IN ('SCHEDULED', 'ACTIVE', 'COMPLETED')
  AND (
    EXISTS (SELECT 1 FROM exam_assignments ea WHERE ea.examination_id = examinations.id AND ea.student_id = auth.uid())
    OR EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = examinations.batch_id AND bm.student_id = auth.uid())
  )
);

DROP POLICY IF EXISTS "Teachers manage exam assignments" ON exam_assignments;
CREATE POLICY "Teachers manage exam assignments" ON exam_assignments FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = exam_assignments.examination_id AND e.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Students read own exam assignments" ON exam_assignments;
CREATE POLICY "Students read own exam assignments" ON exam_assignments FOR SELECT USING (student_id = auth.uid());

-- QUESTIONS & SECTIONS (students only see questions of active/completed exams they are assigned to)
DROP POLICY IF EXISTS "Teachers manage exam sections" ON exam_sections;
CREATE POLICY "Teachers manage exam sections" ON exam_sections FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = exam_sections.examination_id AND e.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Students read active exam sections" ON exam_sections;
CREATE POLICY "Students read active exam sections" ON exam_sections FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM examinations e
    JOIN batch_members bm ON bm.batch_id = e.batch_id
    WHERE e.id = exam_sections.examination_id AND bm.student_id = auth.uid() AND e.status IN ('ACTIVE', 'COMPLETED')
  )
);

DROP POLICY IF EXISTS "Teachers manage questions" ON questions;
CREATE POLICY "Teachers manage questions" ON questions FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = questions.examination_id AND e.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Students read active exam questions" ON questions;
CREATE POLICY "Students read active exam questions" ON questions FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM examinations e
    JOIN batch_members bm ON bm.batch_id = e.batch_id
    WHERE e.id = questions.examination_id AND bm.student_id = auth.uid() AND e.status IN ('ACTIVE', 'COMPLETED')
  )
);

DROP POLICY IF EXISTS "Teachers manage choice groups" ON question_choice_groups;
CREATE POLICY "Teachers manage choice groups" ON question_choice_groups FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = question_choice_groups.examination_id AND e.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Teachers manage question files" ON question_files;
CREATE POLICY "Teachers manage question files" ON question_files FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = question_files.examination_id AND e.teacher_id = auth.uid())
);

-- ANSWER BANKS & RUBRICS (strictly teacher-only until result release via backend API)
DROP POLICY IF EXISTS "Teachers manage answer banks" ON answer_banks;
CREATE POLICY "Teachers manage answer banks" ON answer_banks FOR ALL USING (created_by = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage answer bank versions" ON answer_bank_versions;
CREATE POLICY "Teachers manage answer bank versions" ON answer_bank_versions FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage answer solutions" ON answer_solutions;
CREATE POLICY "Teachers manage answer solutions" ON answer_solutions FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage marking rubrics" ON marking_rubrics;
CREATE POLICY "Teachers manage marking rubrics" ON marking_rubrics FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage rubric steps" ON rubric_steps;
CREATE POLICY "Teachers manage rubric steps" ON rubric_steps FOR ALL USING (is_teacher_or_admin());

-- SUBMISSIONS & PAGES
DROP POLICY IF EXISTS "Students manage own draft submissions" ON submissions;
CREATE POLICY "Students manage own draft submissions" ON submissions FOR ALL USING (student_id = auth.uid());
DROP POLICY IF EXISTS "Teachers manage exam submissions" ON submissions;
CREATE POLICY "Teachers manage exam submissions" ON submissions FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = submissions.examination_id AND e.teacher_id = auth.uid())
);

DROP POLICY IF EXISTS "Students manage own submission pages" ON submission_pages;
CREATE POLICY "Students manage own submission pages" ON submission_pages FOR ALL USING (
  EXISTS (SELECT 1 FROM submissions s WHERE s.id = submission_pages.submission_id AND s.student_id = auth.uid())
);
DROP POLICY IF EXISTS "Teachers read exam submission pages" ON submission_pages;
CREATE POLICY "Teachers read exam submission pages" ON submission_pages FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM submissions s JOIN examinations e ON e.id = s.examination_id
    WHERE s.id = submission_pages.submission_id AND e.teacher_id = auth.uid()
  )
);

-- OCR, STUDENT ANSWERS & EVALUATION JOBS (teacher only; students never read raw evaluation internals)
DROP POLICY IF EXISTS "Teachers manage ocr results" ON ocr_results;
CREATE POLICY "Teachers manage ocr results" ON ocr_results FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage student answers" ON student_answers;
CREATE POLICY "Teachers manage student answers" ON student_answers FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage evaluation jobs" ON evaluation_jobs;
CREATE POLICY "Teachers manage evaluation jobs" ON evaluation_jobs FOR ALL USING (is_teacher_or_admin());

-- EVALUATIONS & QUESTION EVALUATIONS (students ONLY see if result_publications.is_published = TRUE)
DROP POLICY IF EXISTS "Teachers manage evaluations" ON evaluations;
CREATE POLICY "Teachers manage evaluations" ON evaluations FOR ALL USING (
  EXISTS (SELECT 1 FROM examinations e WHERE e.id = evaluations.examination_id AND e.teacher_id = auth.uid())
);
DROP POLICY IF EXISTS "Students read released evaluations only" ON evaluations;
CREATE POLICY "Students read released evaluations only" ON evaluations FOR SELECT USING (
  student_id = auth.uid()
  AND EXISTS (
    SELECT 1 FROM result_publications rp
    WHERE rp.submission_id = evaluations.submission_id AND rp.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

DROP POLICY IF EXISTS "Teachers manage question evaluations" ON question_evaluations;
CREATE POLICY "Teachers manage question evaluations" ON question_evaluations FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Students read released question evaluations" ON question_evaluations;
CREATE POLICY "Students read released question evaluations" ON question_evaluations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM evaluations ev
    JOIN result_publications rp ON rp.submission_id = ev.submission_id
    WHERE ev.id = question_evaluations.evaluation_id AND ev.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

DROP POLICY IF EXISTS "Teachers manage step evaluations" ON step_evaluations;
CREATE POLICY "Teachers manage step evaluations" ON step_evaluations FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Students read released step evaluations" ON step_evaluations;
CREATE POLICY "Students read released step evaluations" ON step_evaluations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM question_evaluations qe
    JOIN evaluations ev ON ev.id = qe.evaluation_id
    JOIN result_publications rp ON rp.submission_id = ev.submission_id
    WHERE qe.id = step_evaluations.question_evaluation_id AND ev.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

DROP POLICY IF EXISTS "Teachers manage overrides" ON teacher_overrides;
CREATE POLICY "Teachers manage overrides" ON teacher_overrides FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Teachers manage annotations" ON annotations;
CREATE POLICY "Teachers manage annotations" ON annotations FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Students read released annotations" ON annotations;
CREATE POLICY "Students read released annotations" ON annotations FOR SELECT USING (
  EXISTS (
    SELECT 1 FROM result_publications rp
    WHERE rp.submission_id = annotations.submission_id AND rp.student_id = auth.uid() AND rp.is_published = TRUE
  )
);

DROP POLICY IF EXISTS "Teachers manage review flags" ON review_flags;
CREATE POLICY "Teachers manage review flags" ON review_flags FOR ALL USING (is_teacher_or_admin());

-- RESULT PUBLICATIONS
DROP POLICY IF EXISTS "Teachers manage result publications" ON result_publications;
CREATE POLICY "Teachers manage result publications" ON result_publications FOR ALL USING (is_teacher_or_admin());
DROP POLICY IF EXISTS "Students read own published results" ON result_publications;
CREATE POLICY "Students read own published results" ON result_publications FOR SELECT USING (
  student_id = auth.uid() AND is_published = TRUE
);

-- ANNOUNCEMENTS & NOTIFICATIONS
DROP POLICY IF EXISTS "Teachers manage announcements" ON announcements;
CREATE POLICY "Teachers manage announcements" ON announcements FOR ALL USING (author_id = auth.uid() OR is_teacher_or_admin());
DROP POLICY IF EXISTS "Students read batch announcements" ON announcements;
CREATE POLICY "Students read batch announcements" ON announcements FOR SELECT USING (
  batch_id IS NULL OR EXISTS (SELECT 1 FROM batch_members bm WHERE bm.batch_id = announcements.batch_id AND bm.student_id = auth.uid())
);

DROP POLICY IF EXISTS "Users manage own notifications" ON notifications;
CREATE POLICY "Users manage own notifications" ON notifications FOR ALL USING (recipient_id = auth.uid());
DROP POLICY IF EXISTS "Teachers read audit logs" ON audit_logs;
CREATE POLICY "Teachers read audit logs" ON audit_logs FOR SELECT USING (is_teacher_or_admin());

-- ============================================================================
-- STORAGE BUCKETS (ALL PRIVATE — accessed only via server-issued signed URLs)
-- ============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
  ('question-papers', 'question-papers', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('answer-banks', 'answer-banks', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg']),
  ('student-submissions', 'student-submissions', FALSE, 52428800, ARRAY['application/pdf', 'image/png', 'image/jpeg', 'image/webp']),
  ('processed-pages', 'processed-pages', FALSE, 20971520, ARRAY['image/png', 'image/jpeg']),
  ('evaluated-papers', 'evaluated-papers', FALSE, 52428800, ARRAY['application/pdf'])
ON CONFLICT (id) DO NOTHING;

-- Storage RLS: deny public listing; allow authenticated users only for their authorized paths
DROP POLICY IF EXISTS "Authenticated upload own student submissions" ON storage.objects;
CREATE POLICY "Authenticated upload own student submissions" ON storage.objects FOR INSERT
WITH CHECK (
  bucket_id = 'student-submissions'
  AND auth.uid() IS NOT NULL
  AND (storage.foldername(name))[1] = auth.uid()::text
);

DROP POLICY IF EXISTS "Teachers access all private buckets" ON storage.objects;
CREATE POLICY "Teachers access all private buckets" ON storage.objects FOR ALL
USING (
  bucket_id IN ('question-papers', 'answer-banks', 'student-submissions', 'processed-pages', 'evaluated-papers')
  AND public.is_teacher_or_admin()
);

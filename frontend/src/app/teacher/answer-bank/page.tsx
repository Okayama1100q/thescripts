"use client";

import React, { Suspense, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  Edit3,
  ExternalLink,
  FileText,
  History,
  Lock,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  Unlock,
  Upload,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { MathText } from "@/components/math-text";

interface RubricStep {
  id?: string;
  step_key: string;
  step_order?: number;
  description: string;
  expected_expression?: string | null;
  maximum_marks: number;
}

interface AnswerSolution {
  id: string;
  question_id: string;
  expected_answer: string;
  detailed_solution: string;
  answer_source: string;
  verification_status: string;
  version_number: number;
  required_formulas?: string[];
  unit_requirements?: string;
  alternative_methods?: Array<{ method_name?: string; solution?: string }>;
  marking_rubrics?: {
    rubric_steps?: RubricStep[];
  };
}

interface QuestionItem {
  id: string;
  section_id?: string | null;
  question_number: string;
  question_text: string;
  maximum_marks: number;
  question_type?: string;
}

interface SectionItem {
  id: string;
  section_code: string;
  title: string;
  instructions?: string;
}

interface GenerationJob {
  status: "PROCESSING" | "COMPLETED" | "PARTIAL_FAILED" | "FAILED";
  stage: string;
  total_pages: number;
  processed_pages: number;
  total_questions: number;
  completed_questions: number;
  sections_progress?: Array<{ section_code: string; total: number; completed: number }>;
  failed_question_ids?: string[];
  detected_subject?: string | null;
  subject_mismatch_warning?: string | null;
  user_message?: string | null;
}

interface AnswerBankResponse {
  examination: {
    id: string;
    title: string;
    maximum_marks: number;
    class_level: string;
    subjects?: { name: string; code: string } | null;
  };
  answer_bank: { id: string; title: string; current_version: number; status: string } | null;
  is_locked: boolean;
  status_label: string;
  sections: SectionItem[];
  questions: QuestionItem[];
  solutions: AnswerSolution[];
  question_file?: {
    id: string;
    file_name: string;
    page_count: number;
    file_size_bytes: number;
    mime_type: string;
  } | null;
  uploaded_files?: Array<{
    name: string;
    storage_path: string;
    signed_url?: string | null;
  }>;
  generation_job?: GenerationJob | null;
  summary: {
    total_questions: number;
    completed_answers: number;
    missing_answers: number;
    maximum_marks: number;
    counted_marks: number;
  };
}

function sourceLabel(src: string) {
  switch (src) {
    case "ai_generated":
      return "AI Generated";
    case "teacher_upload":
      return "Teacher Uploaded";
    case "manual":
      return "Teacher Edited";
    default:
      return src;
  }
}

function AnswerBankContent() {
  const searchParams = useSearchParams();
  const examId = searchParams.get("examId") || "";
  const queryClient = useQueryClient();
  const [selectedExamId, setSelectedExamId] = useState(examId);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [collapsedSections, setCollapsedSections] = useState<Record<string, boolean>>({});
  const [editingQId, setEditingQId] = useState<string | null>(null);
  const [editExpected, setEditExpected] = useState("");
  const [editDetailed, setEditDetailed] = useState("");
  const [editSteps, setEditSteps] = useState<RubricStep[]>([]);
  const [showVersions, setShowVersions] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const { data: examsData } = useQuery<{
    examinations: Array<{ id: string; title: string; subjects?: { name: string } | null }>;
  }>({
    queryKey: ["teacher-examinations"],
    queryFn: () => apiFetch("/examinations"),
  });

  const activeExamId = selectedExamId || examsData?.examinations?.[0]?.id || "";
  const activeExam = (examsData?.examinations || []).find((ex) => ex.id === activeExamId);

  const { data: bankData, isLoading } = useQuery<AnswerBankResponse>({
    queryKey: ["answer-bank", activeExamId],
    enabled: Boolean(activeExamId),
    queryFn: () => apiFetch(`/answer-bank/${activeExamId}`),
    refetchInterval: (query) => {
      const job = query.state.data?.generation_job;
      return job?.status === "PROCESSING" ? 2000 : false;
    },
  });

  const { data: versionsData } = useQuery<{
    versions: Array<{ id: string; version_number: number; change_summary: string; created_at: string }>;
  }>({
    queryKey: ["answer-bank-versions", activeExamId],
    enabled: Boolean(activeExamId && showVersions),
    queryFn: () => apiFetch(`/answer-bank/${activeExamId}/versions`),
  });

  const generateFromPaperMutation = useMutation({
    mutationFn: () => apiFetch(`/answer-bank/${activeExamId}/generate-from-paper`, { method: "POST" }),
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: () => {
      setStatusMessage("Background Answer Bank generation started. Solutions will appear incrementally.");
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to start answer bank generation.");
    },
  });

  const uploadBankMutation = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return apiFetch<{ file_name: string; extracted_count: number }>(`/answer-bank/${activeExamId}/upload`, {
        method: "POST",
        body: form,
      });
    },
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: (res) => {
      setStatusMessage(
        `Uploaded "${res.file_name}" and extracted ${res.extracted_count} answer(s) into the workspace.`
      );
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to extract uploaded answer bank.");
    },
  });

  const saveEditMutation = useMutation({
    mutationFn: (qId: string) =>
      apiFetch(`/answer-bank/${activeExamId}/questions/${qId}`, {
        method: "PUT",
        body: JSON.stringify({
          expected_answer: editExpected,
          detailed_solution: editDetailed,
          rubric_steps: editSteps,
        }),
      }),
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: () => {
      setEditingQId(null);
      setStatusMessage("Saved question solution and marking rubric.");
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to save changes.");
    },
  });

  const approveMutation = useMutation({
    mutationFn: () => apiFetch<{ queued_submissions?: number }>(`/answer-bank/${activeExamId}/approve`, { method: "POST" }),
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: (res: { queued_submissions?: number }) => {
      setStatusMessage(
        `Answer Bank approved & locked.${
          res.queued_submissions ? ` Queued ${res.queued_submissions} awaiting submission(s) for evaluation.` : ""
        }`
      );
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
      queryClient.invalidateQueries({ queryKey: ["answer-bank-versions", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to approve answer bank.");
    },
  });

  const unlockMutation = useMutation({
    mutationFn: () => apiFetch(`/answer-bank/${activeExamId}/unlock`, { method: "POST" }),
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: () => {
      setStatusMessage("Answer Bank unlocked as an editable draft revision. Previous approved version is preserved.");
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to unlock answer bank.");
    },
  });

  const regenerateMutation = useMutation({
    mutationFn: (questionId: string) =>
      apiFetch(`/answer-bank/${activeExamId}/generate`, {
        method: "POST",
        body: JSON.stringify([questionId]),
      }),
    onMutate: () => {
      setErrorMessage(null);
      setStatusMessage(null);
    },
    onSuccess: () => {
      setStatusMessage("Question solution regenerated.");
      queryClient.invalidateQueries({ queryKey: ["answer-bank", activeExamId] });
    },
    onError: (err: Error) => {
      setErrorMessage(err.message || "Failed to regenerate question.");
    },
  });

  const handleFileSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file && activeExamId) {
      uploadBankMutation.mutate(file);
    }
    e.target.value = "";
  };

  const startEditing = (q: QuestionItem, sol?: AnswerSolution) => {
    setEditingQId(q.id);
    setEditExpected(sol?.expected_answer || "");
    setEditDetailed(sol?.detailed_solution || "");
    const existingSteps = sol?.marking_rubrics?.rubric_steps || [];
    setEditSteps(
      existingSteps.length > 0
        ? existingSteps.map((s) => ({ ...s }))
        : [{ step_key: "step_1", description: "Complete solution", maximum_marks: q.maximum_marks }]
    );
  };

  const handleDownloadAnswerBank = () => {
    if (!bankData) return;
    const blob = new Blob([JSON.stringify(bankData, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(bankData.examination?.title || "answer-bank").replace(/\s+/g, "_")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const hasQuestionPaper = Boolean(bankData?.question_file);
  const questions = bankData?.questions || [];
  const sections = bankData?.sections || [];
  const uploadedFiles = bankData?.uploaded_files || [];
  const genJob = bankData?.generation_job;
  const isGenerating = genJob?.status === "PROCESSING";
  const isLocked = Boolean(bankData?.is_locked);
  const isBusy =
    isGenerating ||
    generateFromPaperMutation.isPending ||
    uploadBankMutation.isPending ||
    approveMutation.isPending ||
    unlockMutation.isPending;

  // Group questions by section
  const secById = new Map(sections.map((s) => [s.id, s]));
  const groupedSections: Array<{ key: string; title: string; questions: QuestionItem[] }> = [];
  const groupMap = new Map<string, { key: string; title: string; questions: QuestionItem[] }>();

  for (const q of questions) {
    const sec = q.section_id ? secById.get(q.section_id) : undefined;
    const key = sec ? sec.section_code : "General";
    const title = sec ? sec.title || `Section ${sec.section_code}` : "All Questions";
    if (!groupMap.has(key)) {
      const grp = { key, title, questions: [] };
      groupMap.set(key, grp);
      groupedSections.push(grp);
    }
    groupMap.get(key)!.questions.push(q);
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-serif-editorial text-3xl">Answer Bank Engine</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Generate or upload solutions into one common editable, version-controlled Answer Bank.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={activeExamId}
            onChange={(e) => {
              setSelectedExamId(e.target.value);
              setEditingQId(null);
              setStatusMessage(null);
              setErrorMessage(null);
            }}
            className="px-3 py-2 text-xs rounded-md border border-[var(--border)] bg-[var(--surface)]"
          >
            {(examsData?.examinations || []).map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.title} {ex.subjects?.name ? `(${ex.subjects.name})` : ""}
              </option>
            ))}
          </select>

          {activeExamId && isLocked ? (
            <button
              type="button"
              onClick={() => {
                if (
                  window.confirm(
                    "Unlocking this Answer Bank will create a new editable draft revision while preserving the current approved version. Continue?"
                  )
                ) {
                  unlockMutation.mutate();
                }
              }}
              disabled={unlockMutation.isPending}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md border border-[var(--warning)] text-[var(--warning)] text-xs font-medium hover:bg-[var(--warning)]/10"
            >
              <Unlock className="w-4 h-4" />
              <span>{unlockMutation.isPending ? "Unlocking..." : "Unlock & Edit Answer Bank"}</span>
            </button>
          ) : (
            activeExamId && (
              <button
                type="button"
                onClick={() => {
                  if (
                    window.confirm(
                      "Approve this answer bank? This version will be locked and used to evaluate student submissions."
                    )
                  ) {
                    approveMutation.mutate();
                  }
                }}
                disabled={approveMutation.isPending || !bankData?.answer_bank || isGenerating}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-[var(--success)] text-white text-xs font-medium disabled:opacity-50"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>{approveMutation.isPending ? "Approving..." : "Approve & Lock Answer Bank"}</span>
              </button>
            )
          )}
        </div>
      </div>

      {/* Alerts */}
      {genJob?.subject_mismatch_warning && (
        <div className="p-3 rounded-md border border-[var(--warning)]/40 bg-[var(--warning)]/10 text-xs text-[var(--warning)] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{genJob.subject_mismatch_warning}</span>
        </div>
      )}

      {errorMessage && (
        <div className="p-3 rounded-md border border-[var(--error)]/40 bg-[var(--error)]/10 text-xs text-[var(--error)] flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {statusMessage && (
        <div className="p-3 rounded-md border border-[var(--success)]/40 bg-[var(--success)]/10 text-xs text-[var(--success)] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      )}

      {/* Two Input Methods */}
      {activeExamId && !isLoading && (
        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-sm font-medium">
                {bankData?.examination?.title || activeExam?.title} ({bankData?.examination?.subjects?.name || "Subject"})
              </h2>
              <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                {hasQuestionPaper ? (
                  <>
                    Question paper attached:{" "}
                    <span className="font-mono-code text-[var(--text-primary)]">
                      {bankData?.question_file?.file_name}
                    </span>{" "}
                    ({bankData?.question_file?.page_count || 1} page
                    {bankData?.question_file?.page_count === 1 ? "" : "s"})
                  </>
                ) : (
                  <>
                    No question paper uploaded for this exam yet.{" "}
                    <Link
                      href={`/admin/examinations/new?examId=${activeExamId}`}
                      className="text-[var(--accent)] hover:underline"
                    >
                      Upload question paper
                    </Link>{" "}
                    to enable AI generation.
                  </>
                )}
              </p>
            </div>
            {isLocked && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[var(--success)]/15 text-[var(--success)] text-xs font-medium">
                <Lock className="w-3.5 h-3.5" />
                Answer Bank Approved & Locked
              </span>
            )}
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--bg)] flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Sparkles className="w-4 h-4 text-[var(--accent)]" />
                  <span>Option 1 — Generate Answer Bank with AI</span>
                </div>
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Reads all pages in batches, detects every question & internal choice, and saves step-wise solutions incrementally.
                </p>
              </div>
              <button
                type="button"
                onClick={() => generateFromPaperMutation.mutate()}
                disabled={isBusy || isLocked || !hasQuestionPaper}
                className="inline-flex items-center justify-center gap-2 px-3.5 py-2 rounded-md bg-[var(--accent)] text-white text-xs font-medium disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>
                  {isGenerating
                    ? "Generating in Background..."
                    : (bankData?.summary?.missing_answers || 0) > 0 && questions.length > 0
                    ? `Generate Missing Answers (${bankData?.summary?.missing_answers})`
                    : "Generate Answer Bank with AI"}
                </span>
              </button>
            </div>

            <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--bg)] flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Upload className="w-4 h-4 text-[var(--accent)]" />
                  <span>Option 2 — Upload Your Own Answer Bank</span>
                </div>
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Upload a printed or handwritten solution booklet (PDF, PNG, JPG). Answers are extracted via OCR into this workspace.
                </p>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={handleFileSelected}
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isBusy || isLocked}
                className="inline-flex items-center justify-center gap-2 px-3.5 py-2 rounded-md border border-[var(--border)] bg-[var(--surface)] hover:border-[var(--accent)] text-xs font-medium disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{uploadBankMutation.isPending ? "Extracting Answers (OCR)..." : "Upload Answer Bank (PDF / Image)"}</span>
              </button>
            </div>
          </div>

          {uploadedFiles.length > 0 && (
            <div className="pt-3 border-t border-[var(--border)] flex flex-wrap items-center gap-2">
              <span className="text-xs text-[var(--text-secondary)]">Uploaded Keys:</span>
              {uploadedFiles.map((f) => (
                <div
                  key={f.storage_path}
                  className="inline-flex items-center gap-2 px-2.5 py-1 rounded border border-[var(--border)] bg-[var(--bg)] text-xs"
                >
                  <FileText className="w-3.5 h-3.5 text-[var(--accent)]" />
                  <span className="font-mono-code">{f.name}</span>
                  {f.signed_url && (
                    <a
                      href={f.signed_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline"
                    >
                      <span>View</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Live Generation Progress */}
      {genJob && (genJob.status === "PROCESSING" || genJob.status === "PARTIAL_FAILED" || genJob.status === "FAILED") && (
        <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2 font-medium">
              {genJob.status === "PROCESSING" ? (
                <RefreshCw className="w-3.5 h-3.5 animate-spin text-[var(--accent)]" />
              ) : (
                <AlertTriangle className="w-3.5 h-3.5 text-[var(--warning)]" />
              )}
              <span>{genJob.stage}</span>
            </div>
            <span className="font-mono-code text-[var(--text-secondary)]">
              {genJob.completed_questions}/{genJob.total_questions || "?"} questions
            </span>
          </div>

          {genJob.total_questions > 0 && (
            <div className="h-2 w-full rounded bg-[var(--surface-muted)] overflow-hidden">
              <div
                className="h-full bg-[var(--accent)] transition-all duration-300"
                style={{
                  width: `${Math.min(100, Math.round((genJob.completed_questions / genJob.total_questions) * 100))}%`,
                }}
              />
            </div>
          )}

          {genJob.sections_progress && genJob.sections_progress.length > 0 && (
            <div className="flex flex-wrap gap-2 text-[11px] font-mono-code">
              {genJob.sections_progress.map((sp) => (
                <span key={sp.section_code} className="px-2 py-0.5 rounded bg-[var(--bg)] border border-[var(--border)]">
                  Section {sp.section_code}: {sp.completed}/{sp.total}
                </span>
              ))}
            </div>
          )}

          {genJob.user_message && (
            <div className="flex items-center justify-between gap-3 pt-1">
              <p className="text-xs text-[var(--warning)]">{genJob.user_message}</p>
              <button
                type="button"
                onClick={() => generateFromPaperMutation.mutate()}
                disabled={isLocked || generateFromPaperMutation.isPending}
                className="px-3 py-1.5 rounded bg-[var(--accent)] text-white text-xs font-medium shrink-0"
              >
                Retry Remaining Answers
              </button>
            </div>
          )}
        </div>
      )}

      {/* Common Workspace Summary & Actions */}
      {bankData && (questions.length > 0 || bankData.answer_bank) && (
        <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex flex-wrap items-center gap-4">
            <div>
              <span className="text-[var(--text-secondary)]">Answers: </span>
              <span className="font-mono-code font-medium">
                {bankData.summary.completed_answers}/{bankData.summary.total_questions}
              </span>
              {bankData.summary.missing_answers > 0 && (
                <span className="ml-2 text-[var(--warning)]">
                  ({bankData.summary.missing_answers} missing)
                </span>
              )}
            </div>
            <div>
              <span className="text-[var(--text-secondary)]">Marks: </span>
              <span className="font-mono-code font-medium">
                {bankData.summary.counted_marks}/{bankData.summary.maximum_marks}
              </span>
            </div>
            <div>
              <span className="text-[var(--text-secondary)]">Version: </span>
              <span className="font-mono-code font-medium">v{bankData.answer_bank?.current_version || 1}</span>
            </div>
            <span className="px-2 py-0.5 rounded bg-[var(--surface-muted)] font-mono-code">
              {bankData.status_label}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowVersions((v) => !v)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-[var(--border)] hover:border-[var(--accent)]"
            >
              <History className="w-3.5 h-3.5" />
              <span>Versions</span>
            </button>
            <button
              type="button"
              onClick={handleDownloadAnswerBank}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-[var(--border)] hover:border-[var(--accent)]"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Download</span>
            </button>
          </div>
        </div>
      )}

      {/* Version History */}
      {showVersions && (
        <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <h3 className="font-medium">Version History</h3>
            <button type="button" onClick={() => setShowVersions(false)} className="text-[var(--text-secondary)]">
              <X className="w-4 h-4" />
            </button>
          </div>
          {(versionsData?.versions || []).length === 0 ? (
            <p className="text-[var(--text-secondary)]">No approved version snapshots yet.</p>
          ) : (
            <div className="space-y-1.5">
              {(versionsData?.versions || []).map((v) => (
                <div key={v.id} className="p-2 rounded bg-[var(--bg)] border border-[var(--border)] flex items-center justify-between">
                  <span>
                    <strong className="font-mono-code">v{v.version_number}</strong> — {v.change_summary}
                  </span>
                  <span className="font-mono-code text-[var(--text-secondary)]">
                    {new Date(v.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Questions & Solutions Workspace */}
      {isLoading ? (
        <div className="h-48 rounded-md bg-[var(--surface-muted)] animate-pulse" />
      ) : questions.length === 0 ? (
        <div className="p-8 rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)] text-center text-xs text-[var(--text-secondary)]">
          No questions or solutions in this Answer Bank yet. Click <strong>Generate Answer Bank with AI</strong> or{" "}
          <strong>Upload Your Own Answer Bank</strong> above.
        </div>
      ) : (
        <div className="space-y-5">
          {groupedSections.map((sec) => {
            const isCollapsed = Boolean(collapsedSections[sec.key]);
            return (
              <div key={sec.key} className="rounded-md border border-[var(--border)] bg-[var(--surface)] overflow-hidden">
                <button
                  type="button"
                  onClick={() => setCollapsedSections((p) => ({ ...p, [sec.key]: !p[sec.key] }))}
                  className="w-full px-5 py-3 bg-[var(--surface-muted)]/60 border-b border-[var(--border)] flex items-center justify-between text-left"
                >
                  <div className="flex items-center gap-2 text-sm font-medium">
                    {isCollapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                    <span>{sec.title}</span>
                  </div>
                  <span className="text-xs font-mono-code text-[var(--text-secondary)]">
                    {sec.questions.length} question{sec.questions.length === 1 ? "" : "s"}
                  </span>
                </button>

                {!isCollapsed && (
                  <div className="divide-y divide-[var(--border)]">
                    {sec.questions.map((q) => {
                      const sol = bankData?.solutions?.find((s) => s.question_id === q.id);
                      const steps = sol?.marking_rubrics?.rubric_steps || [];
                      const isEditing = editingQId === q.id;

                      return (
                        <div key={q.id} className="p-5 space-y-4">
                          <div className="flex items-start justify-between gap-4">
                            <div>
                              <div className="flex flex-wrap items-center gap-2 text-xs font-mono-code text-[var(--text-secondary)]">
                                <span className="font-semibold text-[var(--text-primary)]">Q{q.question_number}</span>
                                <span>·</span>
                                <span>{q.maximum_marks} marks</span>
                                {sol && (
                                  <>
                                    <span>·</span>
                                    <span className="px-1.5 py-0.5 rounded bg-[var(--surface-muted)]">
                                      {sourceLabel(sol.answer_source)}
                                    </span>
                                    <span className="text-[var(--accent)]">
                                      {sol.verification_status} (v{sol.version_number})
                                    </span>
                                  </>
                                )}
                              </div>
                              <div className="text-sm font-medium mt-1.5 whitespace-pre-wrap">
                                <MathText latex={q.question_text} />
                              </div>
                            </div>

                            {!isLocked && (
                              <div className="flex items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => (isEditing ? setEditingQId(null) : startEditing(q, sol))}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-[var(--border)] text-xs hover:border-[var(--accent)]"
                                >
                                  <Edit3 className="w-3.5 h-3.5" />
                                  <span>{isEditing ? "Cancel" : "Edit"}</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => regenerateMutation.mutate(q.id)}
                                  disabled={regenerateMutation.isPending}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-[var(--border)] text-xs hover:border-[var(--accent)] disabled:opacity-50"
                                >
                                  <RefreshCw className="w-3.5 h-3.5" />
                                  <span>Regenerate</span>
                                </button>
                              </div>
                            )}
                          </div>

                          {isEditing ? (
                            <div className="p-4 rounded-md border border-[var(--accent)]/40 bg-[var(--bg)] space-y-4 text-xs">
                              <div>
                                <label className="block font-medium mb-1">Expected Final Answer</label>
                                <input
                                  type="text"
                                  value={editExpected}
                                  onChange={(e) => setEditExpected(e.target.value)}
                                  className="w-full px-3 py-2 rounded border border-[var(--border)] bg-[var(--surface)]"
                                />
                              </div>
                              <div>
                                <label className="block font-medium mb-1">Detailed Step-by-Step Solution</label>
                                <textarea
                                  rows={5}
                                  value={editDetailed}
                                  onChange={(e) => setEditDetailed(e.target.value)}
                                  className="w-full px-3 py-2 rounded border border-[var(--border)] bg-[var(--surface)] font-mono-code"
                                />
                              </div>
                              <div className="space-y-2">
                                <div className="flex items-center justify-between">
                                  <label className="font-medium">
                                    Step-wise Marking Rubric (Sum:{" "}
                                    {editSteps.reduce((acc, s) => acc + Number(s.maximum_marks || 0), 0)} / {q.maximum_marks})
                                  </label>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setEditSteps((prev) => [
                                        ...prev,
                                        { step_key: `step_${prev.length + 1}`, description: "", maximum_marks: 0.5 },
                                      ])
                                    }
                                    className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline"
                                  >
                                    <Plus className="w-3.5 h-3.5" /> Add Step
                                  </button>
                                </div>
                                {editSteps.map((st, idx) => (
                                  <div key={idx} className="flex items-center gap-2">
                                    <input
                                      type="text"
                                      value={st.description}
                                      onChange={(e) =>
                                        setEditSteps((prev) =>
                                          prev.map((item, i) => (i === idx ? { ...item, description: e.target.value } : item))
                                        )
                                      }
                                      placeholder="Step criterion"
                                      className="flex-1 px-2.5 py-1.5 rounded border border-[var(--border)] bg-[var(--surface)]"
                                    />
                                    <input
                                      type="number"
                                      step="0.25"
                                      value={st.maximum_marks}
                                      onChange={(e) =>
                                        setEditSteps((prev) =>
                                          prev.map((item, i) =>
                                            i === idx ? { ...item, maximum_marks: Number(e.target.value) } : item
                                          )
                                        )
                                      }
                                      className="w-20 px-2.5 py-1.5 rounded border border-[var(--border)] bg-[var(--surface)] font-mono-code"
                                    />
                                    <button
                                      type="button"
                                      onClick={() => setEditSteps((prev) => prev.filter((_, i) => i !== idx))}
                                      className="p-1.5 text-[var(--error)]"
                                    >
                                      <Trash2 className="w-3.5 h-3.5" />
                                    </button>
                                  </div>
                                ))}
                              </div>
                              <div className="flex justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={() => saveEditMutation.mutate(q.id)}
                                  disabled={saveEditMutation.isPending}
                                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded bg-[var(--accent)] text-white font-medium"
                                >
                                  <Save className="w-3.5 h-3.5" />
                                  <span>{saveEditMutation.isPending ? "Saving..." : "Save Draft"}</span>
                                </button>
                              </div>
                            </div>
                          ) : sol ? (
                            <div className="grid md:grid-cols-2 gap-4 pt-2 text-xs">
                              <div className="space-y-2">
                                <p className="font-medium text-[var(--text-secondary)]">Expected Solution</p>
                                <div className="p-3 rounded bg-[var(--bg)] border border-[var(--border)] whitespace-pre-wrap">
                                  <MathText latex={sol.detailed_solution || sol.expected_answer} />
                                </div>
                              </div>
                              <div className="space-y-2">
                                <p className="font-medium text-[var(--text-secondary)]">Step-wise Marking Rubric</p>
                                <div className="space-y-1.5">
                                  {steps.map((st) => (
                                    <div
                                      key={st.step_key}
                                      className="p-2 rounded bg-[var(--bg)] border border-[var(--border)] flex items-center justify-between gap-2"
                                    >
                                      <span>{st.description}</span>
                                      <span className="font-mono-code font-medium shrink-0">{st.maximum_marks}m</span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            </div>
                          ) : (
                            <p className="text-xs text-[var(--warning)]">
                              Answer missing for this question. Click Generate Missing Answers or Edit to add manually.
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function AnswerBankPage() {
  return (
    <Suspense fallback={<div className="h-48 rounded-md bg-[var(--surface-muted)] animate-pulse" />}>
      <AnswerBankContent />
    </Suspense>
  );
}

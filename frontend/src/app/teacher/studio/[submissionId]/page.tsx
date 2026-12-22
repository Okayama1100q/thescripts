"use client";

import React, { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eraser,
  ExternalLink,
  Pen,
  RefreshCw,
  RotateCw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { MathText } from "@/components/math-text";

interface StepEval {
  rubric_step_id: string;
  description: string;
  maximum_marks: number;
  ai_awarded_marks: number;
  teacher_awarded_marks: number | null;
  final_awarded_marks: number;
  status: string;
  evidence: string;
  page_number: number | null;
  feedback: string;
}

interface QuestionEval {
  id: string;
  question_id: string;
  question_number: string;
  maximum_marks: number;
  ai_awarded_marks: number;
  final_awarded_marks: number;
  status: string;
  review_required: boolean;
  has_teacher_override: boolean;
  is_approved: boolean;
  ai_feedback: string;
  teacher_comments: string | null;
  step_evaluations: StepEval[];
}

interface StudioPayload {
  submission: { id: string; status: string; profiles?: { full_name: string; email: string } };
  examination: { id: string; title: string; maximum_marks: number };
  question_paper_url: string | null;
  pages: Array<{
    id: string;
    page_number: number;
    signed_url: string;
    original_signed_url?: string;
    is_pdf?: boolean;
    original_is_pdf?: boolean;
  }>;
  questions: Array<{ id: string; question_number: string; question_text: string; maximum_marks: number }>;
  solutions: Array<{ question_id: string; expected_answer: string; detailed_solution: string }>;
  student_answers: Array<{ question_id: string; extracted_answer_text: string; page_numbers: number[] }>;
  evaluation: { id: string; ai_total_marks: number; final_total_marks: number; maximum_marks: number; percentage: number } | null;
  question_evaluations: QuestionEval[];
}

export default function EvaluationStudioWorkspacePage() {
  const params = useParams<{ submissionId: string }>();
  const submissionId = params.submissionId;
  const queryClient = useQueryClient();

  const [selectedQIndex, setSelectedQIndex] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [tool, setTool] = useState<"tick" | "cross" | "pen" | "eraser">("tick");
  const [stepDrafts, setStepDrafts] = useState<Record<string, number>>({});
  const [teacherComment, setTeacherComment] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [isDrawing, setIsDrawing] = useState(false);

  const { data, isLoading, error } = useQuery<StudioPayload>({
    queryKey: ["studio", submissionId],
    queryFn: () => apiFetch(`/evaluation/studio/${submissionId}`),
  });

  const questions = data?.questions || [];
  const activeQ = questions[selectedQIndex];
  const activeQE = data?.question_evaluations?.find((qe) => qe.question_id === activeQ?.id);
  const activeSol = data?.solutions?.find((s) => s.question_id === activeQ?.id);
  const activeAnswer = data?.student_answers?.find((a) => a.question_id === activeQ?.id);

  useEffect(() => {
    if (activeQE) {
      const next: Record<string, number> = {};
      for (const st of activeQE.step_evaluations || []) {
        next[st.rubric_step_id] = st.final_awarded_marks;
      }
      setStepDrafts(next);
      setTeacherComment(activeQE.teacher_comments || "");
    }
  }, [activeQE]);

  // Keyboard shortcuts: J / K for next/prev question, A for approve question
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "j" || e.key === "ArrowRight") {
        setSelectedQIndex((i) => Math.min(questions.length - 1, i + 1));
      } else if (e.key === "k" || e.key === "ArrowLeft") {
        setSelectedQIndex((i) => Math.max(0, i - 1));
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [questions.length]);

  const saveMarksMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/evaluation/studio/${submissionId}/questions/${activeQ.id}/marks`, {
        method: "PUT",
        body: JSON.stringify({
          step_awards: stepDrafts,
          teacher_comments: teacherComment,
          reason: "Teacher adjustment in Evaluation Studio",
        }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["studio", submissionId] }),
  });

  const approveQMutation = useMutation({
    mutationFn: () => apiFetch(`/evaluation/studio/${submissionId}/questions/${activeQ.id}/approve`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["studio", submissionId] }),
  });

  const approvePaperMutation = useMutation({
    mutationFn: () => apiFetch(`/evaluation/studio/${submissionId}/approve-paper`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["studio", submissionId] }),
  });

  const reEvalMutation = useMutation({
    mutationFn: () => apiFetch(`/evaluation/studio/${submissionId}/re-evaluate`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["studio", submissionId] }),
  });

  const annotationMutation = useMutation({
    mutationFn: (payload: { page_number: number; annotation_type: string; coordinates: { x: number; y: number } }) =>
      apiFetch(`/evaluation/studio/${submissionId}/annotations`, {
        method: "POST",
        body: JSON.stringify({ ...payload, question_id: activeQ?.id }),
      }),
  });

  function handleCanvasMouseDown(e: React.MouseEvent<HTMLCanvasElement>) {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    if (tool === "tick") {
      ctx.strokeStyle = "#16865D";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(x - 8, y);
      ctx.lineTo(x - 2, y + 7);
      ctx.lineTo(x + 12, y - 10);
      ctx.stroke();
      annotationMutation.mutate({
        page_number: currentPage,
        annotation_type: "tick",
        coordinates: { x: x / rect.width, y: y / rect.height },
      });
    } else if (tool === "cross") {
      ctx.strokeStyle = "#DC4545";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(x - 8, y - 8);
      ctx.lineTo(x + 8, y + 8);
      ctx.moveTo(x - 8, y + 8);
      ctx.lineTo(x + 8, y - 8);
      ctx.stroke();
      annotationMutation.mutate({
        page_number: currentPage,
        annotation_type: "cross",
        coordinates: { x: x / rect.width, y: y / rect.height },
      });
    } else {
      setIsDrawing(true);
      ctx.beginPath();
      ctx.moveTo(x, y);
    }
  }

  function handleCanvasMouseMove(e: React.MouseEvent<HTMLCanvasElement>) {
    if (!isDrawing) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    if (tool === "eraser") {
      ctx.clearRect(x - 10, y - 10, 20, 20);
    } else if (tool === "pen") {
      ctx.strokeStyle = "#315CF5";
      ctx.lineWidth = 2;
      ctx.lineTo(x, y);
      ctx.stroke();
    }
  }

  if (isLoading) {
    return <div className="h-[80vh] rounded-md bg-[var(--surface-muted)] animate-pulse" />;
  }
  if (error || !data) {
    return (
      <div className="p-6 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-sm text-[var(--error)]">
        Could not load Evaluation Studio: {error instanceof Error ? error.message : "Not found"}
      </div>
    );
  }

  const activePageObj = data.pages.find((p) => p.page_number === currentPage) || data.pages[0];

  return (
    <div className="space-y-4">
      {/* Studio Top Bar */}
      <div className="p-3 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs text-[var(--text-secondary)]">{data.examination.title}</p>
          <p className="text-sm font-medium">
            {data.submission.profiles?.full_name || "Student"} ·{" "}
            <span className="font-mono-code text-[var(--accent)]">
              {data.evaluation?.final_total_marks ?? 0} / {data.examination.maximum_marks}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => reEvalMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[var(--border)] text-xs font-medium"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Re-evaluate
          </button>
          <button
            type="button"
            onClick={() => approvePaperMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[var(--success)] text-white text-xs font-medium"
          >
            <CheckCircle2 className="w-3.5 h-3.5" /> Approve Paper
          </button>
        </div>
      </div>

      {/* Three-panel desktop layout */}
      <div className="grid lg:grid-cols-12 gap-4 min-h-[75vh]">
        {/* LEFT PANEL: Original Question Paper + Question Navigation */}
        <div className="lg:col-span-3 rounded-md border border-[var(--border)] bg-[var(--surface)] p-3 space-y-3 overflow-y-auto max-h-[78vh]">
          {data.question_paper_url && (
            <div className="space-y-1.5">
              <p className="text-xs font-mono-code uppercase text-[var(--text-secondary)]">Original Question Paper</p>
              <iframe src={data.question_paper_url} className="w-full h-56 rounded border border-[var(--border)]" title="Question Paper" />
            </div>
          )}
          <p className="text-xs font-mono-code uppercase text-[var(--text-secondary)] px-1">
            Questions ({questions.length}) · [J/K]
          </p>
          {questions.map((q, idx) => {
            const qe = data.question_evaluations.find((item) => item.question_id === q.id);
            const isActive = idx === selectedQIndex;
            return (
              <button
                key={q.id}
                type="button"
                onClick={() => setSelectedQIndex(idx)}
                className={`w-full text-left p-2.5 rounded border text-xs transition-colors flex items-center justify-between ${
                  isActive
                    ? "border-[var(--accent)] bg-[var(--accent)]/10"
                    : "border-[var(--border)] hover:bg-[var(--surface-muted)]"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className="font-mono-code font-medium">Q{q.question_number}</span>
                  {qe?.review_required && <AlertTriangle className="w-3.5 h-3.5 text-[var(--warning)]" />}
                  {qe?.is_approved && <Check className="w-3.5 h-3.5 text-[var(--success)]" />}
                </div>
                <span className="font-mono-code">
                  {qe ? `${qe.final_awarded_marks}/${q.maximum_marks}` : `0/${q.maximum_marks}`}
                </span>
              </button>
            );
          })}
        </div>

        {/* CENTRE PANEL: Handwritten Booklet Viewer + Annotation Canvas */}
        <div className="lg:col-span-5 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-col overflow-hidden">
          <div className="p-2.5 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-1">
              <button type="button" onClick={() => setZoom((z) => Math.max(0.5, z - 0.15))} className="p-1.5 rounded border border-[var(--border)]" title="Zoom out">
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <span className="font-mono-code px-1.5">{Math.round(zoom * 100)}%</span>
              <button type="button" onClick={() => setZoom((z) => Math.min(2.2, z + 0.15))} className="p-1.5 rounded border border-[var(--border)]" title="Zoom in">
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
              <button type="button" onClick={() => setRotation((r) => (r + 90) % 360)} className="p-1.5 rounded border border-[var(--border)]" title="Rotate">
                <RotateCw className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="flex items-center gap-1">
              {(["tick", "cross", "pen", "eraser"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTool(t)}
                  className={`px-2 py-1 rounded border capitalize ${
                    tool === t ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--accent)]" : "border-[var(--border)]"
                  }`}
                >
                  {t === "pen" ? <Pen className="w-3.5 h-3.5" /> : t === "eraser" ? <Eraser className="w-3.5 h-3.5" /> : t}
                </button>
              ))}
              {activePageObj?.original_signed_url && (
                <a
                  href={activePageObj.original_signed_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[var(--border)] hover:border-[var(--accent)] text-[var(--accent)] ml-1"
                  title="Open Original Uploaded PDF"
                >
                  <ExternalLink className="w-3 h-3" />
                  <span>PDF</span>
                </a>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-auto bg-[var(--surface-muted)] p-4 flex items-center justify-center relative">
            {activePageObj ? (
              activePageObj.is_pdf || /\.pdf(\?|$)/i.test(activePageObj.signed_url || "") ? (
                <iframe
                  src={`${activePageObj.signed_url}#zoom=${Math.round(zoom * 100)}`}
                  className="w-full h-[66vh] rounded border border-[var(--border)] bg-white"
                  title={`Answer Booklet Page ${activePageObj.page_number}`}
                />
              ) : (
                <div
                  className="relative inline-block shadow-sm"
                  style={{ transform: `scale(${zoom}) rotate(${rotation}deg)`, transformOrigin: "center" }}
                >
                  <img src={activePageObj.signed_url} alt={`Page ${activePageObj.page_number}`} className="max-w-full rounded" />
                  <canvas
                    ref={canvasRef}
                    width={600}
                    height={820}
                    onMouseDown={handleCanvasMouseDown}
                    onMouseMove={handleCanvasMouseMove}
                    onMouseUp={() => setIsDrawing(false)}
                    onMouseLeave={() => setIsDrawing(false)}
                    className="absolute inset-0 w-full h-full cursor-crosshair"
                  />
                </div>
              )
            ) : (
              <p className="text-xs text-[var(--text-secondary)]">No answer pages uploaded.</p>
            )}
          </div>

          <div className="p-2 border-t border-[var(--border)] flex items-center justify-between text-xs">
            <button
              type="button"
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[var(--border)]"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <span className="font-mono-code">
              Page {currentPage} of {data.pages.length || 1}
            </span>
            <button
              type="button"
              onClick={() => setCurrentPage((p) => Math.min(data.pages.length || 1, p + 1))}
              className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[var(--border)]"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* RIGHT PANEL: Question, Expected Solution, Extracted Answer & Step Marks */}
        <div className="lg:col-span-4 rounded-md border border-[var(--border)] bg-[var(--surface)] p-4 space-y-4 overflow-y-auto max-h-[78vh]">
          {activeQ && (
            <>
              <div>
                <div className="flex items-center justify-between text-xs font-mono-code text-[var(--text-secondary)]">
                  <span>Question {activeQ.question_number}</span>
                  <span>Max {activeQ.maximum_marks} marks</span>
                </div>
                <p className="text-sm font-medium mt-1">{activeQ.question_text}</p>
              </div>

              {activeSol && (
                <div className="p-2.5 rounded bg-[var(--bg)] border border-[var(--border)] text-xs">
                  <p className="font-medium text-[var(--text-secondary)] mb-1">Expected Answer</p>
                  <MathText latex={activeSol.expected_answer} />
                </div>
              )}

              {activeAnswer && (
                <div className="p-2.5 rounded bg-[var(--bg)] border border-[var(--border)] text-xs">
                  <p className="font-medium text-[var(--text-secondary)] mb-1">Extracted Student Answer</p>
                  <p className="whitespace-pre-wrap">{activeAnswer.extracted_answer_text || "No text extracted."}</p>
                </div>
              )}

              <div className="space-y-2">
                <p className="text-xs font-medium text-[var(--text-secondary)]">Step-by-step Evaluation</p>
                {(activeQE?.step_evaluations || []).map((st) => (
                  <div key={st.rubric_step_id} className="p-2.5 rounded border border-[var(--border)] bg-[var(--bg)] text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{st.description}</span>
                      <div className="flex items-center gap-1 shrink-0">
                        <input
                          type="number"
                          step="0.5"
                          min={0}
                          max={st.maximum_marks}
                          value={stepDrafts[st.rubric_step_id] ?? st.final_awarded_marks}
                          onChange={(e) =>
                            setStepDrafts((prev) => ({
                              ...prev,
                              [st.rubric_step_id]: Number(e.target.value),
                            }))
                          }
                          className="w-16 px-1.5 py-0.5 rounded border border-[var(--border)] bg-[var(--surface)] font-mono-code text-right"
                        />
                        <span className="font-mono-code text-[var(--text-secondary)]">/ {st.maximum_marks}</span>
                      </div>
                    </div>
                    <p className="text-[11px] text-[var(--text-secondary)]">Evidence: {st.evidence}</p>
                    <p className="text-[11px] text-[var(--accent)]">AI: {st.ai_awarded_marks}m · {st.feedback}</p>
                  </div>
                ))}
              </div>

              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Teacher Comments</label>
                <textarea
                  rows={2}
                  value={teacherComment}
                  onChange={(e) => setTeacherComment(e.target.value)}
                  className="w-full px-2.5 py-1.5 text-xs rounded border border-[var(--border)] bg-[var(--bg)]"
                  placeholder="Add feedback for student..."
                />
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => saveMarksMutation.mutate()}
                  className="px-3 py-1.5 rounded bg-[var(--accent)] text-white text-xs font-medium"
                >
                  Save Marks
                </button>
                <button
                  type="button"
                  onClick={() => approveQMutation.mutate()}
                  className="px-3 py-1.5 rounded border border-[var(--success)] text-[var(--success)] text-xs font-medium"
                >
                  Approve Question
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedQIndex((i) => Math.min(questions.length - 1, i + 1))}
                  className="ml-auto px-3 py-1.5 rounded border border-[var(--border)] text-xs"
                >
                  Next Question
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

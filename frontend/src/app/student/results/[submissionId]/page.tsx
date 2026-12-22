"use client";

import React from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { MathText } from "@/components/math-text";

interface StudentResultPayload {
  examination: { title: string; maximum_marks: number; pass_marks: number; subjects?: { name: string } };
  evaluation: { final_total_marks: number; maximum_marks: number; percentage: number; evaluated_pdf_url: string | null };
  question_evaluations: Array<{
    question_id: string;
    question_number: string;
    maximum_marks: number;
    final_awarded_marks: number;
    ai_feedback: string;
    teacher_comments: string | null;
    step_evaluations: Array<{
      rubric_step_id: string;
      description: string;
      maximum_marks: number;
      final_awarded_marks: number;
      feedback: string;
    }>;
  }>;
  solutions: Array<{ question_id: string; expected_answer: string; detailed_solution: string }>;
}

export default function StudentResultDetailPage() {
  const params = useParams<{ submissionId: string }>();
  const { data, isLoading, error } = useQuery<StudentResultPayload>({
    queryKey: ["student-result-detail", params.submissionId],
    queryFn: () => apiFetch(`/results/student/${params.submissionId}`),
  });

  if (isLoading) return <div className="h-64 rounded-md bg-[var(--surface-muted)] animate-pulse" />;
  if (error || !data) {
    return (
      <div className="p-6 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-sm text-[var(--error)]">
        {error instanceof Error ? error.message : "Result unavailable."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-mono-code text-[var(--text-secondary)]">{data.examination.subjects?.name}</p>
          <h1 className="font-serif-editorial text-3xl mt-1">{data.examination.title}</h1>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <p className="text-2xl font-semibold font-mono-code text-[var(--success)]">
              {data.evaluation.final_total_marks} / {data.evaluation.maximum_marks}
            </p>
            <p className="text-xs text-[var(--text-secondary)]">{data.evaluation.percentage}%</p>
          </div>
          {data.evaluation.evaluated_pdf_url && (
            <a
              href={data.evaluation.evaluated_pdf_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-[var(--accent)] text-white text-xs font-medium"
            >
              <Download className="w-4 h-4" /> Evaluated PDF
            </a>
          )}
        </div>
      </div>

      <div className="space-y-4">
        {data.question_evaluations.map((qe) => {
          const sol = data.solutions.find((s) => s.question_id === qe.question_id);
          return (
            <div key={qe.question_id} className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono-code font-medium">Question {qe.question_number}</span>
                <span className="font-mono-code font-semibold">
                  {qe.final_awarded_marks} / {qe.maximum_marks}
                </span>
              </div>

              <div className="space-y-1.5">
                {qe.step_evaluations.map((st) => (
                  <div key={st.rubric_step_id} className="p-2.5 rounded bg-[var(--bg)] border border-[var(--border)] text-xs flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium">{st.description}</p>
                      <p className="text-[var(--text-secondary)] mt-0.5">{st.feedback}</p>
                    </div>
                    <span className="font-mono-code shrink-0">
                      {st.final_awarded_marks}/{st.maximum_marks}
                    </span>
                  </div>
                ))}
              </div>

              {(qe.teacher_comments || qe.ai_feedback) && (
                <p className="text-xs text-[var(--accent)]">
                  Feedback: {qe.teacher_comments || qe.ai_feedback}
                </p>
              )}

              {sol && (
                <div className="p-3 rounded bg-[var(--surface-muted)] text-xs">
                  <p className="font-medium mb-1">Approved Solution</p>
                  <MathText latex={sol.detailed_solution || sol.expected_answer} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

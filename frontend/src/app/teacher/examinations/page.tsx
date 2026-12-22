"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, CheckCircle2, Edit3, FileText, Layers, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface ExamItem {
  id: string;
  title: string;
  exam_date: string;
  start_time: string;
  duration_minutes: number;
  maximum_marks: number;
  pass_marks: number;
  instructions?: string;
  status: string;
  subjects?: { name: string; code: string };
  batches?: { name: string };
}

export default function TeacherExaminationsPage() {
  const queryClient = useQueryClient();
  const [subjectFilter, setSubjectFilter] = useState<"ALL" | "Physics" | "Mathematics">("ALL");

  const { data, isLoading, error } = useQuery<{ examinations: ExamItem[] }>({
    queryKey: ["teacher-examinations"],
    queryFn: () => apiFetch("/examinations"),
  });

  const deleteMutation = useMutation({
    mutationFn: (examId: string) => apiFetch(`/examinations/${examId}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["teacher-examinations"] }),
  });

  const publishMutation = useMutation({
    mutationFn: (examId: string) => apiFetch(`/examinations/${examId}/publish?mode=ACTIVE`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["teacher-examinations"] }),
  });

  const allExams = data?.examinations || [];
  const filtered = allExams.filter((ex) =>
    subjectFilter === "ALL" ? true : ex.subjects?.name === subjectFilter
  );

  const physicsExams = filtered.filter((ex) => ex.subjects?.name === "Physics");
  const mathExams = filtered.filter((ex) => ex.subjects?.name === "Mathematics");

  function renderExamCard(exam: ExamItem) {
    const isAllBatches = (exam.instructions || "").includes("[ALL_BATCHES]");
    const batchLabel = isAllBatches ? "All Batches" : exam.batches?.name || "Unassigned Batch";

    return (
      <div
        key={exam.id}
        className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-col md:flex-row md:items-center md:justify-between gap-4"
      >
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-base font-medium">{exam.title}</span>
            <span
              className={`text-[11px] font-mono-code px-2 py-0.5 rounded ${
                exam.status === "ACTIVE"
                  ? "bg-[var(--success)]/10 text-[var(--success)]"
                  : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"
              }`}
            >
              {exam.status}
            </span>
            <span className="text-[11px] px-2 py-0.5 rounded bg-[var(--accent)]/10 text-[var(--accent)] font-medium">
              {exam.subjects?.name || "Subject"}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1 font-medium text-[var(--text-primary)]">
              <Layers className="w-3.5 h-3.5 text-[var(--accent)]" /> Batch: {batchLabel}
            </span>
            <span className="inline-flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" /> {exam.exam_date} · {exam.start_time}
            </span>
            <span>
              {exam.duration_minutes} mins · {exam.maximum_marks} marks
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Link
            href={`/admin/examinations/new?examId=${exam.id}`}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded border border-[var(--border)] text-xs font-medium hover:border-[var(--accent)]"
          >
            <Edit3 className="w-3.5 h-3.5" /> {exam.status === "DRAFT" ? "Edit Draft" : "Alter"}
          </Link>
          {exam.status === "DRAFT" && (
            <button
              type="button"
              onClick={() => publishMutation.mutate(exam.id)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-[var(--success)] text-white text-xs font-medium"
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> Publish
            </button>
          )}
          <Link
            href={`/admin/answer-bank?examId=${exam.id}`}
            className="px-3 py-1.5 rounded border border-[var(--border)] text-xs font-medium hover:border-[var(--accent)]"
          >
            Answer Bank
          </Link>
          <button
            type="button"
            onClick={() => {
              if (window.confirm(`Delete "${exam.title}"? This cannot be undone.`)) {
                deleteMutation.mutate(exam.id);
              }
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-[var(--border)] text-xs text-[var(--error)] hover:bg-[var(--error)]/5"
            title="Delete examination"
          >
            <Trash2 className="w-3.5 h-3.5" /> Delete
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif-editorial text-3xl">Examinations</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Manage Physics and Mathematics examinations, edit drafts, alter schedules, and assign batches.
          </p>
        </div>
        <Link
          href="/admin/examinations/new"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium"
        >
          <Plus className="w-4 h-4" />
          <span>New Examination</span>
        </Link>
      </div>

      {/* Subject Filter Tabs */}
      <div className="flex items-center gap-2">
        {(["ALL", "Physics", "Mathematics"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setSubjectFilter(tab)}
            className={`px-3.5 py-1.5 rounded-md border text-xs font-medium transition-colors ${
              subjectFilter === tab
                ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--accent)]"
                : "border-[var(--border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            {tab === "ALL" ? `All (${allExams.length})` : tab}
          </button>
        ))}
      </div>

      {error && (
        <div className="p-4 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-sm text-[var(--error)]">
          {error instanceof Error ? error.message : "Failed to load examinations."}
        </div>
      )}

      {isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-20 rounded-md bg-[var(--surface-muted)] animate-pulse" />
          ))}
        </div>
      ) : !filtered.length ? (
        <div className="p-12 text-center rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)]">
          <FileText className="w-8 h-8 mx-auto text-[var(--text-secondary)] mb-3" />
          <p className="text-sm font-medium">No examinations found</p>
        </div>
      ) : (
        <div className="space-y-8">
          {(subjectFilter === "ALL" || subjectFilter === "Physics") && physicsExams.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xs font-mono-code uppercase tracking-wider text-[var(--text-secondary)]">
                Physics Examinations ({physicsExams.length})
              </h2>
              <div className="grid gap-3">{physicsExams.map(renderExamCard)}</div>
            </section>
          )}
          {(subjectFilter === "ALL" || subjectFilter === "Mathematics") && mathExams.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xs font-mono-code uppercase tracking-wider text-[var(--text-secondary)]">
                Mathematics Examinations ({mathExams.length})
              </h2>
              <div className="grid gap-3">{mathExams.map(renderExamCard)}</div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Award } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function StudentResultsListPage() {
  const { data } = useQuery<{
    released_results: Array<{
      submission_id: string;
      final_total_marks: number;
      maximum_marks: number;
      percentage: number;
      examinations?: { title: string; exam_date: string };
    }>;
  }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  const results = data?.released_results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Released Results</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          View your step-wise evaluated marks, teacher feedback, and annotated answer sheets.
        </p>
      </div>

      {!results.length ? (
        <div className="p-12 text-center rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)]">
          <Award className="w-8 h-8 mx-auto text-[var(--text-secondary)] mb-2" />
          <p className="text-sm font-medium">No results released yet</p>
        </div>
      ) : (
        <div className="grid gap-3">
          {results.map((r) => (
            <Link
              key={r.submission_id}
              href={`/student/results/${r.submission_id}`}
              className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] hover:border-[var(--accent)] flex items-center justify-between"
            >
              <div>
                <p className="font-medium">{r.examinations?.title || "Examination"}</p>
                <p className="text-xs text-[var(--text-secondary)]">{r.examinations?.exam_date}</p>
              </div>
              <span className="font-mono-code font-semibold text-[var(--success)]">
                {r.final_total_marks} / {r.maximum_marks} ({r.percentage}%)
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

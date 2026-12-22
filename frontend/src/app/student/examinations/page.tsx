"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function StudentExaminationsListPage() {
  const { data } = useQuery<{
    active_examinations: Array<{ id: string; title: string; duration_minutes: number; maximum_marks: number }>;
    upcoming_examinations: Array<{ id: string; title: string; exam_date: string; maximum_marks: number }>;
  }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  const active = data?.active_examinations || [];
  const upcoming = data?.upcoming_examinations || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">My Examinations</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">All active and scheduled examinations assigned to your batch.</p>
      </div>

      <div className="space-y-3">
        {active.map((ex) => (
          <div key={ex.id} className="p-4 rounded-md border border-[var(--accent)]/40 bg-[var(--surface)] flex items-center justify-between">
            <div>
              <span className="text-[11px] font-mono-code text-[var(--success)]">ACTIVE</span>
              <p className="font-medium">{ex.title}</p>
              <p className="text-xs text-[var(--text-secondary)]">{ex.duration_minutes} mins · {ex.maximum_marks} marks</p>
            </div>
            <Link href={`/student/examinations/${ex.id}`} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[var(--accent)] text-white text-xs font-medium">
              Open <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        ))}
        {upcoming.map((ex) => (
          <div key={ex.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex items-center justify-between">
            <div>
              <span className="text-[11px] font-mono-code text-[var(--text-secondary)]">SCHEDULED</span>
              <p className="font-medium">{ex.title}</p>
              <p className="text-xs text-[var(--text-secondary)]">{ex.exam_date} · {ex.maximum_marks} marks</p>
            </div>
          </div>
        ))}
        {!active.length && !upcoming.length && (
          <p className="text-xs text-[var(--text-secondary)]">No examinations assigned yet.</p>
        )}
      </div>
    </div>
  );
}

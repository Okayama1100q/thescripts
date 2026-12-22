"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function TeacherSubmissionsPage() {
  const { data, isLoading } = useQuery<{
    recent_submissions: Array<{ id: string; status: string; examination_id: string; submitted_at: string | null }>;
  }>({
    queryKey: ["teacher-submissions-list"],
    queryFn: () => apiFetch("/teacher/dashboard"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Submissions</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Track handwritten answer booklet uploads, OCR progress, and evaluation statuses.
        </p>
      </div>

      {isLoading ? (
        <div className="h-32 rounded-md bg-[var(--surface-muted)] animate-pulse" />
      ) : (
        <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
          {(data?.recent_submissions || []).map((s) => (
            <div key={s.id} className="p-4 flex items-center justify-between text-xs">
              <div>
                <p className="font-mono-code font-medium text-sm">{s.id}</p>
                <p className="text-[var(--text-secondary)] mt-0.5">Status: {s.status}</p>
              </div>
              <Link href={`/teacher/studio/${s.id}`} className="px-3 py-1.5 rounded border border-[var(--border)] hover:border-[var(--accent)]">
                Open in Studio
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

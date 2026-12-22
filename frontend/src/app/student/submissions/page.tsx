"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function StudentSubmissionsPage() {
  const { data } = useQuery<{
    submissions: Array<{ id: string; status: string; page_count: number; submitted_at: string | null }>;
  }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  const subs = data?.submissions || [];

  return (
    <div className="space-y-6">
      <h1 className="font-serif-editorial text-3xl">My Submissions</h1>
      {!subs.length ? (
        <p className="text-sm text-[var(--text-secondary)]">No answer booklets submitted yet.</p>
      ) : (
        <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
          {subs.map((s) => (
            <div key={s.id} className="p-4 flex items-center justify-between text-xs">
              <div>
                <p className="font-mono-code font-medium text-sm">{s.id}</p>
                <p className="text-[var(--text-secondary)] mt-0.5">{s.page_count} pages</p>
              </div>
              <span className="px-2 py-0.5 rounded bg-[var(--surface-muted)] font-mono-code">{s.status}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

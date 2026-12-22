"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, PenTool } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function StudioIndexPage() {
  const { data } = useQuery<{
    recent_submissions: Array<{ id: string; status: string; submitted_at: string | null }>;
  }>({
    queryKey: ["teacher-dashboard-studio-list"],
    queryFn: () => apiFetch("/teacher/dashboard"),
  });

  const subs = data?.recent_submissions || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Evaluation Studio</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Select a student submission to open the three-panel handwritten correction workspace.
        </p>
      </div>

      {!subs.length ? (
        <div className="p-12 text-center rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)]">
          <PenTool className="w-8 h-8 mx-auto text-[var(--text-secondary)] mb-3" />
          <p className="text-sm font-medium">No submissions available for evaluation</p>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            When students submit handwritten answer booklets, they will appear here.
          </p>
        </div>
      ) : (
        <div className="grid gap-3">
          {subs.map((s) => (
            <Link
              key={s.id}
              href={`/teacher/studio/${s.id}`}
              className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] hover:border-[var(--accent)] flex items-center justify-between transition-colors"
            >
              <div>
                <p className="text-sm font-mono-code font-medium">Submission {s.id}</p>
                <p className="text-xs text-[var(--text-secondary)] mt-0.5">Status: {s.status}</p>
              </div>
              <ArrowRight className="w-4 h-4 text-[var(--text-secondary)]" />
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

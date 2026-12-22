"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Clock, GraduationCap } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface RegisteredStudent {
  student_id: string;
  profiles?: { id: string; full_name: string; email: string };
  subjects_enrolled?: string[];
  batch_timing?: string;
  roll_number?: string | null;
  created_at?: string;
}

export default function StudentsPage() {
  const { data, isLoading, error } = useQuery<{ students: RegisteredStudent[] }>({
    queryKey: ["teacher-students"],
    queryFn: () => apiFetch("/teacher/students"),
  });

  const students = data?.students || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Registered Students</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Live database view of students enrolled with their subjects and batch timings.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-xs text-[var(--error)]">
          {error instanceof Error ? error.message : "Failed to load students."}
        </div>
      )}

      {isLoading ? (
        <div className="h-32 rounded-md bg-[var(--surface-muted)] animate-pulse" />
      ) : !students.length ? (
        <div className="p-12 text-center rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)]">
          <GraduationCap className="w-8 h-8 mx-auto text-[var(--text-secondary)] mb-2" />
          <p className="text-sm font-medium">No students registered yet</p>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            Students who register on the login page will appear here automatically.
          </p>
        </div>
      ) : (
        <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
          {students.map((s) => (
            <div key={s.student_id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-sm">
              <div>
                <p className="font-medium">{s.profiles?.full_name || "Student"}</p>
                <p className="text-xs text-[var(--text-secondary)]">{s.profiles?.email}</p>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {(s.subjects_enrolled || []).map((subj) => (
                    <span
                      key={subj}
                      className="text-[11px] px-2 py-0.5 rounded bg-[var(--accent)]/10 text-[var(--accent)] font-medium"
                    >
                      {subj}
                    </span>
                  ))}
                </div>
              </div>
              <div className="text-xs text-[var(--text-secondary)] flex items-center gap-1.5 shrink-0">
                <Clock className="w-3.5 h-3.5" />
                <span>{s.batch_timing || "Timing not specified"}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

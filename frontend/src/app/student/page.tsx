"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Award, Calendar, Clock, FileCheck2, Megaphone } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface StudentDashboardData {
  upcoming_examinations: Array<{ id: string; title: string; exam_date: string; start_time: string; maximum_marks: number }>;
  active_examinations: Array<{ id: string; title: string; duration_minutes: number; maximum_marks: number }>;
  submissions: Array<{ id: string; examination_id: string; status: string; page_count: number }>;
  released_results: Array<{
    submission_id: string;
    final_total_marks: number;
    maximum_marks: number;
    percentage: number;
    examinations?: { title: string; subjects?: { name: string } };
  }>;
  announcements: Array<{ id: string; title: string; body: string }>;
}

export default function StudentHomePage() {
  const [userName, setUserName] = useState("Student");

  useEffect(() => {
    setUserName(localStorage.getItem("scripts-name") || "Student");
  }, []);

  const { data, isLoading, error } = useQuery<StudentDashboardData>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch<StudentDashboardData>("/student/dashboard"),
  });

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs font-mono-code uppercase tracking-widest text-[var(--text-secondary)]">
          Student Portal · CBSE Class 12
        </p>
        <h1 className="font-serif-editorial text-4xl mt-1">Welcome, {userName}</h1>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-sm text-[var(--error)]">
          {error instanceof Error ? error.message : "Failed to load student dashboard."}
        </div>
      )}

      {/* Active Examinations */}
      <div className="space-y-3">
        <h2 className="text-sm font-medium text-[var(--text-secondary)] uppercase tracking-wider font-mono-code">
          Active Examinations
        </h2>
        {isLoading ? (
          <div className="h-24 rounded-md bg-[var(--surface-muted)] animate-pulse" />
        ) : !data?.active_examinations?.length ? (
          <div className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] text-xs text-[var(--text-secondary)]">
            No active examinations right now.
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {data.active_examinations.map((ex) => (
              <div key={ex.id} className="p-5 rounded-md border border-[var(--accent)]/40 bg-[var(--surface)] flex items-center justify-between gap-4">
                <div>
                  <span className="text-[11px] font-mono-code text-[var(--success)] uppercase">Live Now</span>
                  <p className="font-medium mt-0.5">{ex.title}</p>
                  <p className="text-xs text-[var(--text-secondary)] mt-1 inline-flex items-center gap-2">
                    <Clock className="w-3.5 h-3.5" /> {ex.duration_minutes} mins · {ex.maximum_marks} marks
                  </p>
                </div>
                <Link
                  href={`/student/examinations/${ex.id}`}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-[var(--accent)] text-white text-xs font-medium shrink-0"
                >
                  <span>Open Exam</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Released Results & Upcoming */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium inline-flex items-center gap-2">
              <Award className="w-4 h-4 text-[var(--success)]" /> Released Results
            </h2>
            <Link href="/student/results" className="text-xs text-[var(--accent)] hover:underline">
              All Results
            </Link>
          </div>
          {!data?.released_results?.length ? (
            <p className="text-xs text-[var(--text-secondary)] py-4">No results released by your teacher yet.</p>
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {data.released_results.map((r) => (
                <Link
                  key={r.submission_id}
                  href={`/student/results/${r.submission_id}`}
                  className="py-3 flex items-center justify-between text-xs hover:text-[var(--accent)]"
                >
                  <div>
                    <p className="font-medium text-sm">{r.examinations?.title || "Examination"}</p>
                    <p className="text-[var(--text-secondary)]">{r.examinations?.subjects?.name}</p>
                  </div>
                  <span className="font-mono-code font-semibold text-sm text-[var(--success)]">
                    {r.final_total_marks}/{r.maximum_marks} ({r.percentage}%)
                  </span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3">
          <h2 className="text-sm font-medium inline-flex items-center gap-2">
            <Calendar className="w-4 h-4 text-[var(--accent)]" /> Upcoming &amp; Announcements
          </h2>
          {(data?.upcoming_examinations || []).map((u) => (
            <div key={u.id} className="p-3 rounded border border-[var(--border)] bg-[var(--bg)] text-xs">
              <p className="font-medium">{u.title}</p>
              <p className="text-[var(--text-secondary)] mt-0.5">
                {u.exam_date} · {u.start_time} · {u.maximum_marks} marks
              </p>
            </div>
          ))}
          {(data?.announcements || []).map((a) => (
            <div key={a.id} className="p-3 rounded border border-[var(--border)] bg-[var(--bg)] text-xs">
              <p className="font-medium inline-flex items-center gap-1.5">
                <Megaphone className="w-3.5 h-3.5 text-[var(--accent)]" /> {a.title}
              </p>
              <p className="text-[var(--text-secondary)] mt-1">{a.body}</p>
            </div>
          ))}
          {!data?.upcoming_examinations?.length && !data?.announcements?.length && (
            <p className="text-xs text-[var(--text-secondary)] py-4">No upcoming tests or announcements.</p>
          )}
        </div>
      </div>

      {/* Submissions */}
      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
        <h2 className="text-sm font-medium inline-flex items-center gap-2 mb-3">
          <FileCheck2 className="w-4 h-4" /> Recent Submissions
        </h2>
        {!data?.submissions?.length ? (
          <p className="text-xs text-[var(--text-secondary)]">You have not submitted any answer sheets yet.</p>
        ) : (
          <div className="divide-y divide-[var(--border)] text-xs">
            {data.submissions.map((s) => (
              <div key={s.id} className="py-2.5 flex items-center justify-between">
                <span className="font-mono-code">{s.id}</span>
                <span className="px-2 py-0.5 rounded bg-[var(--surface-muted)] font-mono-code">{s.status}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

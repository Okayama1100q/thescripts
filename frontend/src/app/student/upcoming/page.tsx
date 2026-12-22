"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function StudentUpcomingPage() {
  const { data } = useQuery<{
    upcoming_examinations: Array<{ id: string; title: string; exam_date: string; start_time: string; maximum_marks: number }>;
  }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  const upcoming = data?.upcoming_examinations || [];

  return (
    <div className="space-y-6">
      <h1 className="font-serif-editorial text-3xl">Upcoming Tests</h1>
      {!upcoming.length ? (
        <p className="text-sm text-[var(--text-secondary)]">No upcoming tests scheduled.</p>
      ) : (
        <div className="space-y-3">
          {upcoming.map((u) => (
            <div key={u.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]">
              <p className="font-medium">{u.title}</p>
              <p className="text-xs text-[var(--text-secondary)] mt-1">
                {u.exam_date} at {u.start_time} · {u.maximum_marks} marks
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

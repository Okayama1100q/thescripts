"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function StudentAnnouncementsPage() {
  const { data } = useQuery<{ announcements: Array<{ id: string; title: string; body: string }> }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  return (
    <div className="space-y-6">
      <h1 className="font-serif-editorial text-3xl">Announcements</h1>
      <div className="space-y-3">
        {(data?.announcements || []).map((a) => (
          <div key={a.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <p className="font-medium text-sm">{a.title}</p>
            <p className="text-xs text-[var(--text-secondary)] mt-1">{a.body}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

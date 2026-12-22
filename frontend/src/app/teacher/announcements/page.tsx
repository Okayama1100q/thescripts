"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Megaphone } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function TeacherAnnouncementsPage() {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");

  const { data } = useQuery<{ announcements: Array<{ id: string; title: string; body: string; created_at: string }> }>({
    queryKey: ["teacher-announcements"],
    queryFn: () => apiFetch("/teacher/announcements"),
  });

  const postMutation = useMutation({
    mutationFn: () =>
      apiFetch("/teacher/announcements", {
        method: "POST",
        body: JSON.stringify({ title, body }),
      }),
    onSuccess: () => {
      setTitle("");
      setBody("");
      queryClient.invalidateQueries({ queryKey: ["teacher-announcements"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Announcements</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">Broadcast exam schedules and syllabus updates to batches.</p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          postMutation.mutate();
        }}
        className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3"
      >
        <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Announcement title" className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
        <textarea required rows={3} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Message to students..." className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
        <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[var(--accent)] text-white text-xs font-medium">
          <Megaphone className="w-4 h-4" /> Post Announcement
        </button>
      </form>

      <div className="space-y-3">
        {(data?.announcements || []).map((a) => (
          <div key={a.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <p className="font-medium text-sm">{a.title}</p>
            <p className="text-xs text-[var(--text-secondary)] mt-1 whitespace-pre-wrap">{a.body}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

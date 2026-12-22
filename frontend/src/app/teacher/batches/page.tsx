"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function BatchesPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [year, setYear] = useState("2026-2027");

  const { data } = useQuery<{
    batches: Array<{ id: string; name: string; academic_year: string; class_level: string; batch_members?: Array<{ student_id: string }> }>;
  }>({
    queryKey: ["teacher-batches"],
    queryFn: () => apiFetch("/teacher/batches"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/teacher/batches", {
        method: "POST",
        body: JSON.stringify({ name, academic_year: year, class_level: "Class 12" }),
      }),
    onSuccess: () => {
      setName("");
      queryClient.invalidateQueries({ queryKey: ["teacher-batches"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Batches</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">Organize CBSE Class 12 tuition cohorts.</p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          createMutation.mutate();
        }}
        className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-end gap-3"
      >
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs font-medium mb-1">Batch Name</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Morning Batch Alpha" className="w-full px-3 py-1.5 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Academic Year</label>
          <input required value={year} onChange={(e) => setYear(e.target.value)} className="w-32 px-3 py-1.5 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
        </div>
        <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[var(--accent)] text-white text-xs font-medium">
          <Plus className="w-4 h-4" /> Create Batch
        </button>
      </form>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {(data?.batches || []).map((b) => (
          <div key={b.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <p className="font-medium">{b.name}</p>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              {b.class_level} · {b.academic_year}
            </p>
            <p className="text-xs font-mono-code mt-3 text-[var(--accent)]">
              {b.batch_members?.length ?? 0} students
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

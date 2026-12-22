"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function TeacherResultsPage() {
  const queryClient = useQueryClient();
  const [selectedExamId, setSelectedExamId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: examsData } = useQuery<{ examinations: Array<{ id: string; title: string }> }>({
    queryKey: ["teacher-examinations"],
    queryFn: () => apiFetch("/examinations"),
  });

  const activeExamId = selectedExamId || examsData?.examinations?.[0]?.id || "";

  const releaseAllMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ released_count: number }>("/results/release", {
        method: "POST",
        body: JSON.stringify({ examination_id: activeExamId }),
      }),
    onSuccess: (res) => {
      setFeedback(`Released ${res.released_count} approved results to students.`);
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
    onError: (err: Error) => setFeedback(err.message),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Result Management</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          AI evaluation never auto-publishes. Release, withdraw, or republish approved results here.
        </p>
      </div>

      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Award className="w-5 h-5 text-[var(--accent)]" />
          <select
            value={activeExamId}
            onChange={(e) => setSelectedExamId(e.target.value)}
            className="px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]"
          >
            {(examsData?.examinations || []).map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.title}
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          disabled={!activeExamId || releaseAllMutation.isPending}
          onClick={() => releaseAllMutation.mutate()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--success)] text-white text-sm font-medium disabled:opacity-50"
        >
          <CheckCircle2 className="w-4 h-4" />
          <span>Release All Approved Results</span>
        </button>
      </div>

      {feedback && (
        <div className="p-3 rounded-md border border-[var(--border)] bg-[var(--surface)] text-xs">
          {feedback}
        </div>
      )}
    </div>
  );
}

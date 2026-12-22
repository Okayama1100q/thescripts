"use client";

import React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function ReviewQueuePage() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery<{
    review_items: Array<{
      id: string;
      submission_id: string;
      flag_type: string;
      severity: string;
      description: string;
    }>;
  }>({
    queryKey: ["review-queue"],
    queryFn: () => apiFetch("/teacher/review-queue"),
  });

  const resolveMutation = useMutation({
    mutationFn: (flagId: string) =>
      apiFetch(`/teacher/review-queue/${flagId}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolution_notes: "Resolved by teacher" }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["review-queue"] }),
  });

  const items = data?.review_items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Review Queue</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Flagged handwriting, uncertain OCR spans, alternative methods, and validation conflicts.
        </p>
      </div>

      {isLoading ? (
        <div className="h-32 rounded-md bg-[var(--surface-muted)] animate-pulse" />
      ) : !items.length ? (
        <div className="p-12 text-center rounded-md border border-dashed border-[var(--border)] bg-[var(--surface)]">
          <CheckCircle2 className="w-8 h-8 mx-auto text-[var(--success)] mb-2" />
          <p className="text-sm font-medium">All review flags resolved</p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <div key={item.id} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-4 h-4 text-[var(--warning)] shrink-0 mt-0.5" />
                <div>
                  <div className="flex items-center gap-2 text-xs font-mono-code">
                    <span>{item.flag_type}</span>
                    <span className="px-1.5 py-0.5 rounded bg-[var(--warning)]/10 text-[var(--warning)]">{item.severity}</span>
                  </div>
                  <p className="text-sm mt-1">{item.description}</p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Link href={`/teacher/studio/${item.submission_id}`} className="px-3 py-1.5 rounded border border-[var(--border)] text-xs">
                  Inspect in Studio
                </Link>
                <button
                  type="button"
                  onClick={() => resolveMutation.mutate(item.id)}
                  className="px-3 py-1.5 rounded bg-[var(--success)] text-white text-xs font-medium"
                >
                  Resolve
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

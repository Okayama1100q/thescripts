"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";

export default function TeacherAnalyticsPage() {
  const { data } = useQuery<{
    class_average: number;
    highest_percentage: number;
    lowest_percentage: number;
    evaluations_count: number;
    ai_vs_teacher: Array<{ ai: number; teacher: number }>;
  }>({
    queryKey: ["teacher-analytics"],
    queryFn: () => apiFetch("/teacher/analytics"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Academic Analytics</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Class distribution, AI marks versus teacher overrides, and performance insights.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "Class Average", value: `${data?.class_average ?? 0}%` },
          { label: "Highest Score", value: `${data?.highest_percentage ?? 0}%` },
          { label: "Lowest Score", value: `${data?.lowest_percentage ?? 0}%` },
          { label: "Evaluated Papers", value: data?.evaluations_count ?? 0 },
        ].map((m) => (
          <div key={m.label} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <p className="text-xs text-[var(--text-secondary)]">{m.label}</p>
            <p className="text-2xl font-semibold font-mono-code mt-1">{m.value}</p>
          </div>
        ))}
      </div>

      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
        <h2 className="text-sm font-medium mb-4">AI Marks vs. Teacher Final Marks</h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={(data?.ai_vs_teacher || []).map((d, i) => ({ paper: `P${i + 1}`, ...d }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="paper" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="ai" name="AI Marks" fill="#737373" />
              <Bar dataKey="teacher" name="Teacher Final" fill="#315CF5" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

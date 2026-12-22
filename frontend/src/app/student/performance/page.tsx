"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";

export default function StudentPerformancePage() {
  const { data } = useQuery<{
    released_results: Array<{ percentage: number; examinations?: { title: string } }>;
  }>({
    queryKey: ["student-dashboard"],
    queryFn: () => apiFetch("/student/dashboard"),
  });

  const chartData = (data?.released_results || []).map((r, i) => ({
    exam: r.examinations?.title || `Test ${i + 1}`,
    percentage: Number(r.percentage),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif-editorial text-3xl">Performance Analytics</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">Your personal score progression across released examinations.</p>
      </div>
      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] h-72">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey="exam" tick={{ fontSize: 12 }} />
            <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
            <Tooltip />
            <Line type="monotone" dataKey="percentage" stroke="var(--accent)" strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

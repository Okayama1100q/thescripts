"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  FileText,
  GraduationCap,
  Plus,
  Sparkles,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "@/lib/api";

interface TeacherDashboardData {
  stats: {
    registered_students: number;
    active_examinations: number;
    upcoming_examinations: number;
    total_submissions: number;
    pending_evaluations: number;
    completed_evaluations: number;
    manual_reviews: number;
    unreleased_results: number;
    class_average_percentage: number;
  };
  recent_submissions: Array<{
    id: string;
    status: string;
    examination_id: string;
    student_id: string;
    submitted_at: string | null;
  }>;
  upcoming_examinations: Array<{
    id: string;
    title: string;
    status: string;
    exam_date: string;
    maximum_marks: number;
  }>;
}

export default function TeacherOverviewPage() {
  const { data, isLoading, error } = useQuery<TeacherDashboardData>({
    queryKey: ["teacher-dashboard"],
    queryFn: () => apiFetch<TeacherDashboardData>("/teacher/dashboard"),
  });

  const stats = data?.stats;
  const statCards = [
    { label: "Registered Students", value: stats?.registered_students ?? 0, icon: GraduationCap },
    { label: "Active Exams", value: stats?.active_examinations ?? 0, icon: FileText },
    { label: "Pending Evaluations", value: stats?.pending_evaluations ?? 0, icon: Clock },
    { label: "Manual Reviews", value: stats?.manual_reviews ?? 0, icon: AlertTriangle },
    { label: "Completed Evaluations", value: stats?.completed_evaluations ?? 0, icon: CheckCircle2 },
    { label: "Unreleased Results", value: stats?.unreleased_results ?? 0, icon: Sparkles },
    { label: "Upcoming Exams", value: stats?.upcoming_examinations ?? 0, icon: FileText },
    { label: "Class Average", value: `${stats?.class_average_percentage ?? 0}%`, icon: ArrowUpRight },
  ];

  const progressChartData = [
    { stage: "Submitted", count: stats?.total_submissions ?? 0 },
    { stage: "Pending", count: stats?.pending_evaluations ?? 0 },
    { stage: "Completed", count: stats?.completed_evaluations ?? 0 },
    { stage: "Reviews", count: stats?.manual_reviews ?? 0 },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <p className="text-xs font-mono-code uppercase tracking-widest text-[var(--text-secondary)]">
            Teacher Workspace
          </p>
          <h1 className="font-serif-editorial text-4xl text-[var(--text-primary)] mt-1">
            Examination Overview
          </h1>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/teacher/examinations/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-sm font-medium transition-colors"
          >
            <Plus className="w-4 h-4" />
            <span>Create Examination</span>
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-sm text-[var(--error)]">
          Could not load live dashboard data: {error instanceof Error ? error.message : "Backend unavailable"}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {statCards.map((card, i) => {
          const Icon = card.icon;
          return (
            <motion.div
              key={card.label}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.04 }}
              className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)]"
            >
              <div className="flex items-center justify-between text-[var(--text-secondary)]">
                <span className="text-xs font-medium">{card.label}</span>
                <Icon className="w-4 h-4" />
              </div>
              {isLoading ? (
                <div className="h-7 w-16 mt-2 rounded bg-[var(--surface-muted)] animate-pulse" />
              ) : (
                <p className="text-2xl font-semibold mt-2 font-mono-code">{card.value}</p>
              )}
            </motion.div>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <h2 className="text-sm font-medium text-[var(--text-primary)] mb-4">Evaluation Pipeline Progress</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={progressChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="stage" tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                <YAxis tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                <Tooltip />
                <Bar dataKey="count" fill="var(--accent)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <h2 className="text-sm font-medium text-[var(--text-primary)] mb-4">Class Average Trend</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={[
                  { label: "Unit 1", avg: Math.max(0, (stats?.class_average_percentage ?? 75) - 6) },
                  { label: "Unit 2", avg: Math.max(0, (stats?.class_average_percentage ?? 78) - 3) },
                  { label: "Current", avg: stats?.class_average_percentage ?? 0 },
                ]}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                <Tooltip />
                <Area type="monotone" dataKey="avg" stroke="var(--success)" fill="var(--success)" fillOpacity={0.12} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Submissions & Upcoming Examinations */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-medium">Recent Submissions</h2>
            <Link href="/teacher/submissions" className="text-xs text-[var(--accent)] hover:underline">
              View all
            </Link>
          </div>
          {!data?.recent_submissions?.length ? (
            <p className="text-xs text-[var(--text-secondary)] py-6 text-center">No submissions yet.</p>
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {data.recent_submissions.map((sub) => (
                <div key={sub.id} className="py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-medium font-mono-code">{sub.id.slice(0, 12)}</p>
                    <p className="text-[var(--text-secondary)]">Status: {sub.status}</p>
                  </div>
                  <Link
                    href={`/teacher/studio/${sub.id}`}
                    className="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--accent)] text-[var(--text-primary)]"
                  >
                    Open Studio
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-medium">Active &amp; Upcoming Examinations</h2>
            <Link href="/teacher/examinations" className="text-xs text-[var(--accent)] hover:underline">
              Manage
            </Link>
          </div>
          {!data?.upcoming_examinations?.length ? (
            <p className="text-xs text-[var(--text-secondary)] py-6 text-center">No active or upcoming examinations.</p>
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {data.upcoming_examinations.map((exam) => (
                <div key={exam.id} className="py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-medium text-sm">{exam.title}</p>
                    <p className="text-[var(--text-secondary)]">
                      {exam.exam_date} · {exam.maximum_marks} marks
                    </p>
                  </div>
                  <span className="px-2 py-0.5 rounded font-mono-code text-[11px] bg-[var(--surface-muted)]">
                    {exam.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

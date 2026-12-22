"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertCircle, CheckCircle2, Database, HardDrive, RefreshCw, ShieldCheck, Users } from "lucide-react";
import { apiFetch } from "@/lib/api";

const API_ROOT = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/api\/v1$/, "");

async function fetchRootHealth(path: string) {
  const res = await fetch(`${API_ROOT}${path}`);
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

export default function TeacherDiagnosticsPage() {
  const queryClient = useQueryClient();
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const { data: healthData, refetch: refetchHealth, isFetching: healthLoading } = useQuery({
    queryKey: ["system-health-checks"],
    queryFn: async () => {
      const [basic, db, storage, worker, ai] = await Promise.all([
        fetchRootHealth("/health"),
        fetchRootHealth("/health/database"),
        fetchRootHealth("/health/storage"),
        fetchRootHealth("/health/worker"),
        fetchRootHealth("/health/ai"),
      ]);
      return { basic, db, storage, worker, ai, checkedAt: new Date().toLocaleTimeString() };
    },
  });

  const { data: diagData, refetch: refetchDiag } = useQuery<{
    consistency: {
      counts: {
        auth_users: number;
        profiles: number;
        students: number;
        teachers: number;
        auth_without_profile: number;
        students_without_details: number;
      };
    };
    failed_evaluation_jobs: number;
    pending_submissions: number;
  }>({
    queryKey: ["teacher-diagnostics"],
    queryFn: () => apiFetch("/teacher/diagnostics"),
  });

  const reconcileMutation = useMutation({
    mutationFn: () => apiFetch<{ recovered_profiles: string[]; recovered_student_details: string[] }>("/teacher/diagnostics/reconcile", { method: "POST" }),
    onSuccess: (res) => {
      setActionMessage(`Reconciled ${res.recovered_profiles.length} missing profiles and ${res.recovered_student_details.length} student detail records.`);
      refetchDiag();
    },
    onError: (err: Error) => setActionMessage(err.message),
  });

  const retryJobsMutation = useMutation({
    mutationFn: () => apiFetch<{ found_failed: number; retried: number }>("/teacher/diagnostics/retry-failed-jobs", { method: "POST" }),
    onSuccess: (res) => {
      setActionMessage(`Retried ${res.retried} of ${res.found_failed} failed evaluation jobs.`);
      refetchDiag();
    },
    onError: (err: Error) => setActionMessage(err.message),
  });

  const counts = diagData?.consistency?.counts;

  const services = [
    { label: "Backend API", info: healthData?.basic, icon: Activity },
    { label: "Supabase Database", info: healthData?.db, icon: Database },
    { label: "Supabase Storage", info: healthData?.storage, icon: HardDrive },
    { label: "AI Evaluation Provider", info: healthData?.ai, icon: ShieldCheck },
    { label: "Background Worker / Redis", info: healthData?.worker, icon: RefreshCw },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif-editorial text-3xl">System Health &amp; Diagnostics</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Live backend connectivity, database permissions, storage buckets, and user profile consistency.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => { refetchHealth(); refetchDiag(); }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[var(--border)] text-xs font-medium hover:border-[var(--accent)]"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${healthLoading ? "animate-spin" : ""}`} /> Run Health Checks
          </button>
          <button
            type="button"
            onClick={() => reconcileMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[var(--accent)] text-white text-xs font-medium"
          >
            <Users className="w-3.5 h-3.5" /> Check &amp; Reconcile Profiles
          </button>
          <button
            type="button"
            onClick={() => retryJobsMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[var(--border)] text-xs font-medium"
          >
            Retry Failed Jobs
          </button>
        </div>
      </div>

      {actionMessage && (
        <div className="p-3 rounded-md border border-[var(--border)] bg-[var(--surface)] text-xs">
          {actionMessage}
        </div>
      )}

      {/* Service Status Cards */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {services.map((svc) => {
          const Icon = svc.icon;
          const ok = svc.info?.ok;
          return (
            <div key={svc.label} className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium inline-flex items-center gap-2">
                  <Icon className="w-4 h-4 text-[var(--text-secondary)]" />
                  {svc.label}
                </span>
                {ok ? (
                  <CheckCircle2 className="w-4 h-4 text-[var(--success)]" />
                ) : (
                  <AlertCircle className="w-4 h-4 text-[var(--error)]" />
                )}
              </div>
              <p className="text-xs font-mono-code text-[var(--text-secondary)]">
                Status: {svc.info?.data?.status || "checking..."}
              </p>
              {svc.info?.data?.error && (
                <p className="text-[11px] text-[var(--error)] break-words">{svc.info.data.error}</p>
              )}
            </div>
          );
        })}
      </div>

      {/* Consistency Counts */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: "Auth Users", value: counts?.auth_users ?? "—" },
          { label: "Provisioned Profiles", value: counts?.profiles ?? "—" },
          { label: "Registered Students", value: counts?.students ?? "—" },
          { label: "Registered Teachers", value: counts?.teachers ?? "—" },
          { label: "Incomplete Auth", value: counts?.auth_without_profile ?? "—" },
          { label: "Failed Jobs", value: diagData?.failed_evaluation_jobs ?? "—" },
        ].map((stat) => (
          <div key={stat.label} className="p-3.5 rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <p className="text-[11px] text-[var(--text-secondary)]">{stat.label}</p>
            <p className="text-xl font-semibold font-mono-code mt-1">{stat.value}</p>
          </div>
        ))}
      </div>

      <p className="text-xs text-[var(--text-secondary)] font-mono-code">
        Last checked: {healthData?.checkedAt || "—"} · Pending submissions: {diagData?.pending_submissions ?? 0}
      </p>
    </div>
  );
}

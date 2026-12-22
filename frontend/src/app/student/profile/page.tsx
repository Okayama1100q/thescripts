"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export default function StudentProfilePage() {
  const { data } = useQuery<{ id: string; email: string; role: string; full_name: string }>({
    queryKey: ["auth-me"],
    queryFn: () => apiFetch("/auth/me"),
  });

  return (
    <div className="space-y-6 max-w-xl">
      <h1 className="font-serif-editorial text-3xl">Student Profile</h1>
      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3 text-sm">
        <div className="flex justify-between py-2 border-b border-[var(--border)]">
          <span className="text-[var(--text-secondary)]">Name</span>
          <span>{data?.full_name || "—"}</span>
        </div>
        <div className="flex justify-between py-2 border-b border-[var(--border)]">
          <span className="text-[var(--text-secondary)]">Email</span>
          <span>{data?.email || "—"}</span>
        </div>
        <div className="flex justify-between py-2">
          <span className="text-[var(--text-secondary)]">Role</span>
          <span className="font-mono-code uppercase">{data?.role || "student"}</span>
        </div>
      </div>
    </div>
  );
}

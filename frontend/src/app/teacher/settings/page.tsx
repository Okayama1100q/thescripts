"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Lock } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function TeacherSettingsPage() {
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwdMsg, setPwdMsg] = useState<string | null>(null);
  const [pwdErr, setPwdErr] = useState<string | null>(null);

  const { data } = useQuery<{
    demo_mode_enabled: boolean;
    app_env: string;
    supabase_configured: boolean;
    ai_configured: boolean;
    ai_provider: string;
  }>({
    queryKey: ["system-status"],
    queryFn: () => apiFetch("/demo/status"),
  });

  const changePwdMutation = useMutation({
    mutationFn: () =>
      apiFetch("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ new_password: newPassword }),
      }),
    onSuccess: () => {
      setPwdMsg("Administrator password updated successfully.");
      setPwdErr(null);
      setNewPassword("");
      setConfirmPassword("");
    },
    onError: (err: Error) => {
      setPwdErr(err.message);
      setPwdMsg(null);
    },
  });

  function handlePasswordSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPwdErr(null);
    setPwdMsg(null);
    if (newPassword.length < 8) {
      setPwdErr("Password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdErr("Passwords do not match.");
      return;
    }
    changePwdMutation.mutate();
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="font-serif-editorial text-3xl">Settings &amp; Security</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Manage administrator password and view backend configuration status.
        </p>
      </div>

      {/* Change Admin Password */}
      <form onSubmit={handlePasswordSubmit} className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Lock className="w-4 h-4 text-[var(--accent)]" />
          <span>Change Administrator Password</span>
        </div>
        {pwdErr && <p className="text-xs text-[var(--error)]">{pwdErr}</p>}
        {pwdMsg && (
          <p className="text-xs text-[var(--success)] inline-flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5" /> {pwdMsg}
          </p>
        )}
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-[var(--text-secondary)] mb-1">New Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]"
            />
          </div>
          <div>
            <label className="block text-xs text-[var(--text-secondary)] mb-1">Confirm Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={changePwdMutation.isPending}
          className="px-4 py-2 rounded-md bg-[var(--accent)] text-white text-xs font-medium"
        >
          {changePwdMutation.isPending ? "Updating..." : "Update Password"}
        </button>
      </form>

      <div className="p-5 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-3 text-sm">
        <div className="flex justify-between py-2 border-b border-[var(--border)]">
          <span className="text-[var(--text-secondary)]">Environment</span>
          <span className="font-mono-code">{data?.app_env || "—"}</span>
        </div>
        <div className="flex justify-between py-2 border-b border-[var(--border)]">
          <span className="text-[var(--text-secondary)]">Supabase Connected</span>
          <span className="font-mono-code">{data?.supabase_configured ? "Configured" : "Not Configured"}</span>
        </div>
        <div className="flex justify-between py-2">
          <span className="text-[var(--text-secondary)]">AI Provider ({data?.ai_provider || "gemini"})</span>
          <span className="font-mono-code">{data?.ai_configured ? "Ready (Backend Only)" : "Not Configured"}</span>
        </div>
      </div>
    </div>
  );
}

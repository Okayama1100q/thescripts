"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import gsap from "gsap";
import { motion } from "motion/react";
import { AlertCircle, ArrowRight, CheckCircle2, Eye, EyeOff, Lock, Mail, Moon, Sun, User, UserPlus } from "lucide-react";
import { ScriptsLogo } from "@/components/scripts-logo";
import { useTheme } from "@/components/providers";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase";
import { apiFetch, setAuthSession } from "@/lib/api";

interface SubjectOption {
  id: string;
  code: string;
  name: string;
}

const BATCH_TIMINGS = [
  "Morning (7:00 AM - 9:00 AM)",
  "Afternoon (4:00 PM - 6:00 PM)",
  "Evening (6:00 PM - 8:00 PM)",
  "Weekend Batch (Sat-Sun)",
];

function LoginPageContent() {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();

  const [mode, setMode] = useState<"signin" | "forgot" | "register">("signin");
  const [identifier, setIdentifier] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [subjects, setSubjects] = useState<SubjectOption[]>([]);
  const [selectedSubjects, setSelectedSubjects] = useState<string[]>([]);
  const [batchTiming, setBatchTiming] = useState(BATCH_TIMINGS[0]);
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const sheetsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    apiFetch<{ subjects: SubjectOption[] }>("/auth/subjects")
      .then((res) => setSubjects(res.subjects || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!sheetsRef.current) return;
    const ctx = gsap.context(() => {
      gsap.to(".floating-sheet-1", { y: -10, rotation: -2, duration: 4.5, repeat: -1, yoyo: true, ease: "sine.inOut" });
      gsap.to(".floating-sheet-2", { y: 10, rotation: 3, duration: 5.2, repeat: -1, yoyo: true, ease: "sine.inOut" });
    }, sheetsRef);
    return () => ctx.revert();
  }, []);

  async function handleSignIn(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setLoading(true);

    try {
      const res = await apiFetch<{
        access_token: string;
        role: string;
        full_name: string;
        redirect_to: string;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      setAuthSession(res.access_token, res.role, res.full_name, false);
      router.push(res.redirect_to);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Invalid User ID or password");
    } finally {
      setLoading(false);
    }
  }

  async function handleStudentRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!selectedSubjects.length) {
      setError("Please select Physics and/or Mathematics.");
      return;
    }
    setLoading(true);
    try {
      await apiFetch("/auth/register-student", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          subjects_enrolled: selectedSubjects,
          batch_timing: batchTiming,
        }),
      });
      setMessage("Student account created! Sign in with your email and password.");
      setIdentifier(email);
      setPassword("");
      setMode("signin");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create student account.");
    } finally {
      setLoading(false);
    }
  }

  async function handleForgotPassword(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!isSupabaseConfigured()) {
      setError("Password reset is not configured.");
      return;
    }
    setLoading(true);
    try {
      const supabase = createSupabaseBrowserClient();
      const { error: resetErr } = await supabase.auth.resetPasswordForEmail(email, {
        redirectTo: `${window.location.origin}/login`,
      });
      if (resetErr) throw new Error(resetErr.message);
      setMessage("If an account exists for that email, reset instructions have been sent.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not send reset email.");
    } finally {
      setLoading(false);
    }
  }

  function toggleSubject(name: string) {
    setSelectedSubjects((prev) =>
      prev.includes(name) ? prev.filter((s) => s !== name) : [...prev, name]
    );
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[var(--bg)]">
      {/* Left Editorial Paper Canvas */}
      <div
        ref={sheetsRef}
        className="hidden lg:flex lg:col-span-7 flex-col justify-between p-12 border-r border-[var(--border)] relative overflow-hidden bg-[var(--surface-muted)]"
      >
        <div className="relative z-10 flex items-center justify-between">
          <ScriptsLogo size="lg" animateTick showTagline />
        </div>

        <div className="relative z-10 max-w-xl my-auto py-8">
          <p className="text-xs uppercase tracking-[0.18em] text-[var(--text-secondary)] mb-4 font-mono-code">
            CBSE Class 12 · Physics &amp; Mathematics
          </p>
          <h1 className="font-serif-editorial text-5xl xl:text-6xl leading-[1.06] text-[var(--text-primary)] tracking-tight">
            Every step deserves <span className="italic text-[var(--accent)]">a mark.</span>
          </h1>
          <p className="mt-5 text-base text-[var(--text-secondary)] leading-relaxed max-w-lg">
            Examinations, handwritten answer evaluation, step-by-step feedback, and academic performance analytics in one place.
          </p>

          <div className="relative mt-10 h-64 w-full max-w-lg">
            <div className="floating-sheet-1 absolute left-0 top-2 w-80 bg-[var(--surface)] border border-[var(--border)] rounded-md p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] font-mono-code mb-3">
                <span>Q32 · INTEGRAL CALCULUS</span>
                <span className="text-[var(--success)] font-medium">4.0 / 5.0</span>
              </div>
              <div className="space-y-2 text-xs text-[var(--text-primary)] font-mono-code">
                <div className="flex items-center justify-between py-1 border-b border-[var(--border)]">
                  <span>I = ∫ x·eˣ dx</span>
                  <span className="text-[var(--success)]">✓ +1.0</span>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-[var(--border)]">
                  <span>u = x, dv = eˣ dx</span>
                  <span className="text-[var(--success)]">✓ +2.0</span>
                </div>
                <div className="flex items-center justify-between py-1">
                  <span>= x·eˣ − eˣ + C</span>
                  <span className="text-[var(--warning)]">~ +1.0</span>
                </div>
              </div>
            </div>

            <div className="floating-sheet-2 absolute right-0 top-14 w-64 bg-[var(--surface)] border border-[var(--border)] rounded-md p-4 shadow-sm">
              <div className="text-[11px] font-mono-code text-[var(--text-secondary)] mb-2">
                STEP MARKING · PHYSICS &amp; MATH
              </div>
              <p className="text-xs text-[var(--text-primary)] leading-relaxed">
                Formula selection, substitution, units, and final simplification tracked step by step.
              </p>
              <div className="mt-3 flex items-center gap-2 text-[11px] text-[var(--accent)] font-medium">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Every Step Accounted</span>
              </div>
            </div>
          </div>
        </div>

        <div className="relative z-10 flex items-center justify-between text-xs text-[var(--text-secondary)]">
          <span>Scripts Academic Platform</span>
          <span className="font-mono-code">CBSE XII</span>
        </div>
      </div>

      {/* Right Common Login Form */}
      <div className="lg:col-span-5 flex flex-col justify-between p-6 sm:p-12 bg-[var(--surface)]">
        <div className="flex items-center justify-between">
          <div className="lg:hidden">
            <ScriptsLogo size="md" animateTick />
          </div>
          <div className="ml-auto">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="p-2 rounded-md border border-[var(--border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="w-full max-w-sm mx-auto my-auto py-8"
        >
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            {mode === "signin" && "Welcome back"}
            {mode === "forgot" && "Reset password"}
            {mode === "register" && "Create student account"}
          </h2>
          <p className="text-sm text-[var(--text-secondary)] mt-1.5">
            {mode === "signin" && "Sign in to your Scripts account."}
            {mode === "forgot" && "Enter your registered email to receive a reset link."}
            {mode === "register" && "Enroll in Physics and Mathematics."}
          </p>

          {error && (
            <div className="mt-5 p-3 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-xs text-[var(--error)] flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {message && (
            <div className="mt-5 p-3 rounded-md border border-[var(--success)]/30 bg-[var(--success)]/5 text-xs text-[var(--success)] flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{message}</span>
            </div>
          )}

          {mode === "signin" && (
            <form onSubmit={handleSignIn} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">
                  User ID or Email
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="Enter User ID or email"
                    className="w-full pl-9 pr-3 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Password</label>
                  <button type="button" onClick={() => { setMode("forgot"); setError(null); }} className="text-xs text-[var(--accent)] hover:underline">
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-9 pr-9 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)]"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-md bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors disabled:opacity-60"
              >
                <span>{loading ? "Signing in..." : "Sign in"}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}

          {mode === "register" && (
            <form onSubmit={handleStudentRegister} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Full name"
                  className="w-full px-3 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Email</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="student@email.com"
                    className="w-full pl-9 pr-3 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Password (min 8 chars)</label>
                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-3 pr-9 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)]"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">Subjects</label>
                <div className="grid grid-cols-2 gap-1.5">
                  {(subjects.length ? subjects : [{ id: "MATH-12", code: "MATH-12", name: "Mathematics" }, { id: "PHYS-12", code: "PHYS-12", name: "Physics" }]).map((s) => (
                    <label key={s.id} className="flex items-center gap-2 p-2 rounded border border-[var(--border)] bg-[var(--bg)] text-xs cursor-pointer">
                      <input
                        type="checkbox"
                        checked={selectedSubjects.includes(s.name)}
                        onChange={() => toggleSubject(s.name)}
                      />
                      <span className="truncate">{s.name}</span>
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Batch Timings</label>
                <select
                  value={batchTiming}
                  onChange={(e) => setBatchTiming(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)]"
                >
                  {BATCH_TIMINGS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-md bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-sm font-medium flex items-center justify-center gap-2"
              >
                <UserPlus className="w-4 h-4" />
                <span>{loading ? "Creating account..." : "Create student account"}</span>
              </button>
              <button
                type="button"
                onClick={() => { setMode("signin"); setError(null); }}
                className="w-full text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Back to sign in
              </button>
            </form>
          )}

          {mode === "forgot" && (
            <form onSubmit={handleForgotPassword} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@email.com"
                  className="w-full px-3 py-2 text-sm rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--text-primary)]"
                />
              </div>
              <button type="submit" disabled={loading} className="w-full py-2.5 px-4 rounded-md bg-[var(--accent)] text-white text-sm font-medium">
                {loading ? "Sending..." : "Send reset link"}
              </button>
              <button type="button" onClick={() => setMode("signin")} className="w-full text-xs text-[var(--text-secondary)]">
                Back to sign in
              </button>
            </form>
          )}

          {mode === "signin" && (
            <div className="mt-6 pt-5 border-t border-[var(--border)] text-xs">
              <button
                type="button"
                onClick={() => { setMode("register"); setError(null); setMessage(null); }}
                className="text-[var(--accent)] hover:underline font-medium"
              >
                Create student account
              </button>
            </div>
          )}
        </motion.div>

        <div className="text-center text-xs text-[var(--text-secondary)]">
          Scripts · Every step deserves a mark.
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" />}>
      <LoginPageContent />
    </Suspense>
  );
}

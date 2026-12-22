"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "motion/react";
import {
  Activity,
  Award,
  BarChart3,
  BookOpenCheck,
  ClipboardCheck,
  FileCheck2,
  FileText,
  GraduationCap,
  Home,
  Inbox,
  Layers,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  Moon,
  PenTool,
  Settings,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { ScriptsLogo } from "@/components/scripts-logo";
import { useTheme } from "@/components/providers";
import { apiFetch, clearAuthSession } from "@/lib/api";
import { useRealtimeSync } from "@/hooks/use-realtime-sync";

export interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const TEACHER_NAV: NavItem[] = [
  { label: "Overview", href: "/admin/dashboard", icon: LayoutDashboard },
  { label: "Examinations", href: "/admin/examinations", icon: FileText },
  { label: "Answer Bank", href: "/admin/answer-bank", icon: BookOpenCheck },
  { label: "Submissions", href: "/admin/submissions", icon: Inbox },
  { label: "Evaluation Studio", href: "/admin/studio", icon: PenTool },
  { label: "Review Queue", href: "/admin/review-queue", icon: ClipboardCheck },
  { label: "Students", href: "/admin/students", icon: GraduationCap },
  { label: "Batches", href: "/admin/batches", icon: Layers },
  { label: "Results", href: "/admin/results", icon: Award },
  { label: "Analytics", href: "/admin/analytics", icon: BarChart3 },
  { label: "Announcements", href: "/admin/announcements", icon: Megaphone },
  { label: "System Health", href: "/admin/diagnostics", icon: Activity },
  { label: "Settings", href: "/admin/settings", icon: Settings },
];

export const STUDENT_NAV: NavItem[] = [
  { label: "Home", href: "/student/dashboard", icon: Home },
  { label: "My Examinations", href: "/student/examinations", icon: FileText },
  { label: "Upcoming Tests", href: "/student/upcoming", icon: Layers },
  { label: "My Submissions", href: "/student/submissions", icon: FileCheck2 },
  { label: "Results", href: "/student/results", icon: Award },
  { label: "Performance", href: "/student/performance", icon: BarChart3 },
  { label: "Announcements", href: "/student/announcements", icon: Megaphone },
  { label: "Profile", href: "/student/profile", icon: UserCheck },
];

export function AppShell({
  role,
  children,
}: {
  role: "teacher" | "student";
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = role === "teacher" ? TEACHER_NAV : STUDENT_NAV;
  const [userName, setUserName] = useState("User");
  useRealtimeSync(role);

  useEffect(() => {
    const token = localStorage.getItem("scripts-access-token") || "";
    if (!token || localStorage.getItem("scripts-demo") === "true" || token.startsWith("demo:")) {
      clearAuthSession();
      router.replace("/login");
      return;
    }

    // Verify authenticated session & enforce server-controlled role isolation
    apiFetch<{ role: string; full_name: string }>("/auth/me")
      .then((me) => {
        setUserName(me.full_name || localStorage.getItem("scripts-name") || "User");
        if (role === "teacher" && me.role === "student") {
          router.replace("/student/dashboard");
        } else if (role === "student" && (me.role === "teacher" || me.role === "admin")) {
          router.replace("/admin/dashboard");
        }
      })
      .catch(() => {
        clearAuthSession();
        router.replace("/login");
      });
  }, [role, router]);

  function handleLogout() {
    clearAuthSession();
    router.push("/login");
  }

  return (
    <div className="min-h-screen flex bg-[var(--bg)] text-[var(--text-primary)]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col border-r border-[var(--border)] bg-[var(--surface)] shrink-0">
        <div className="h-16 px-5 flex items-center justify-between border-b border-[var(--border)]">
          <Link href={role === "teacher" ? "/admin/dashboard" : "/student/dashboard"}>
            <ScriptsLogo size="sm" />
          </Link>
          <span className="text-[10px] font-mono-code uppercase px-1.5 py-0.5 rounded bg-[var(--surface-muted)] text-[var(--text-secondary)]">
            {role === "teacher" ? "admin" : "student"}
          </span>
        </div>

        <nav className="flex-1 p-3 space-y-0.5 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || (item.href !== `/${role}` && pathname.startsWith(item.href));
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
                  active
                    ? "bg-[var(--accent)]/10 text-[var(--accent)] font-medium"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-muted)]"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[var(--border)] space-y-2">
          <div className="flex items-center justify-between px-2 py-1.5">
            <div className="truncate">
              <p className="text-xs font-medium truncate">{userName}</p>
              <p className="text-[11px] text-[var(--text-secondary)] capitalize">{role}</p>
            </div>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="p-1.5 rounded-md border border-[var(--border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2 px-3 py-1.5 rounded-md text-xs text-[var(--text-secondary)] hover:text-[var(--error)] hover:bg-[var(--error)]/5 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Mobile Header + Drawer */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden h-14 px-4 flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface)]">
          <ScriptsLogo size="sm" />
          <div className="flex items-center gap-2">
            <button type="button" onClick={toggleTheme} className="p-2 rounded border border-[var(--border)]">
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            <button type="button" onClick={() => setMobileOpen(!mobileOpen)} className="p-2 rounded border border-[var(--border)]">
              {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
            </button>
          </div>
        </header>

        {mobileOpen && (
          <div className="lg:hidden border-b border-[var(--border)] bg-[var(--surface)] p-3 space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className="flex items-center gap-2.5 px-3 py-2 rounded-md text-sm text-[var(--text-primary)] hover:bg-[var(--surface-muted)]"
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm text-[var(--error)]"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign out</span>
            </button>
          </div>
        )}

        <motion.main
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="flex-1 p-5 sm:p-8 max-w-7xl w-full mx-auto"
        >
          {children}
        </motion.main>
      </div>
    </div>
  );
}

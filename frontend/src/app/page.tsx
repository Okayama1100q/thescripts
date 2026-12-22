"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    const token = localStorage.getItem("scripts-access-token");
    const role = localStorage.getItem("scripts-role");
    if (!token) {
      router.replace("/login");
    } else if (role === "student") {
      router.replace("/student/dashboard");
    } else {
      router.replace("/admin/dashboard");
    }
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-sm text-[var(--text-secondary)]">
      Loading Scripts...
    </div>
  );
}

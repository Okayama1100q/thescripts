"use client";

import React from "react";
import { AppShell } from "@/components/app-shell";

export default function StudentLayout({ children }: { children: React.ReactNode }) {
  return <AppShell role="student">{children}</AppShell>;
}

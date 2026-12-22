"use client";

import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase";

export function useRealtimeSync(role: "teacher" | "student") {
  const queryClient = useQueryClient();
  const channelRef = useRef<ReturnType<ReturnType<typeof createSupabaseBrowserClient>["channel"]> | null>(null);

  useEffect(() => {
    if (!isSupabaseConfigured()) return;

    const supabase = createSupabaseBrowserClient();
    const invalidateAll = () => {
      if (role === "teacher") {
        queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
        queryClient.invalidateQueries({ queryKey: ["teacher-students"] });
        queryClient.invalidateQueries({ queryKey: ["teacher-examinations"] });
        queryClient.invalidateQueries({ queryKey: ["teacher-submissions-list"] });
        queryClient.invalidateQueries({ queryKey: ["review-queue"] });
        queryClient.invalidateQueries({ queryKey: ["teacher-analytics"] });
      } else {
        queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
        queryClient.invalidateQueries({ queryKey: ["student-result-detail"] });
      }
    };

    const channel = supabase
      .channel(`scripts-sync-${role}`)
      .on("postgres_changes", { event: "*", schema: "public", table: "profiles" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "student_profiles" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "examinations" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "submissions" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "evaluations" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "result_publications" }, invalidateAll)
      .on("postgres_changes", { event: "*", schema: "public", table: "notifications" }, invalidateAll)
      .subscribe();

    channelRef.current = channel;

    // Fallback polling in case WebSocket drops
    const fallbackTimer = setInterval(invalidateAll, 15000);

    return () => {
      clearInterval(fallbackTimer);
      if (channelRef.current) {
        supabase.removeChannel(channelRef.current);
      }
    };
  }, [queryClient, role]);
}

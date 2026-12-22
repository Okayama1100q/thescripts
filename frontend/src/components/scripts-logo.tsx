"use client";

import React from "react";
import { motion } from "motion/react";

interface ScriptsLogoProps {
  size?: "sm" | "md" | "lg";
  animateTick?: boolean;
  showTagline?: boolean;
}

export function ScriptsLogo({ size = "md", animateTick = false, showTagline = false }: ScriptsLogoProps) {
  const iconDim = size === "lg" ? 38 : size === "sm" ? 22 : 28;
  const wordSize = size === "lg" ? "text-3xl" : size === "sm" ? "text-lg" : "text-xl";

  return (
    <div className="inline-flex items-center gap-3 select-none">
      <svg
        width={iconDim}
        height={iconDim}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-label="Scripts logo"
      >
        {/* Back examination sheet */}
        <rect
          x="9"
          y="4"
          width="21"
          height="26"
          rx="2.5"
          fill="var(--surface)"
          stroke="var(--border)"
          strokeWidth="1.5"
          transform="rotate(5 19.5 17)"
        />
        {/* Front examination sheet */}
        <rect
          x="5"
          y="6"
          width="21"
          height="26"
          rx="2.5"
          fill="var(--surface)"
          stroke="var(--text-primary)"
          strokeWidth="1.5"
        />
        {/* Subtle ruled lines */}
        <line x1="9" y1="12" x2="22" y2="12" stroke="var(--border)" strokeWidth="1.2" strokeLinecap="round" />
        <line x1="9" y1="16.5" x2="18" y2="16.5" stroke="var(--border)" strokeWidth="1.2" strokeLinecap="round" />
        {/* Handwritten correction tick */}
        {animateTick ? (
          <motion.path
            d="M10.5 22.5L14 26L21.5 17.5"
            stroke="var(--accent)"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            initial={{ pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.75, ease: "easeOut", delay: 0.2 }}
          />
        ) : (
          <path
            d="M10.5 22.5L14 26L21.5 17.5"
            stroke="var(--accent)"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
      </svg>
      <div className="flex flex-col leading-none">
        <span className={`${wordSize} font-semibold tracking-tight text-[var(--text-primary)]`}>
          Scripts
        </span>
        {showTagline && (
          <span className="text-xs text-[var(--text-secondary)] mt-1 tracking-wide">
            Every step deserves a mark.
          </span>
        )}
      </div>
    </div>
  );
}

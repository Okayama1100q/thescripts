"use client";

import React from "react";
import katex from "katex";

interface MathTextProps {
  latex: string;
  displayMode?: boolean;
  className?: string;
}

export function MathText({ latex, displayMode = false, className = "" }: MathTextProps) {
  let html = "";
  try {
    html = katex.renderToString(latex, {
      throwOnError: false,
      displayMode,
    });
  } catch {
    html = latex;
  }

  return (
    <span
      className={className}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  Camera,
  CheckCircle2,
  Clock,
  Download,
  Maximize2,
  Minimize2,
  RotateCw,
  Trash2,
  Upload,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

interface LocalPage {
  id: string;
  file: File;
  previewUrl: string;
  rotation: number;
}

export default function StudentExamViewerPage() {
  const params = useParams<{ examId: string }>();
  const router = useRouter();
  const examId = params.examId;

  const [submissionId, setSubmissionId] = useState<string | null>(null);
  const [pages, setPages] = useState<LocalPage[]>([]);
  const [fullscreen, setFullscreen] = useState(false);
  const [viewerZoom, setViewerZoom] = useState(100);
  const [secondsLeft, setSecondsLeft] = useState<number>(5400);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const { data } = useQuery<{
    examination: { id: string; title: string; duration_minutes: number; instructions: string; maximum_marks: number };
    question_paper_url: string | null;
  }>({
    queryKey: ["student-exam-viewer", examId],
    queryFn: () => apiFetch(`/student/examinations/${examId}/viewer`),
  });

  useEffect(() => {
    if (data?.examination?.duration_minutes) {
      setSecondsLeft(data.examination.duration_minutes * 60);
    }
    apiFetch<{ submission: { id: string; is_locked: boolean } }>(`/submissions/start/${examId}`, { method: "POST" })
      .then((res) => {
        setSubmissionId(res.submission.id);
        if (res.submission.is_locked) setSubmitted(true);
      })
      .catch(() => {});
  }, [examId, data?.examination?.duration_minutes]);

  useEffect(() => {
    const timer = setInterval(() => {
      setSecondsLeft((s) => Math.max(0, s - 1));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  function handleAddFiles(fileList: FileList | null) {
    if (!fileList) return;
    setError(null);
    const files = Array.from(fileList);
    const nonPdf = files.find(
      (f) => f.type !== "application/pdf" && !f.name.toLowerCase().endsWith(".pdf")
    );
    if (nonPdf) {
      setError(`Only PDF files are accepted ("${nonPdf.name}" is not a PDF).`);
      return;
    }
    const next: LocalPage[] = files.map((file, i) => ({
      id: `${Date.now()}-${i}`,
      file,
      previewUrl: URL.createObjectURL(file),
      rotation: 0,
    }));
    setPages((prev) => [...prev, ...next]);
  }

  function movePage(index: number, dir: -1 | 1) {
    setPages((prev) => {
      const target = index + dir;
      if (target < 0 || target >= prev.length) return prev;
      const copy = [...prev];
      [copy[index], copy[target]] = [copy[target], copy[index]];
      return copy;
    });
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
      setFullscreen(true);
    } else {
      document.exitFullscreen().catch(() => {});
      setFullscreen(false);
    }
  }

  async function handleFinalSubmit() {
    if (!submissionId || !pages.length) {
      setError("Please add your answer booklet PDF or photos before submitting.");
      return;
    }
    setError(null);
    setUploading(true);
    try {
      for (let i = 0; i < pages.length; i++) {
        const p = pages[i];
        const fd = new FormData();
        fd.append("page_number", String(i + 1));
        fd.append("rotation_degrees", String(p.rotation));
        fd.append("file", p.file);
        await apiFetch(`/submissions/${submissionId}/pages`, { method: "POST", body: fd });
        setUploadProgress(Math.round(((i + 1) / pages.length) * 100));
      }
      await apiFetch(`/submissions/${submissionId}/submit`, {
        method: "POST",
        body: JSON.stringify({ typed_answers_json: {} }),
      });
      setSubmitted(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed. Your pages are preserved locally for retry.");
    } finally {
      setUploading(false);
    }
  }

  const mins = Math.floor(secondsLeft / 60);
  const secs = secondsLeft % 60;

  return (
    <div className="space-y-4">
      <div className="p-4 rounded-md border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif-editorial text-2xl">{data?.examination?.title || "Examination"}</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            Max Marks: {data?.examination?.maximum_marks ?? "—"} · Write answers on paper and upload your answer booklet below.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="px-3 py-1.5 rounded border border-[var(--border)] font-mono-code text-sm inline-flex items-center gap-2">
            <Clock className="w-4 h-4 text-[var(--accent)]" />
            <span>
              {String(mins).padStart(2, "0")}:{String(secs).padStart(2, "0")}
            </span>
          </div>
          {data?.question_paper_url && (
            <a
              href={data.question_paper_url}
              target="_blank"
              rel="noreferrer"
              className="p-2 rounded border border-[var(--border)]"
              title="Download Question Paper"
            >
              <Download className="w-4 h-4" />
            </a>
          )}
          <button
            type="button"
            onClick={toggleFullscreen}
            className="p-2 rounded border border-[var(--border)]"
            title="Toggle fullscreen"
          >
            {fullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-xs text-[var(--error)]">
          {error}
        </div>
      )}

      {submitted ? (
        <div className="p-10 rounded-md border border-[var(--success)]/40 bg-[var(--surface)] text-center space-y-3">
          <CheckCircle2 className="w-10 h-10 mx-auto text-[var(--success)]" />
          <h2 className="text-lg font-medium">Answer Booklet Submitted &amp; Locked</h2>
          <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">
            Your handwritten answer booklet has been uploaded and synced to your teacher for evaluation.
          </p>
          <button
            type="button"
            onClick={() => router.push("/student/dashboard")}
            className="px-4 py-2 rounded-md bg-[var(--accent)] text-white text-xs font-medium"
          >
            Return to Student Dashboard
          </button>
        </div>
      ) : (
        <div className="grid lg:grid-cols-12 gap-6">
          {/* Original Question Paper PDF Viewer */}
          <div className="lg:col-span-7 rounded-md border border-[var(--border)] bg-[var(--surface)] p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium">Original Question Paper</h2>
              <div className="flex items-center gap-1 text-xs">
                <button type="button" onClick={() => setViewerZoom((z) => Math.max(70, z - 15))} className="p-1 rounded border border-[var(--border)]">
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <span className="font-mono-code px-1.5">{viewerZoom}%</span>
                <button type="button" onClick={() => setViewerZoom((z) => Math.min(160, z + 15))} className="p-1 rounded border border-[var(--border)]">
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {data?.examination?.instructions && (
              <p className="text-xs text-[var(--text-secondary)] p-3 rounded bg-[var(--bg)] border border-[var(--border)]">
                {data.examination.instructions}
              </p>
            )}

            {data?.question_paper_url ? (
              <div className="overflow-auto rounded border border-[var(--border)] h-[68vh]">
                <iframe
                  src={`${data.question_paper_url}#zoom=${viewerZoom}`}
                  className="w-full h-full"
                  title="Original Question Paper"
                />
              </div>
            ) : (
              <p className="text-xs text-[var(--text-secondary)] py-12 text-center">
                Question paper not yet uploaded by teacher.
              </p>
            )}
          </div>

          {/* Handwritten Answer Booklet Uploader */}
          <div className="lg:col-span-5 rounded-md border border-[var(--border)] bg-[var(--surface)] p-4 space-y-4">
            <h2 className="text-sm font-medium">Upload Handwritten Answer Booklet (PDF Only)</h2>
            <label className="flex items-center justify-center gap-2 p-4 rounded border border-dashed border-[var(--border)] cursor-pointer text-xs hover:border-[var(--accent)]">
              <Upload className="w-4 h-4" />
              <span>Select Answer Booklet PDF</span>
              <input
                type="file"
                multiple
                accept=".pdf,application/pdf"
                className="hidden"
                onChange={(e) => handleAddFiles(e.target.files)}
              />
            </label>

            {pages.length > 0 && (
              <div className="space-y-2 max-h-[45vh] overflow-y-auto">
                {pages.map((p, idx) => (
                  <div key={p.id} className="p-2 rounded border border-[var(--border)] bg-[var(--bg)] flex items-center justify-between gap-2 text-xs">
                    <span className="font-mono-code truncate">
                      Page {idx + 1} · {p.file.name}
                    </span>
                    <div className="flex items-center gap-1 shrink-0">
                      <button type="button" onClick={() => movePage(idx, -1)} className="p-1 rounded border border-[var(--border)]">
                        <ArrowUp className="w-3 h-3" />
                      </button>
                      <button type="button" onClick={() => movePage(idx, 1)} className="p-1 rounded border border-[var(--border)]">
                        <ArrowDown className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setPages((prev) =>
                            prev.map((item) => (item.id === p.id ? { ...item, rotation: (item.rotation + 90) % 360 } : item))
                          )
                        }
                        className="p-1 rounded border border-[var(--border)]"
                      >
                        <RotateCw className="w-3 h-3" />
                      </button>
                      <button type="button" onClick={() => setPages((prev) => prev.filter((item) => item.id !== p.id))} className="p-1 rounded border border-[var(--border)] text-[var(--error)]">
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {uploading && (
              <div className="space-y-1">
                <div className="h-1.5 w-full rounded bg-[var(--surface-muted)] overflow-hidden">
                  <div className="h-full bg-[var(--accent)] transition-all" style={{ width: `${uploadProgress}%` }} />
                </div>
                <p className="text-[11px] font-mono-code text-[var(--text-secondary)]">Uploading... {uploadProgress}%</p>
              </div>
            )}

            <button
              type="button"
              disabled={uploading || !pages.length}
              onClick={handleFinalSubmit}
              className="w-full py-2.5 px-4 rounded-md bg-[var(--accent)] text-white text-sm font-medium disabled:opacity-50"
            >
              {uploading ? "Submitting..." : "Submit & Lock Answer Booklet"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

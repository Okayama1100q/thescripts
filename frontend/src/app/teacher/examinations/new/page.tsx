"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronRight, Clock, FileText, FileUp, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

const STEPS = [
  "Examination Details",
  "Upload Question Paper",
  "Answer Bank",
  "Review & Publish",
];

function ExamWizardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const editExamId = searchParams.get("examId");

  const [step, setStep] = useState(0);
  const [examId, setExamId] = useState<string | null>(editExamId);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Step 1: Examination Details
  const [title, setTitle] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [batchId, setBatchId] = useState("");
  const [examDate, setExamDate] = useState("2026-12-30");
  const [startTime, setStartTime] = useState("10:00");
  const [durationMinutes, setDurationMinutes] = useState(180);
  const [maximumMarks, setMaximumMarks] = useState(70);
  const [passMarks, setPassMarks] = useState(23);
  const [gracePeriod, setGracePeriod] = useState(15);
  const [instructions, setInstructions] = useState("All questions are compulsory unless internal choice is indicated.");
  const [existingStatus, setExistingStatus] = useState<string>("DRAFT");

  // Step 2: Uploaded Question Paper
  const [paperInfo, setPaperInfo] = useState<{
    file_name: string;
    signed_url: string;
    page_count: number;
    file_size_bytes: number;
    mime_type: string;
  } | null>(null);

  // Step 3: Answer Bank option
  const [answerBankMode, setAnswerBankMode] = useState<"upload" | "ai" | "later">("later");
  const [bankStatus, setBankStatus] = useState<string>("AWAITING_ANSWER_BANK");

  const { data: meta } = useQuery<{
    subjects: Array<{ id: string; code: string; name: string }>;
    batches: Array<{ id: string; name: string; academic_year: string }>;
  }>({
    queryKey: ["exam-metadata"],
    queryFn: () => apiFetch("/examinations/metadata"),
  });

  // Load existing exam when editing a draft or altering an exam
  useEffect(() => {
    if (!editExamId) return;
    apiFetch<{
      examination: {
        id: string;
        title: string;
        subject_id: string;
        batch_id: string;
        exam_date: string;
        start_time: string;
        duration_minutes: number;
        grace_period_minutes: number;
        maximum_marks: number;
        pass_marks: number;
        instructions: string;
        status: string;
      };
      files: Array<{
        file_name: string;
        signed_url: string;
        page_count: number;
        file_size_bytes: number;
        mime_type: string;
      }>;
    }>(`/examinations/${editExamId}`)
      .then((res) => {
        const ex = res.examination;
        setExamId(ex.id);
        setTitle(ex.title);
        setSubjectId(ex.subject_id);
        setBatchId((ex.instructions || "").includes("[ALL_BATCHES]") ? "ALL" : ex.batch_id);
        setExamDate(ex.exam_date);
        setStartTime(ex.start_time.slice(0, 5));
        setDurationMinutes(ex.duration_minutes);
        setGracePeriod(ex.grace_period_minutes);
        setMaximumMarks(ex.maximum_marks);
        setPassMarks(ex.pass_marks);
        setInstructions((ex.instructions || "").replace("[ALL_BATCHES]", "").trim());
        setExistingStatus(ex.status);
        if (res.files?.length) {
          setPaperInfo(res.files[0]);
        }
      })
      .catch((err) => setError(err.message));
  }, [editExamId]);

  useEffect(() => {
    if (!editExamId && !subjectId && meta?.subjects?.length) setSubjectId(meta.subjects[0].id);
    if (!editExamId && !batchId && meta?.batches?.length) setBatchId(meta.batches[0].id);
  }, [editExamId, meta, subjectId, batchId]);

  const selectedSubjectName = meta?.subjects?.find((s) => s.id === subjectId)?.name || "Subject";

  async function handleSaveExamStep1(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const payload = {
        title,
        subject_id: subjectId,
        batch_id: batchId,
        exam_date: examDate,
        start_time: startTime,
        duration_minutes: Number(durationMinutes),
        grace_period_minutes: Number(gracePeriod),
        maximum_marks: Number(maximumMarks),
        pass_marks: Number(passMarks),
        instructions,
      };
      if (examId) {
        await apiFetch(`/examinations/${examId}`, { method: "PUT", body: JSON.stringify(payload) });
      } else {
        const res = await apiFetch<{ examination: { id: string } }>("/examinations", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setExamId(res.examination.id);
      }
      setStep(1);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save examination.");
    } finally {
      setLoading(false);
    }
  }

  async function handleUploadPaper(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !examId) return;
    setError(null);
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiFetch<{
        file: { file_name: string; mime_type: string };
        signed_url: string;
        page_count: number;
        file_size_bytes: number;
      }>(`/examinations/${examId}/question-paper`, { method: "POST", body: fd });
      setPaperInfo({
        file_name: res.file.file_name,
        mime_type: res.file.mime_type,
        signed_url: res.signed_url,
        page_count: res.page_count,
        file_size_bytes: res.file_size_bytes,
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Question paper upload failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleRemovePaper() {
    if (!examId) return;
    setError(null);
    await apiFetch(`/examinations/${examId}/question-paper`, { method: "DELETE" });
    setPaperInfo(null);
  }

  async function handleUploadAnswerBankFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !examId) return;
    setError(null);
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiFetch(`/answer-bank/${examId}/upload`, { method: "POST", body: fd });
      setBankStatus("DRAFT_UPLOADED");
      setStep(3);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Answer bank upload failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleGenerateAnswerBankFromPaper() {
    if (!examId) return;
    setError(null);
    setLoading(true);
    try {
      await apiFetch(`/answer-bank/${examId}/generate-from-paper`, { method: "POST" });
      setBankStatus("DRAFT_AI_GENERATED");
      setStep(3);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Answer bank generation failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handlePublish(mode: "ACTIVE" | "SCHEDULED" | "DRAFT") {
    if (!examId) return;
    setError(null);
    setLoading(true);
    try {
      if (mode === "DRAFT") {
        await apiFetch(`/examinations/${examId}`, { method: "PUT", body: JSON.stringify({ status: "DRAFT" }) });
      } else {
        await apiFetch(`/examinations/${examId}/publish?mode=${mode}`, { method: "POST" });
      }
      router.push("/admin/examinations");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div>
        <h1 className="font-serif-editorial text-3xl">
          {editExamId ? `Edit Examination (${existingStatus})` : "Create Examination"}
        </h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Select Physics or Mathematics, assign a batch (or All Batches), and upload your original question paper.
        </p>
      </div>

      {/* 4-Step Progress Bar */}
      <div className="flex items-center gap-2 overflow-x-auto pb-2">
        {STEPS.map((label, idx) => (
          <button
            key={label}
            type="button"
            disabled={idx > 0 && !examId}
            onClick={() => setStep(idx)}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-md border text-xs whitespace-nowrap ${
              idx === step
                ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--accent)] font-medium"
                : idx < step
                ? "border-[var(--success)]/40 text-[var(--success)]"
                : "border-[var(--border)] text-[var(--text-secondary)]"
            }`}
          >
            <span className="font-mono-code">{idx + 1}.</span>
            <span>{label}</span>
          </button>
        ))}
      </div>

      {error && (
        <div className="p-3 rounded-md border border-[var(--error)]/30 bg-[var(--error)]/5 text-xs text-[var(--error)]">
          {error}
        </div>
      )}

      {/* STEP 1: Examination Details */}
      {step === 0 && (
        <form onSubmit={handleSaveExamStep1} className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-5">
          {/* Separate Physics & Mathematics Subject Cards */}
          <div>
            <label className="block text-xs font-medium mb-2">Select Subject (Separate Upload Pipelines)</label>
            <div className="grid grid-cols-2 gap-3">
              {(meta?.subjects || []).map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSubjectId(s.id)}
                  className={`p-3.5 rounded-md border text-left transition-colors ${
                    subjectId === s.id
                      ? "border-[var(--accent)] bg-[var(--accent)]/10"
                      : "border-[var(--border)] bg-[var(--bg)] hover:border-[var(--accent)]/50"
                  }`}
                >
                  <p className="text-sm font-semibold">{s.name}</p>
                  <p className="text-[11px] font-mono-code text-[var(--text-secondary)] mt-0.5">{s.code} · CBSE Class 12</p>
                </button>
              ))}
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium mb-1">Examination Name</label>
              <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder={`e.g. CBSE Class 12 ${selectedSubjectName} Test`} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium mb-1">Assign to Batch</label>
              <select required value={batchId} onChange={(e) => setBatchId(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]">
                <option value="">Select batch</option>
                <option value="ALL">All Batches (Assign to every enrolled batch)</option>
                {(meta?.batches || []).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.academic_year})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Examination Date</label>
              <input type="date" required value={examDate} onChange={(e) => setExamDate(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Start Time</label>
              <input type="time" required value={startTime} onChange={(e) => setStartTime(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Duration (minutes)</label>
              <input type="number" required value={durationMinutes} onChange={(e) => setDurationMinutes(Number(e.target.value))} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Additional Upload Time (minutes)</label>
              <input type="number" required value={gracePeriod} onChange={(e) => setGracePeriod(Number(e.target.value))} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Maximum Marks</label>
              <input type="number" required value={maximumMarks} onChange={(e) => setMaximumMarks(Number(e.target.value))} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Passing Marks</label>
              <input type="number" required value={passMarks} onChange={(e) => setPassMarks(Number(e.target.value))} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium mb-1">Instructions</label>
              <textarea rows={3} value={instructions} onChange={(e) => setInstructions(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-[var(--border)] bg-[var(--bg)]" />
            </div>
          </div>
          <div className="flex justify-end">
            <button type="submit" disabled={loading} className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium">
              <span>{loading ? "Saving..." : "Save & Continue to Question Paper"}</span>
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      )}

      {/* STEP 2: Upload Question Paper (Subject-specific header) */}
      {step === 1 && (
        <div className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[var(--border)]">
            <div>
              <span className="text-[11px] font-mono-code uppercase px-2 py-0.5 rounded bg-[var(--accent)]/10 text-[var(--accent)]">
                {selectedSubjectName} Question Paper
              </span>
              <h2 className="text-sm font-medium mt-1.5">Upload Original {selectedSubjectName} Paper (PDF or Image)</h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Students will view this exact document with all diagrams, graphs, and equations preserved.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <label className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-[var(--accent)] text-white cursor-pointer text-xs font-medium">
                <FileUp className="w-4 h-4" />
                <span>{loading ? "Uploading..." : paperInfo ? "Replace File" : `Upload ${selectedSubjectName} PDF`}</span>
                <input type="file" accept=".pdf,image/png,image/jpeg" className="hidden" onChange={handleUploadPaper} />
              </label>
              {paperInfo && (
                <button
                  type="button"
                  onClick={handleRemovePaper}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-md border border-[var(--border)] text-xs text-[var(--error)]"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Remove
                </button>
              )}
            </div>
          </div>

          {paperInfo ? (
            <div className="space-y-4">
              <div className="p-3 rounded border border-[var(--border)] bg-[var(--bg)] flex flex-wrap items-center justify-between gap-3 text-xs">
                <span className="inline-flex items-center gap-2 font-medium">
                  <FileText className="w-4 h-4 text-[var(--accent)]" /> {paperInfo.file_name}
                </span>
                <div className="flex items-center gap-4 font-mono-code text-[var(--text-secondary)]">
                  <span>{paperInfo.page_count} page(s)</span>
                  <span>{(paperInfo.file_size_bytes / (1024 * 1024)).toFixed(2)} MB</span>
                </div>
              </div>

              {paperInfo.mime_type === "application/pdf" ? (
                <iframe src={paperInfo.signed_url} className="w-full h-[55vh] rounded border border-[var(--border)]" title="Question Paper Preview" />
              ) : (
                <img src={paperInfo.signed_url} alt="Question Paper Preview" className="max-h-[55vh] mx-auto rounded border border-[var(--border)]" />
              )}
            </div>
          ) : (
            <div className="p-12 text-center rounded border border-dashed border-[var(--border)] text-xs text-[var(--text-secondary)]">
              No {selectedSubjectName} question paper uploaded yet. Upload a PDF, JPG, or PNG above.
            </div>
          )}

          <div className="flex justify-between">
            <button type="button" onClick={() => setStep(0)} className="px-4 py-2 rounded-md border border-[var(--border)] text-xs">
              Back
            </button>
            <button
              type="button"
              disabled={!paperInfo || loading}
              onClick={() => setStep(2)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium disabled:opacity-50"
            >
              <span>Continue to Answer Bank</span>
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Answer Bank */}
      {step === 2 && (
        <div className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-5">
          <h2 className="text-sm font-medium">{selectedSubjectName} Answer Bank &amp; Marking Scheme</h2>
          <div className="grid sm:grid-cols-3 gap-3">
            {[
              { id: "upload", title: "1. Upload Answer Bank", desc: "Upload a printed or handwritten answer key / marking scheme." },
              { id: "ai", title: "2. Generate Using AI", desc: "Send the original question paper to AI to draft solutions & step rubrics." },
              { id: "later", title: "3. Add Answer Bank Later", desc: "Publish the exam now and upload or approve solutions later." },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setAnswerBankMode(opt.id as "upload" | "ai" | "later")}
                className={`p-4 rounded-md border text-left transition-colors ${
                  answerBankMode === opt.id ? "border-[var(--accent)] bg-[var(--accent)]/5" : "border-[var(--border)]"
                }`}
              >
                <p className="text-sm font-medium">{opt.title}</p>
                <p className="text-xs text-[var(--text-secondary)] mt-1">{opt.desc}</p>
              </button>
            ))}
          </div>

          <div className="flex justify-between pt-2">
            <button type="button" onClick={() => setStep(1)} className="px-4 py-2 rounded-md border border-[var(--border)] text-xs">
              Back
            </button>
            <div className="flex gap-3">
              {answerBankMode === "upload" && (
                <label className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium cursor-pointer">
                  <FileUp className="w-4 h-4" />
                  <span>{loading ? "Uploading..." : "Upload Answer Bank File"}</span>
                  <input type="file" accept=".pdf,image/*" className="hidden" onChange={handleUploadAnswerBankFile} />
                </label>
              )}
              {answerBankMode === "ai" && (
                <button
                  type="button"
                  onClick={handleGenerateAnswerBankFromPaper}
                  disabled={loading}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium"
                >
                  <Sparkles className="w-4 h-4" />
                  <span>{loading ? "Generating Solutions..." : "Generate Answer Bank with AI"}</span>
                </button>
              )}
              {answerBankMode === "later" && (
                <button
                  type="button"
                  onClick={() => {
                    setBankStatus("AWAITING_ANSWER_BANK");
                    setStep(3);
                  }}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium"
                >
                  <Clock className="w-4 h-4" />
                  <span>Continue &amp; Add Later</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* STEP 4: Review and Publish */}
      {step === 3 && (
        <div className="p-6 rounded-md border border-[var(--border)] bg-[var(--surface)] space-y-5">
          <h2 className="text-sm font-medium">Review &amp; Publish Examination</h2>
          <div className="p-4 rounded border border-[var(--border)] bg-[var(--bg)] space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">Subject &amp; Title</span>
              <span className="font-medium">{selectedSubjectName} · {title}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">Assigned Batch</span>
              <span className="font-medium">
                {batchId === "ALL" ? "All Batches" : meta?.batches?.find((b) => b.id === batchId)?.name || batchId}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">Question Paper</span>
              <span className="font-mono-code">{paperInfo?.file_name} ({paperInfo?.page_count} pages)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">Maximum Marks</span>
              <span className="font-mono-code">{maximumMarks} marks (Pass: {passMarks})</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">Answer Bank Status</span>
              <span className="font-mono-code text-[var(--accent)]">{bankStatus}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => handlePublish("ACTIVE")}
              disabled={loading}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-[var(--accent)] text-white text-sm font-medium"
            >
              <Check className="w-4 h-4" />
              <span>Publish Immediately (Active)</span>
            </button>
            <button
              type="button"
              onClick={() => handlePublish("SCHEDULED")}
              disabled={loading}
              className="px-4 py-2 rounded-md border border-[var(--border)] text-sm font-medium"
            >
              Schedule Examination
            </button>
            <button
              type="button"
              onClick={() => handlePublish("DRAFT")}
              disabled={loading}
              className="px-4 py-2 rounded-md border border-[var(--border)] text-sm text-[var(--text-secondary)]"
            >
              Save as Draft
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function NewExaminationWizardPage() {
  return (
    <Suspense fallback={<div className="h-64 rounded-md bg-[var(--surface-muted)] animate-pulse" />}>
      <ExamWizardContent />
    </Suspense>
  );
}

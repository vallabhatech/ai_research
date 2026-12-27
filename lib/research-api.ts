import { logClientEvent } from "./client-logging";

export type EvidenceItem = { text: string; page: number };
export type PaperAnalysis = {
  filename: string;
  title: string;
  authors: string;
  page_count: number;
  abstract: string;
  overview: string;
  executive_summary: string;
  section_summaries: Record<string, { summary: string; pages: number[] }>;
  sections_detected: string[];
  research_problem_evidence: EvidenceItem[];
  research_objectives_evidence: EvidenceItem[];
  methodology_summary: string;
  models_and_datasets_mentions: string[];
  main_findings_evidence: EvidenceItem[];
  author_stated_limitations: EvidenceItem[];
  author_stated_future_work: EvidenceItem[];
  keywords: string[];
  important_references: string[];
  technical_assessment: { strengths: string[]; weaknesses: string[]; note: string };
  interpretation_label: string;
  extracted_text: string;
  pages: { page: number; text: string }[];
  research_gaps: {
    author_stated_gaps: { type: string; description: string; evidence: string; page: number; confidence: string }[];
    ai_suggested_opportunities: { description: string; evidence: string; page: number; why_it_matters: string; possible_direction: string; confidence: string }[];
  };
};

const API_BASE = (process.env.NEXT_PUBLIC_RESEARCH_API_URL || "").replace(/\/$/, "");

async function request<T>(path: string, init: RequestInit): Promise<T> {
  if (!API_BASE) {
    throw new Error("Research analysis API is not configured. Set NEXT_PUBLIC_RESEARCH_API_URL and start backend/research_api.py.");
  }
  const started = performance.now();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    logClientEvent("error", "lib/research-api.ts", "request_failed", {
      path,
      duration_ms: Math.round((performance.now() - started) * 100) / 100,
      reason: "network",
    });
    throw new Error("Research analysis API is unreachable. Check the backend URL and that the API is running.");
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    logClientEvent("error", "lib/research-api.ts", "request_failed", {
      path,
      status_code: response.status,
      duration_ms: Math.round((performance.now() - started) * 100) / 100,
      reason: "http",
    });
    throw new Error(typeof payload.detail === "string" ? payload.detail : `Research API request failed (${response.status}).`);
  }
  logClientEvent("info", "lib/research-api.ts", "request_completed", {
    path,
    status_code: response.status,
    duration_ms: Math.round((performance.now() - started) * 100) / 100,
  });
  return payload as T;
}

export const researchApi = {
  analyzePdf(file: File): Promise<PaperAnalysis> {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const body = new FormData();
    body.append("file", file);
    return request<PaperAnalysis>("/api/papers/analyze", { method: "POST", body });
  },
  ask(question: string, pages: PaperAnalysis["pages"]) {
    return request<{ answer: string; sources: { score: number; text: string; page: number }[]; grounded: boolean }>(
      "/api/papers/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, pages, top_k: 5 }) });
  },
};

import { logClientEvent } from "./client-logging";

export type EvidenceItem = { text: string; page: number };
export type VerificationStatus =
  | "supported"
  | "partially_supported"
  | "contradicted"
  | "insufficient_evidence";
export type ClaimEvidence = {
  evidence_id: string;
  claim_id: string;
  text: string;
  page: number | null;
  section: string | null;
  relevance_score: number;
};
export type VerifiedClaim = {
  claim_id: string;
  text: string;
  claim_type: string;
  source_section: string | null;
  source_page: number | null;
  importance: "high" | "medium";
  status: VerificationStatus;
  explanation: string;
  evidence_ids: string[];
  confidence: number;
  confidence_note: string;
  evidence: ClaimEvidence[];
};
export type ClaimVerification = {
  document_id: string;
  total_claims: number;
  claim_limit: number;
  claim_limit_reached: boolean;
  verification_summary: Record<VerificationStatus, number>;
  claims: VerifiedClaim[];
  method_note: string;
};
export type DimensionStatus = "present" | "partial" | "missing";
export type ReadinessBand = "high_readiness" | "moderate_readiness" | "low_readiness";
export type ArtifactItem = {
  value: string;
  page: number | null;
  section: string | null;
  snippet: string;
};
export type ReproducibilityDimension = {
  dimension: string;
  label: string;
  weight: number;
  status: DimensionStatus;
  contribution_points: number;
  summary: string;
  evidence: { text: string; page: number | null; section: string | null }[];
  missing_items: string[];
};
export type ReproducibilityArtifacts = {
  datasets: ArtifactItem[];
  metrics: ArtifactItem[];
  hyperparameters: ArtifactItem[];
  hardware: ArtifactItem[];
  frameworks: ArtifactItem[];
  repositories: ArtifactItem[];
  seeds_and_runs: ArtifactItem[];
};
export type ReproducibilityReport = {
  document_id: string;
  filename: string;
  page_count: number;
  reproducibility_score: number;
  readiness_band: ReadinessBand;
  score_note: string;
  summary_counts: Record<DimensionStatus, number>;
  dimensions: ReproducibilityDimension[];
  artifacts: ReproducibilityArtifacts;
  missing_details_checklist: string[];
};
export type ContributionItem = {
  contribution_id: string;
  text: string;
  contribution_type: "method" | "dataset" | "benchmark" | "theory" | "system" | "empirical_finding" | "other";
  importance: "high" | "medium";
  page: number | null;
  section: string | null;
};
export type LimitationItem = {
  limitation_id: string;
  text: string;
  category: "scope" | "data" | "compute" | "methodology" | "generalizability" | "ethical_bias" | "other";
  page: number | null;
  section: string | null;
};
export type FutureWorkItem = {
  future_id: string;
  text: string;
  page: number | null;
  section: string | null;
};
export type GapSourceType = "author_stated" | "evidence_gap" | "reproducibility_gap";
export type GapPriority = "high" | "medium" | "low";
export type ResearchGapItem = {
  gap_id: string;
  title: string;
  description: string;
  source_type: GapSourceType;
  priority: GapPriority;
  suggested_direction: string;
  evidence: { text: string; page: number | null; section: string | null }[];
};
export type ResearchGapReport = {
  document_id: string;
  filename: string;
  page_count: number;
  gap_note: string;
  summary_counts: {
    contributions: number;
    limitations: number;
    future_work: number;
    research_gaps: number;
    high_priority_gaps: number;
  };
  contributions: ContributionItem[];
  limitations: LimitationItem[];
  future_work: FutureWorkItem[];
  research_gaps: ResearchGapItem[];
};
export type ExtractedKeyword = {
  term: string;
  score: number;
  frequency: number;
  source: "author_listed" | "extracted";
  first_page: number | null;
};
export type ExtractedReference = {
  ref_id: string;
  raw_text: string;
  year: number | null;
  page: number | null;
};
export type MetadataExtraction = {
  document_id: string;
  filename: string;
  page_count: number;
  word_count: number;
  keywords: ExtractedKeyword[];
  citations: {
    in_text_count: number;
    parsed_reference_count: number;
    top_cited_markers: { marker: string; count: number }[];
  };
  references: ExtractedReference[];
};
export type ComparisonDocument = {
  document_id: string;
  filename: string;
  title: string | null;
  page_count: number;
  word_count: number;
  keywords: ExtractedKeyword[];
  citations: MetadataExtraction["citations"];
  evidence_summary: Record<VerificationStatus, number>;
  reproducibility: {
    score: number;
    readiness_band: ReadinessBand;
    datasets: string[];
    metrics: string[];
    frameworks: string[];
    hardware: string[];
    repositories: string[];
  };
  gaps_summary: ResearchGapReport["summary_counts"];
};
export type ComparisonReport = {
  comparison_id: string;
  document_count: number;
  comparison_note: string;
  documents: ComparisonDocument[];
  overlaps: {
    shared_keywords: string[];
    shared_datasets: string[];
    shared_metrics: string[];
    shared_frameworks: string[];
    unique_keywords_per_doc: Record<string, string[]>;
  };
  pairwise_similarity: {
    doc_a: string;
    doc_b: string;
    lexical_similarity: number;
  }[];
  comparison_highlights: string[];
};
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
  claim_verification: ClaimVerification;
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
  analyzeEvidence(file: File): Promise<ClaimVerification> {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const body = new FormData();
    body.append("file", file);
    return request<ClaimVerification>("/api/evidence/analyze", { method: "POST", body });
  },
  analyzeReproducibility(file: File): Promise<ReproducibilityReport> {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const body = new FormData();
    body.append("file", file);
    return request<ReproducibilityReport>("/api/reproducibility/analyze", { method: "POST", body });
  },
  analyzeResearchGaps(
    file: File,
    evidenceReport?: ClaimVerification,
    reproducibilityReport?: ReproducibilityReport,
  ): Promise<ResearchGapReport> {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const body = new FormData();
    body.append("file", file);
    if (evidenceReport) body.append("evidence_report", JSON.stringify(evidenceReport));
    if (reproducibilityReport) body.append("reproducibility_report", JSON.stringify(reproducibilityReport));
    return request<ResearchGapReport>("/api/gaps/analyze", { method: "POST", body });
  },
  extractMetadata(file: File): Promise<MetadataExtraction> {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const body = new FormData();
    body.append("file", file);
    return request<MetadataExtraction>("/api/metadata/extract", { method: "POST", body });
  },
  comparePapers(files: File[]): Promise<ComparisonReport> {
    if (files.length < 2 || files.length > 4) throw new Error("Choose between 2 and 4 PDFs to compare.");
    const body = new FormData();
    for (const file of files) {
      if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose PDF files only.");
      if (file.size > 20 * 1024 * 1024) throw new Error("Choose PDFs smaller than 20 MB each.");
      body.append("files", file);
    }
    return request<ComparisonReport>("/api/compare/analyze", { method: "POST", body });
  },
  ask(question: string, pages: PaperAnalysis["pages"]) {
    return request<{ answer: string; sources: { score: number; text: string; page: number }[]; grounded: boolean }>(
      "/api/papers/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, pages, top_k: 5 }) });
  },
};

"use client";

import { useEffect, useState } from "react";
import { ComparisonReport, DimensionStatus, GapSourceType, MetadataExtraction, PaperAnalysis, ReproducibilityReport, ResearchGapReport, researchApi, VerificationStatus } from "@/lib/research-api";

type ClaimFilter = "all" | VerificationStatus;

const STATUS_STYLES: Record<VerificationStatus, string> = {
  supported: "border-emerald-700/30 bg-emerald-50 text-emerald-800",
  partially_supported: "border-amber-700/30 bg-amber-50 text-amber-800",
  contradicted: "border-rose-700/30 bg-rose-50 text-rose-800",
  insufficient_evidence: "border-slate-500/30 bg-slate-50 text-slate-700",
};

const STATUS_LABELS: Record<VerificationStatus, string> = {
  supported: "Supported (heuristic)",
  partially_supported: "Partially supported",
  contradicted: "Contradicted (heuristic)",
  insufficient_evidence: "Insufficient evidence",
};

export default function AnalyzePage() {
  const [file, setFile] = useState<File | null>(null);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<PaperAnalysis | null>(null);
  const [claimFilter, setClaimFilter] = useState<ClaimFilter>("all");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<{ answer: string; sources: { text: string; page: number }[]; grounded: boolean } | null>(null);
  const [loading, setLoading] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"summary" | "evidence" | "reproducibility" | "gaps" | "metadata" | "compare">("summary");
  const [reproducibility, setReproducibility] = useState<ReproducibilityReport | null>(null);
  const [gapReport, setGapReport] = useState<ResearchGapReport | null>(null);
  const [metadata, setMetadata] = useState<MetadataExtraction | null>(null);
  const [comparisonFiles, setComparisonFiles] = useState<File[]>([]);
  const [comparison, setComparison] = useState<ComparisonReport | null>(null);
  const [reproLoading, setReproLoading] = useState(false);
  const [gapLoading, setGapLoading] = useState(false);
  const [metadataLoading, setMetadataLoading] = useState(false);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [dimensionFilter, setDimensionFilter] = useState<"all" | DimensionStatus>("all");
  const [gapFilter, setGapFilter] = useState<"all" | "high" | GapSourceType>("all");
  const [expandedDimensions, setExpandedDimensions] = useState<Record<string, boolean>>({});
  const [expandedGaps, setExpandedGaps] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!file) {
      setPdfUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPdfUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function analyze() {
    if (!file) return;
    setLoading(true); setError(null); setAnalysis(null); setAnswer(null);
    try { setAnalysis(await researchApi.analyzePdf(file)); }
    catch (e) { setError(e instanceof Error ? e.message : "PDF analysis failed."); }
    finally { setLoading(false); }
  }

  async function ask() {
    if (!analysis || !question.trim()) return;
    setAsking(true); setError(null);
    try { setAnswer(await researchApi.ask(question, analysis.pages)); }
    catch (e) { setError(e instanceof Error ? e.message : "Question answering failed."); }
    finally { setAsking(false); }
  }

  async function analyzeReproducibility() {
    if (!file) return;
    setReproLoading(true);
    setError(null);
    try {
      setReproducibility(await researchApi.analyzeReproducibility(file));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reproducibility analysis failed.");
    } finally {
      setReproLoading(false);
    }
  }

  async function analyzeResearchGaps() {
    if (!file) return;
    setGapLoading(true);
    setError(null);
    try {
      setGapReport(await researchApi.analyzeResearchGaps(file, analysis?.claim_verification, reproducibility ?? undefined));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Research gap analysis failed.");
    } finally {
      setGapLoading(false);
    }
  }

  async function extractMetadata() {
    if (!file) return;
    setMetadataLoading(true);
    setError(null);
    try {
      setMetadata(await researchApi.extractMetadata(file));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Metadata extraction failed.");
    } finally {
      setMetadataLoading(false);
    }
  }

  function selectComparisonFiles(selected: File[]) {
    setError(null);
    if (selected.some(candidate => !candidate.name.toLowerCase().endsWith(".pdf"))) {
      setError("Choose PDF files only.");
      return;
    }
    if (selected.some(candidate => candidate.size > 20 * 1024 * 1024)) {
      setError("Choose PDFs smaller than 20 MB each.");
      return;
    }
    if (selected.length > 4) {
      setError("Choose no more than 4 PDFs to compare.");
      return;
    }
    setComparisonFiles(selected);
    setComparison(null);
  }

  async function comparePapers() {
    setComparisonLoading(true);
    setError(null);
    try {
      setComparison(await researchApi.comparePapers(comparisonFiles));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Paper comparison failed.");
    } finally {
      setComparisonLoading(false);
    }
  }

  const claims = analysis?.claim_verification.claims ?? [];
  const visibleClaims = claims.filter(claim => claimFilter === "all" || claim.status === claimFilter);
  const visibleGaps = gapReport?.research_gaps.filter(gap =>
    gapFilter === "all" || (gapFilter === "high" ? gap.priority === "high" : gap.source_type === gapFilter),
  ) ?? [];

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-8 py-8 sm:py-12">
      <header className="mb-8">
        <p className="access-no text-archive mb-2">DOCUMENT ANALYSIS</p>
        <h1 className="font-serif text-2xl sm:text-3xl text-ink mb-2">Analyze a research paper</h1>
        <p className="text-ink-muted text-sm">Upload a text-based PDF for section summaries, author-stated limitations, tentative research opportunities and page-level evidence.</p>
      </header>

      <section className="index-card p-5 mb-6">
        <label className="block access-no mb-2" htmlFor="paper-pdf">PDF FILE · MAX 20 MB</label>
        <input id="paper-pdf" type="file" accept="application/pdf" onChange={event => {
          setFile(event.target.files?.[0] ?? null); setAnalysis(null); setAnswer(null); setReproducibility(null); setGapReport(null); setMetadata(null); setError(null); setActiveTab("summary");
        }} className="block w-full text-sm text-ink-muted" />
        <button onClick={analyze} disabled={!file || loading} className="mt-4 bg-ink text-bone px-5 py-3 text-sm rounded-sm disabled:opacity-40">
          {loading ? "Analyzing…" : "Analyze PDF"}
        </button>
      </section>

      {file && (
        <nav className="flex flex-wrap gap-2 mb-5" aria-label="Analysis sections">
          {(["summary", "evidence", "reproducibility", "gaps", "metadata", "compare"] as const).map(tab => (
            <button
              key={tab}
              type="button"
              aria-current={activeTab === tab ? "page" : undefined}
              onClick={() => setActiveTab(tab)}
              className={`border px-3 py-2 text-sm ${activeTab === tab ? "bg-ink text-bone" : "hairline text-ink"}`}
            >
              {tab === "summary" ? "Summary" : tab === "evidence" ? "Evidence Analysis" : tab === "reproducibility" ? "Reproducibility" : tab === "gaps" ? "Research Gaps" : tab === "metadata" ? "Keywords & Citations" : "Compare Papers"}
            </button>
          ))}
        </nav>
      )}

      {error && <div role="alert" className="border border-stamp/40 bg-stamp/5 text-stamp text-sm px-4 py-3 rounded-sm mb-6">{error}</div>}

      {analysis && <>
        {activeTab === "reproducibility" && (
          <section className="index-card p-5 sm:p-7 mb-5" aria-labelledby="reproducibility-heading">
            <div className="flex flex-wrap items-start justify-between gap-4 mb-5">
              <div>
                <p className="access-no mb-2">METHODOLOGY COMPLETENESS</p>
                <h2 id="reproducibility-heading" className="font-serif text-xl text-ink">Reproducibility audit</h2>
              </div>
              <button type="button" onClick={analyzeReproducibility} disabled={reproLoading} className="bg-ink text-bone px-4 py-2 text-sm rounded-sm disabled:opacity-40">
                {reproLoading ? "Auditing…" : reproducibility ? "Run again" : "Audit reproducibility"}
              </button>
            </div>

            {!reproducibility ? (
              <p className="text-sm text-ink-muted" role="status">
                {reproLoading ? "Extracting methodology artifacts and scoring 8 dimensions…" : "No reproducibility report yet. Run the audit for this PDF."}
              </p>
            ) : (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-5">
                  <div className="border hairline p-4 col-span-2"><p className="access-no">SCORE</p><p className="text-3xl font-serif text-ink">{reproducibility.reproducibility_score}<span className="text-sm text-ink-muted"> / 100</span></p></div>
                  <div className="border hairline p-3"><p className="access-no">READINESS</p><p className="text-sm text-ink mt-1">{reproducibility.readiness_band.replace(/_/g, " ")}</p></div>
                  <div className="border hairline p-3"><p className="access-no">PRESENT</p><p className="text-xl text-ink">{reproducibility.summary_counts.present}</p></div>
                  <div className="border hairline p-3"><p className="access-no">PARTIAL</p><p className="text-xl text-ink">{reproducibility.summary_counts.partial}</p></div>
                  <div className="border hairline p-3"><p className="access-no">MISSING</p><p className="text-xl text-ink">{reproducibility.summary_counts.missing}</p></div>
                </div>
                <p className="text-xs text-ink-muted mb-5">{reproducibility.score_note}</p>

                <div className="mb-6">
                  <p className="access-no mb-3">EXPERIMENT ARTIFACTS</p>
                  {([
                    ["datasets", "Datasets"], ["metrics", "Metrics"], ["hyperparameters", "Hyperparameters"],
                    ["hardware", "Hardware"], ["frameworks", "Frameworks"], ["seeds_and_runs", "Seeds / Runs"],
                  ] as const).map(([key, label]) => (
                    <div key={key} className="mb-3">
                      <p className="text-xs font-medium text-ink mb-1">{label}</p>
                      <div className="flex flex-wrap gap-2">
                        {reproducibility.artifacts[key].length === 0 ? <span className="text-xs text-ink-muted">None detected</span> :
                          reproducibility.artifacts[key].map((item, index) => (
                            <span key={`${item.value}-${index}`} className="border hairline px-2 py-1 text-xs text-ink">
                              {item.value}{item.page !== null ? ` · p. ${item.page}` : ""}
                            </span>
                          ))}
                      </div>
                    </div>
                  ))}
                  <p className="text-xs font-medium text-ink mb-1">Repository URLs</p>
                  <div className="flex flex-wrap gap-2">
                    {reproducibility.artifacts.repositories.map((item, index) => (
                      <a key={`${item.value}-${index}`} href={item.value} target="_blank" rel="noopener noreferrer" className="border hairline px-2 py-1 text-xs text-archive underline break-all">
                        {item.value}{item.page !== null ? ` · p. ${item.page}` : ""}
                      </a>
                    ))}
                    {reproducibility.artifacts.repositories.length === 0 && <span className="text-xs text-ink-muted">None detected</span>}
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 mb-4" aria-label="Dimension status filters">
                  {(["all", "present", "partial", "missing"] as const).map(filter => (
                    <button key={filter} type="button" aria-label={`Show ${filter} dimensions`} aria-pressed={dimensionFilter === filter} onClick={() => setDimensionFilter(filter)} className={`border px-3 py-1.5 text-xs ${dimensionFilter === filter ? "bg-ink text-bone" : "hairline text-ink"}`}>
                      {filter[0].toUpperCase() + filter.slice(1)}
                    </button>
                  ))}
                </div>

                <div className="space-y-3 mb-6">
                  {reproducibility.dimensions.filter(d => dimensionFilter === "all" || d.status === dimensionFilter).map(dimension => {
                    const expanded = !!expandedDimensions[dimension.dimension];
                    return (
                      <article key={dimension.dimension} className="border hairline p-4">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div><p className="text-sm font-medium text-ink">{dimension.label}</p><p className="text-xs text-ink-muted">Weight {dimension.weight} · {dimension.contribution_points} points</p></div>
                          <button type="button" aria-expanded={expanded} aria-label={`${expanded ? "Collapse" : "Expand"} ${dimension.label}`} onClick={() => setExpandedDimensions(prev => ({ ...prev, [dimension.dimension]: !expanded }))} className="border hairline px-2 py-1 text-xs text-ink">
                            {dimension.status} · {expanded ? "Collapse" : "Expand"}
                          </button>
                        </div>
                        <p className="text-sm text-ink-muted mt-2">{dimension.summary}</p>
                        {expanded && (
                          <div className="mt-3">
                            {dimension.evidence.map((item, index) => (
                              <blockquote key={index} className="border-l-2 border-archive/40 pl-3 mb-2">
                                <p className="text-sm text-ink">“{item.text}”</p>
                                <p className="text-xs text-ink-muted">{item.section ?? "Section unavailable"} · {item.page === null ? "Page unavailable" : `p. ${item.page}`}</p>
                              </blockquote>
                            ))}
                            {dimension.missing_items.length > 0 && <p className="text-xs text-amber-800 mt-2">Missing: {dimension.missing_items.join(", ")}</p>}
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>

                <div>
                  <p className="access-no mb-3">MISSING DETAILS CHECKLIST</p>
                  {reproducibility.missing_details_checklist.length === 0 ? <p className="text-sm text-ink-muted">No missing details flagged.</p> :
                    <ol className="list-decimal pl-5 space-y-2">{reproducibility.missing_details_checklist.map((item, index) => <li key={index} className="text-sm text-ink">{item}</li>)}</ol>}
                </div>
              </>
            )}
          </section>
        )}

        {activeTab === "gaps" && (
          <section className="index-card p-5 sm:p-7 mb-5" aria-labelledby="research-gaps-heading">
            <div className="flex flex-wrap items-start justify-between gap-4 mb-5">
              <div>
                <p className="access-no mb-2">CONTRIBUTIONS · LIMITATIONS · OPEN DIRECTIONS</p>
                <h2 id="research-gaps-heading" className="font-serif text-xl text-ink">Research gap intelligence</h2>
              </div>
              <button type="button" onClick={analyzeResearchGaps} disabled={!file || gapLoading} className="bg-ink text-bone px-4 py-2 text-sm rounded-sm disabled:opacity-40">
                {gapLoading ? "Analyzing…" : gapReport ? "Run again" : "Analyze research gaps"}
              </button>
            </div>
            {!gapReport ? (
              <p className="text-sm text-ink-muted" role="status">
                {gapLoading ? "Extracting contributions, limitations, and research opportunities…" : file ? "No research-gap report yet. Run the analysis for this PDF." : "Upload a PDF to analyze its contributions and research gaps."}
              </p>
            ) : (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 mb-5" aria-label="Research gap summary counts">
                  <div className="border hairline p-3"><p className="access-no">CONTRIBUTIONS</p><p className="text-lg text-ink">{gapReport.summary_counts.contributions}</p></div>
                  <div className="border hairline p-3"><p className="access-no">LIMITATIONS</p><p className="text-lg text-ink">{gapReport.summary_counts.limitations}</p></div>
                  <div className="border hairline p-3"><p className="access-no">FUTURE WORK</p><p className="text-lg text-ink">{gapReport.summary_counts.future_work}</p></div>
                  <div className="border hairline p-3"><p className="access-no">TOTAL GAPS</p><p className="text-lg text-ink">{gapReport.summary_counts.research_gaps}</p></div>
                  <div className="border hairline p-3"><p className="access-no">HIGH PRIORITY</p><p className="text-lg text-ink">{gapReport.summary_counts.high_priority_gaps}</p></div>
                </div>
                <p className="text-xs text-ink-muted mb-6">{gapReport.gap_note}</p>

                <section className="mb-6" aria-labelledby="contributions-heading">
                  <p id="contributions-heading" className="access-no mb-3">KEY CLAIMED CONTRIBUTIONS</p>
                  {gapReport.contributions.length === 0 ? <p className="text-sm text-ink-muted">No contribution statements were detected.</p> :
                    <div className="space-y-3">{gapReport.contributions.map(item => (
                      <article key={item.contribution_id} className="border hairline p-4">
                        <div className="flex flex-wrap gap-2 mb-2">
                          <span className="border hairline px-2 py-1 text-xs text-ink">{item.contribution_type.replace(/_/g, " ")}</span>
                          <span className="border hairline px-2 py-1 text-xs text-ink">{item.importance} importance</span>
                        </div>
                        <blockquote className="text-sm leading-relaxed text-ink">“{item.text}”</blockquote>
                        <p className="text-xs text-ink-muted mt-2">{item.section ?? "Section unavailable"} · {item.page === null ? "Page unavailable" : `p. ${item.page}`}</p>
                      </article>
                    ))}</div>}
                </section>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
                  <section className="border hairline p-4" aria-labelledby="limitations-heading">
                    <p id="limitations-heading" className="access-no mb-3">AUTHOR-STATED LIMITATIONS</p>
                    {gapReport.limitations.length === 0 ? <p className="text-sm text-ink-muted">No explicit limitations were detected.</p> :
                      <ul className="space-y-3">{gapReport.limitations.map(item => (
                        <li key={item.limitation_id}>
                          <p className="text-xs text-archive mb-1">{item.category.replace(/_/g, " ")}</p>
                          <blockquote className="text-sm text-ink">“{item.text}”</blockquote>
                          <p className="text-xs text-ink-muted mt-1">{item.section ?? "Section unavailable"} · {item.page === null ? "Page unavailable" : `p. ${item.page}`}</p>
                        </li>
                      ))}</ul>}
                  </section>
                  <section className="border hairline p-4" aria-labelledby="future-work-heading">
                    <p id="future-work-heading" className="access-no mb-3">FUTURE WORK & OPEN QUESTIONS</p>
                    {gapReport.future_work.length === 0 ? <p className="text-sm text-ink-muted">No future-work statements were detected.</p> :
                      <ul className="space-y-3">{gapReport.future_work.map(item => (
                        <li key={item.future_id}>
                          <blockquote className="text-sm text-ink">“{item.text}”</blockquote>
                          <p className="text-xs text-ink-muted mt-1">{item.section ?? "Section unavailable"} · {item.page === null ? "Page unavailable" : `p. ${item.page}`}</p>
                        </li>
                      ))}</ul>}
                  </section>
                </div>

                <section aria-labelledby="actionable-gaps-heading">
                  <p id="actionable-gaps-heading" className="access-no mb-3">ACTIONABLE RESEARCH GAPS</p>
                  <div className="flex flex-wrap gap-2 mb-4" aria-label="Research gap filters">
                    {([
                      ["all", "All"], ["high", "High priority"], ["author_stated", "Author stated"],
                      ["evidence_gap", "Evidence gap"], ["reproducibility_gap", "Reproducibility gap"],
                    ] as const).map(([filter, label]) => (
                      <button key={filter} type="button" aria-pressed={gapFilter === filter} onClick={() => setGapFilter(filter)} className={`border px-3 py-1.5 text-xs ${gapFilter === filter ? "bg-ink text-bone" : "hairline text-ink"}`}>
                        {label}
                      </button>
                    ))}
                  </div>
                  {visibleGaps.length === 0 ? <p className="text-sm text-ink-muted" role="status">{gapReport.research_gaps.length === 0 ? "No grounded research gaps were identified from this paper and the supplied analysis signals." : "No gaps match this filter."}</p> :
                    <div className="space-y-3" aria-live="polite">{visibleGaps.map(gap => {
                      const expanded = !!expandedGaps[gap.gap_id];
                      return (
                        <article key={gap.gap_id} className="border hairline p-4">
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div>
                              <h3 className="text-sm font-medium text-ink">{gap.title}</h3>
                              <p className="text-xs text-ink-muted mt-1">{gap.source_type.replace(/_/g, " ")} · {gap.priority} priority</p>
                            </div>
                            <button type="button" aria-expanded={expanded} aria-label={`${expanded ? "Collapse" : "Expand"} ${gap.title}`} onClick={() => setExpandedGaps(prev => ({ ...prev, [gap.gap_id]: !expanded }))} className="border hairline px-2 py-1 text-xs text-ink">
                              {expanded ? "Collapse" : "View details"}
                            </button>
                          </div>
                          <p className="text-sm text-ink-muted mt-2">{gap.description}</p>
                          {expanded && (
                            <div className="mt-4 border-t hairline pt-3">
                              <p className="access-no mb-2">SUGGESTED DIRECTION</p>
                              <p className="text-sm text-ink mb-4">{gap.suggested_direction}</p>
                              <p className="access-no mb-2">SUPPORTING EVIDENCE</p>
                              {gap.evidence.length === 0 ? <p className="text-sm text-ink-muted">The linked analysis signal did not include a direct passage from the PDF.</p> :
                                <ul className="space-y-3">{gap.evidence.map((item, index) => (
                                  <li key={`${gap.gap_id}-evidence-${index}`} className="border-l-2 border-archive/40 pl-3">
                                    <blockquote className="text-sm text-ink">“{item.text}”</blockquote>
                                    <p className="text-xs text-ink-muted mt-1">{item.section ?? "Section unavailable"} · {item.page === null ? "Page unavailable" : `p. ${item.page}`}</p>
                                  </li>
                                ))}</ul>}
                            </div>
                          )}
                        </article>
                      );
                    })}</div>}
                </section>
              </>
            )}
          </section>
        )}

        {(activeTab === "summary" || activeTab === "evidence") && <>
        <section className="index-card p-5 sm:p-7 mb-5">
          <p className="access-no mb-2">PAPER OVERVIEW · {analysis.page_count} PAGES</p>
          <h2 className="font-serif text-xl text-ink mb-2">{analysis.title}</h2>
          {analysis.authors && <p className="text-sm text-ink-muted mb-4">{analysis.authors}</p>}
          <p className="text-sm leading-relaxed text-ink">{analysis.executive_summary}</p>
          <p className="text-xs text-ink-muted mt-4">{analysis.interpretation_label}</p>
        </section>

        <section className="index-card p-5 sm:p-7 mb-5">
          <p className="access-no mb-3">SECTION-WISE SUMMARIES</p>
          <div className="space-y-4">
            {Object.entries(analysis.section_summaries).map(([name, item]) => (
              <div key={name} className="border-b hairline pb-3 last:border-0">
                <h3 className="font-medium capitalize text-ink mb-1">{name.replace(/_/g, " ")} <span className="access-no ml-2">P. {item.pages.join(", ")}</span></h3>
                <p className="text-sm leading-relaxed text-ink-muted">{item.summary}</p>
              </div>
            ))}
            {Object.keys(analysis.section_summaries).length === 0 && <p className="text-sm text-ink-muted">No standard section headings were confidently detected.</p>}
          </div>
        </section>

        <section className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-5">
          <div className="index-card p-5">
            <p className="access-no mb-3">RESEARCH PROBLEM & OBJECTIVES · EVIDENCE</p>
            {analysis.research_problem_evidence.length ? analysis.research_problem_evidence.map((item, i) => <p key={i} className="text-sm text-ink mb-3">{item.text} <span className="access-no">P. {item.page}</span></p>) : <p className="text-sm text-ink-muted">No explicit problem statement was detected.</p>}
            {analysis.research_objectives_evidence.length > 0 && <><p className="access-no mt-4 mb-2">OBJECTIVES</p>{analysis.research_objectives_evidence.map((item, i) => <p key={i} className="text-sm text-ink mb-3">{item.text} <span className="access-no">P. {item.page}</span></p>)}</>}
          </div>
          <div className="index-card p-5">
            <p className="access-no mb-3">FINDINGS · EVIDENCE</p>
            {analysis.main_findings_evidence.length ? analysis.main_findings_evidence.map((item, i) => <p key={i} className="text-sm text-ink mb-3">{item.text} <span className="access-no">P. {item.page}</span></p>) : <p className="text-sm text-ink-muted">No explicit findings phrase was detected.</p>}
            <p className="access-no mt-4 mb-2">METHODOLOGY</p>
            <p className="text-sm text-ink-muted">{analysis.methodology_summary}</p>
          </div>
        </section>

        <section className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-5">
          <div className="index-card p-5">
            <p className="access-no mb-3">AUTHOR-STATED LIMITATIONS</p>
            {analysis.author_stated_limitations.length ? analysis.author_stated_limitations.map((item, i) => <p key={i} className="text-sm text-ink mb-3">“{item.text}” <span className="access-no">P. {item.page}</span></p>) : <p className="text-sm text-ink-muted">No explicit limitations statement detected.</p>}
            {analysis.author_stated_future_work.length > 0 && <><p className="access-no mt-4 mb-2">AUTHOR-STATED FUTURE WORK</p>{analysis.author_stated_future_work.map((item, i) => <p key={i} className="text-sm text-ink mb-3">“{item.text}” <span className="access-no">P. {item.page}</span></p>)}</>}
          </div>
          <div className="index-card p-5">
            <p className="access-no mb-3">AI-SUGGESTED OPPORTUNITIES · HYPOTHESES</p>
            {analysis.research_gaps.ai_suggested_opportunities.length ? analysis.research_gaps.ai_suggested_opportunities.map((item, i) => <div key={i} className="mb-4 last:mb-0">
              <p className="text-sm text-ink">{item.description}</p><p className="text-xs text-ink-muted mt-1">Evidence: “{item.evidence}” · p. {item.page}</p><p className="text-xs text-archive mt-1">{item.confidence}</p>
            </div>) : <p className="text-sm text-ink-muted">No evidence anchors were found for a follow-up hypothesis; this does not prove that no research gaps exist.</p>}
          </div>
        </section>

        <section className="index-card p-5 sm:p-7 mb-5" aria-labelledby="claim-verification-heading">
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4 mb-4">
            <div>
              <p className="access-no mb-2">CLAIM-TO-EVIDENCE REVIEW</p>
              <h2 id="claim-verification-heading" className="font-serif text-xl text-ink">
                Evidence traceability
              </h2>
            </div>
            <label className="text-sm text-ink-muted">
              <span className="mr-2">Filter claims</span>
              <select
                value={claimFilter}
                onChange={event => setClaimFilter(event.target.value as ClaimFilter)}
                className="border hairline bg-surface px-2 py-1.5 text-ink"
              >
                <option value="all">All claims</option>
                <option value="supported">Supported</option>
                <option value="partially_supported">Partially supported</option>
                <option value="contradicted">Contradicted</option>
                <option value="insufficient_evidence">Insufficient evidence</option>
              </select>
            </label>
          </div>

          <p className="text-sm text-ink-muted mb-5">
            {analysis.claim_verification.method_note} These rule-based labels are not scientific proof or peer review.
          </p>
          {analysis.claim_verification.claim_limit_reached && (
            <p className="text-sm text-amber-800 mb-5" role="status">
              The {analysis.claim_verification.claim_limit}-claim extraction limit was reached; additional claims may not be shown.
            </p>
          )}

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 mb-6" aria-label="Claim verification summary">
            <div className="border hairline p-3"><p className="access-no">TOTAL</p><p className="text-lg text-ink">{analysis.claim_verification.total_claims}</p></div>
            <div className="border hairline p-3"><p className="access-no">SUPPORTED</p><p className="text-lg text-ink">{analysis.claim_verification.verification_summary.supported}</p></div>
            <div className="border hairline p-3"><p className="access-no">PARTIAL</p><p className="text-lg text-ink">{analysis.claim_verification.verification_summary.partially_supported}</p></div>
            <div className="border hairline p-3"><p className="access-no">CONTRADICTED</p><p className="text-lg text-ink">{analysis.claim_verification.verification_summary.contradicted}</p></div>
            <div className="border hairline p-3"><p className="access-no">INSUFFICIENT</p><p className="text-lg text-ink">{analysis.claim_verification.verification_summary.insufficient_evidence}</p></div>
          </div>

          {claims.length === 0 ? (
            <p className="text-sm text-ink-muted" role="status">
              No assertion-bearing claims were extracted from the available text. This does not mean the paper contains no claims.
            </p>
          ) : visibleClaims.length === 0 ? (
            <p className="text-sm text-ink-muted" role="status">No claims match this filter.</p>
          ) : (
            <div className="space-y-3" aria-live="polite">
              {visibleClaims.map(claim => (
                <article key={claim.claim_id} className="border hairline p-4 sm:p-5">
                  <div className="flex flex-wrap items-center gap-2 mb-3">
                    <span className={`inline-flex border px-2 py-1 text-xs font-medium ${STATUS_STYLES[claim.status]}`}>
                      {STATUS_LABELS[claim.status]}
                    </span>
                    <span className="access-no">{claim.claim_type.replace(/_/g, " ")}</span>
                    <span className="access-no">{claim.importance} importance</span>
                  </div>
                  <p className="text-sm leading-relaxed text-ink">{claim.text}</p>
                  <p className="text-sm leading-relaxed text-ink-muted mt-3">{claim.explanation}</p>
                  <p className="text-xs text-ink-muted mt-2">
                    Claim source: {claim.source_section ?? "Section unavailable"} ·{" "}
                    {claim.source_page === null ? "Page unavailable" : pdfUrl ? (
                      <a className="underline underline-offset-2 text-archive" href={`${pdfUrl}#page=${claim.source_page}`} target="_blank" rel="noreferrer">
                        page {claim.source_page}
                      </a>
                    ) : `page ${claim.source_page}`}
                    {" "}· Evidence-ranking score: {claim.confidence.toFixed(2)} (not a probability)
                  </p>
                  <details className="mt-4">
                    <summary className="cursor-pointer text-sm font-medium text-archive">
                      Evidence passages ({claim.evidence.length})
                    </summary>
                    {claim.evidence.length === 0 ? (
                      <p className="text-sm text-ink-muted mt-3">No sufficiently relevant passage was found. Missing evidence is not proof of falsity.</p>
                    ) : (
                      <ol className="mt-3 space-y-3">
                        {claim.evidence.map(item => (
                          <li key={item.evidence_id} className="border-l-2 border-archive/40 pl-3">
                            <p className="text-sm leading-relaxed text-ink">{item.text}</p>
                            <p className="text-xs text-ink-muted mt-1">
                              {item.section ?? "Section unavailable"} ·{" "}
                              {item.page === null ? "Page unavailable" : pdfUrl ? (
                                <a className="underline underline-offset-2 text-archive" href={`${pdfUrl}#page=${item.page}`} target="_blank" rel="noreferrer">
                                  open PDF at page {item.page}
                                </a>
                              ) : `page ${item.page}`}
                              {" "}· lexical relevance {item.relevance_score.toFixed(2)}
                            </p>
                          </li>
                        ))}
                      </ol>
                    )}
                  </details>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="index-card p-5 sm:p-7 mb-5">
          <p className="access-no mb-3">ASK THIS PAPER · EXTRACTIVE EVIDENCE RETRIEVAL</p>
          <textarea value={question} onChange={event => setQuestion(event.target.value)} rows={2} placeholder="What dataset and evaluation method does the paper use?" className="w-full border hairline bg-surface px-3 py-2 text-sm resize-y" />
          <button onClick={ask} disabled={!question.trim() || asking} className="mt-3 bg-ink text-bone px-5 py-2.5 text-sm rounded-sm disabled:opacity-40">{asking ? "Searching evidence…" : "Find evidence"}</button>
          {answer && <div className="mt-5 border-t hairline pt-4"><p className="access-no mb-2">{answer.grounded ? "MATCHING PASSAGES" : "NO SUPPORTING EVIDENCE"}</p><p className="text-sm whitespace-pre-line text-ink">{answer.answer}</p></div>}
        </section>

        <section className="index-card p-5 sm:p-7">
          <p className="access-no mb-2">EXTRACTED METADATA</p>
          <p className="text-sm text-ink-muted">Keywords: {analysis.keywords.join(", ") || "Not detected"}</p>
          <p className="text-sm text-ink-muted mt-2">Models/datasets mentioned: {analysis.models_and_datasets_mentions.join(", ") || "Not detected"}</p>
          <p className="text-sm text-ink-muted mt-2">Detected sections: {analysis.sections_detected.join(", ") || "None"}</p>
        </section>
        </>}
      </>}

      {file && activeTab === "metadata" && (
        <section className="index-card p-5 sm:p-7 mb-5" aria-labelledby="metadata-heading">
          <div className="flex flex-wrap items-start justify-between gap-4 mb-5">
            <div>
              <p className="access-no mb-2">KEYWORD & CITATION EXTRACTION</p>
              <h2 id="metadata-heading" className="font-serif text-xl text-ink">Keywords and references</h2>
            </div>
            <button type="button" onClick={extractMetadata} disabled={metadataLoading} className="bg-ink text-bone px-4 py-2 text-sm rounded-sm disabled:opacity-40">
              {metadataLoading ? "Extracting…" : metadata ? "Run again" : "Extract metadata"}
            </button>
          </div>
          {!metadata ? (
            <p className="text-sm text-ink-muted" role="status">{metadataLoading ? "Extracting keywords and citation markers…" : "Extract ranked keywords, in-text citation markers, and observed references from this PDF."}</p>
          ) : (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
                <div className="border hairline p-3"><p className="access-no">PAGES</p><p className="text-lg text-ink">{metadata.page_count}</p></div>
                <div className="border hairline p-3"><p className="access-no">WORDS</p><p className="text-lg text-ink">{metadata.word_count}</p></div>
                <div className="border hairline p-3"><p className="access-no">IN-TEXT CITATIONS</p><p className="text-lg text-ink">{metadata.citations.in_text_count}</p></div>
                <div className="border hairline p-3"><p className="access-no">PARSED REFERENCES</p><p className="text-lg text-ink">{metadata.citations.parsed_reference_count}</p></div>
              </div>
              <section className="mb-6" aria-labelledby="keywords-heading">
                <h3 id="keywords-heading" className="access-no mb-3">RANKED KEYWORDS</h3>
                {metadata.keywords.length === 0 ? <p className="text-sm text-ink-muted">No keywords were extracted from the available PDF text.</p> :
                  <ul className="flex flex-wrap gap-2">{metadata.keywords.map((item, index) => (
                    <li key={`${item.term}-${index}`} className="border hairline px-2 py-1 text-xs text-ink">
                      {item.term} · {item.source === "author_listed" ? "author listed" : "extracted"}{item.first_page !== null ? ` · p. ${item.first_page}` : ""}
                    </li>
                  ))}</ul>}
              </section>
              <section className="mb-6" aria-labelledby="citation-markers-heading">
                <h3 id="citation-markers-heading" className="access-no mb-3">MOST FREQUENT NUMERIC MARKERS</h3>
                {metadata.citations.top_cited_markers.length === 0 ? <p className="text-sm text-ink-muted">No numeric citation markers were detected.</p> :
                  <ul className="flex flex-wrap gap-2">{metadata.citations.top_cited_markers.map(item => (
                    <li key={item.marker} className="border hairline px-2 py-1 text-xs text-ink">{item.marker} · {item.count}</li>
                  ))}</ul>}
              </section>
              <section aria-labelledby="references-heading">
                <h3 id="references-heading" className="access-no mb-3">OBSERVED REFERENCES</h3>
                {metadata.references.length === 0 ? <p className="text-sm text-ink-muted">No parseable reference entries were observed.</p> :
                  <ol className="list-decimal pl-5 space-y-2">{metadata.references.map((reference, index) => (
                    <li key={`${reference.ref_id}-${index}`} className="text-sm text-ink">
                      {reference.raw_text}
                      <span className="block text-xs text-ink-muted">{reference.ref_id}{reference.year !== null ? ` · ${reference.year}` : ""}{reference.page !== null ? ` · p. ${reference.page}` : ""}</span>
                    </li>
                  ))}</ol>}
              </section>
            </>
          )}
        </section>
      )}

      {file && activeTab === "compare" && (
        <section className="index-card p-5 sm:p-7 mb-5" aria-labelledby="compare-heading">
          <div className="mb-5">
            <p className="access-no mb-2">MULTI-DOCUMENT INTELLIGENCE</p>
            <h2 id="compare-heading" className="font-serif text-xl text-ink">Compare 2–4 research papers</h2>
            <p className="text-sm text-ink-muted mt-2">Choose two to four selectable-text PDFs, up to 20 MB each. All scores and overlaps are heuristic.</p>
          </div>
          <label
            htmlFor="compare-pdfs"
            onDragOver={event => event.preventDefault()}
            onDrop={event => {
              event.preventDefault();
              selectComparisonFiles(Array.from(event.dataTransfer.files));
            }}
            className="block border border-dashed hairline p-4"
          >
            <span className="block access-no mb-2">PDF FILES</span>
            <span className="text-sm text-ink-muted">Choose files or drop 2–4 PDFs here.</span>
          </label>
          <input id="compare-pdfs" type="file" accept="application/pdf,.pdf" multiple onChange={event => selectComparisonFiles(Array.from(event.target.files ?? []))} className="block w-full text-sm text-ink-muted" />
          {comparisonFiles.length > 0 && (
            <ul className="mt-4 space-y-2">
              {comparisonFiles.map((candidate, index) => (
                <li key={`${candidate.name}-${index}`} className="flex items-center justify-between gap-3 border hairline px-3 py-2 text-sm text-ink">
                  <span className="break-all">{candidate.name} <span className="text-xs text-ink-muted">({(candidate.size / (1024 * 1024)).toFixed(1)} MB)</span></span>
                  <button type="button" onClick={() => selectComparisonFiles(comparisonFiles.filter((_, itemIndex) => itemIndex !== index))} aria-label={`Remove ${candidate.name}`} className="underline text-archive">Remove</button>
                </li>
              ))}
            </ul>
          )}
          <button type="button" onClick={comparePapers} disabled={comparisonFiles.length < 2 || comparisonLoading} className="mt-4 bg-ink text-bone px-4 py-2 text-sm rounded-sm disabled:opacity-40">
            {comparisonLoading ? "Comparing…" : comparison ? "Compare again" : "Compare papers"}
          </button>
          {comparison && (
            <div className="mt-6 border-t hairline pt-5">
              <p className="text-sm text-ink-muted mb-5">{comparison.comparison_note}</p>
              <section className="mb-6" aria-labelledby="comparison-documents-heading">
                <h3 id="comparison-documents-heading" className="access-no mb-3">DOCUMENT COMPARISON</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {comparison.documents.map(document => (
                    <article key={document.document_id} className="border hairline p-4">
                      <h4 className="text-sm font-medium text-ink break-words">{document.title || document.filename}</h4>
                      {document.title && <p className="text-xs text-ink-muted break-all">{document.filename}</p>}
                      <p className="text-xs text-ink-muted mt-2">{document.page_count} pages · {document.word_count} words · {document.citations.in_text_count} citation markers · {document.citations.parsed_reference_count} parsed references</p>
                      <p className="text-xs text-ink mt-2">Heuristic reproducibility: {document.reproducibility.score}/100 ({document.reproducibility.readiness_band.replace(/_/g, " ")})</p>
                      <p className="text-xs text-ink-muted mt-2">Contributions {document.gaps_summary.contributions} · limitations {document.gaps_summary.limitations} · candidate gaps {document.gaps_summary.research_gaps}</p>
                      <p className="access-no mt-3 mb-1">KEYWORDS</p>
                      <p className="text-xs text-ink-muted">{document.keywords.slice(0, 8).map(item => item.term).join(", ") || "None detected"}</p>
                    </article>
                  ))}
                </div>
              </section>
              <section className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6" aria-label="Shared findings">
                {([
                  ["shared_keywords", "Shared keywords"], ["shared_datasets", "Shared datasets"],
                  ["shared_metrics", "Shared metrics"], ["shared_frameworks", "Shared frameworks"],
                ] as const).map(([key, label]) => (
                  <div key={key} className="border hairline p-4">
                    <h3 className="access-no mb-2">{label}</h3>
                    <p className="text-sm text-ink-muted">{comparison.overlaps[key].join(", ") || "None detected across these papers."}</p>
                  </div>
                ))}
              </section>
              <section className="mb-6" aria-labelledby="unique-keywords-heading">
                <h3 id="unique-keywords-heading" className="access-no mb-3">KEYWORDS UNIQUE TO EACH PAPER</h3>
                <div className="space-y-2">{Object.entries(comparison.overlaps.unique_keywords_per_doc).map(([label, terms]) => (
                  <p key={label} className="text-sm text-ink"><span className="font-medium">{label}:</span> <span className="text-ink-muted">{terms.join(", ") || "No unique keywords detected."}</span></p>
                ))}</div>
              </section>
              <section className="mb-6" aria-labelledby="similarity-heading">
                <h3 id="similarity-heading" className="access-no mb-3">PAIRWISE LEXICAL SIMILARITY</h3>
                {comparison.pairwise_similarity.length === 0 ? <p className="text-sm text-ink-muted">No document pairs to show.</p> :
                  <ul className="space-y-2">{comparison.pairwise_similarity.map(pair => (
                    <li key={`${pair.doc_a}-${pair.doc_b}`} className="text-sm text-ink">{pair.doc_a} ↔ {pair.doc_b}: {(pair.lexical_similarity * 100).toFixed(1)}%</li>
                  ))}</ul>}
              </section>
              <section aria-labelledby="highlights-heading">
                <h3 id="highlights-heading" className="access-no mb-3">COMPARISON HIGHLIGHTS</h3>
                {comparison.comparison_highlights.length === 0 ? <p className="text-sm text-ink-muted">No concise heuristic highlights were identified.</p> :
                  <ul className="list-disc pl-5 space-y-2">{comparison.comparison_highlights.map((highlight, index) => <li key={index} className="text-sm text-ink">{highlight}</li>)}</ul>}
              </section>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { DimensionStatus, PaperAnalysis, ReproducibilityReport, researchApi, VerificationStatus } from "@/lib/research-api";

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
  const [activeTab, setActiveTab] = useState<"summary" | "evidence" | "reproducibility">("summary");
  const [reproducibility, setReproducibility] = useState<ReproducibilityReport | null>(null);
  const [reproLoading, setReproLoading] = useState(false);
  const [dimensionFilter, setDimensionFilter] = useState<"all" | DimensionStatus>("all");
  const [expandedDimensions, setExpandedDimensions] = useState<Record<string, boolean>>({});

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

  const claims = analysis?.claim_verification.claims ?? [];
  const visibleClaims = claims.filter(claim => claimFilter === "all" || claim.status === claimFilter);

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
          setFile(event.target.files?.[0] ?? null); setAnalysis(null); setAnswer(null); setReproducibility(null); setError(null);
        }} className="block w-full text-sm text-ink-muted" />
        <button onClick={analyze} disabled={!file || loading} className="mt-4 bg-ink text-bone px-5 py-3 text-sm rounded-sm disabled:opacity-40">
          {loading ? "Analyzing…" : "Analyze PDF"}
        </button>
      </section>

      {error && <div role="alert" className="border border-stamp/40 bg-stamp/5 text-stamp text-sm px-4 py-3 rounded-sm mb-6">{error}</div>}

      {analysis && <>
        <nav className="flex gap-2 mb-5" aria-label="Analysis sections">
          {(["summary", "evidence", "reproducibility"] as const).map(tab => (
            <button
              key={tab}
              type="button"
              aria-current={activeTab === tab ? "page" : undefined}
              onClick={() => setActiveTab(tab)}
              className={`border px-3 py-2 text-sm ${activeTab === tab ? "bg-ink text-bone" : "hairline text-ink"}`}
            >
              {tab === "summary" ? "Summary" : tab === "evidence" ? "Evidence Analysis" : "Reproducibility"}
            </button>
          ))}
        </nav>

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

        {activeTab !== "reproducibility" && <>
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
    </div>
  );
}

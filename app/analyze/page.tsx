"use client";

import { useState } from "react";
import { PaperAnalysis, researchApi } from "@/lib/research-api";

export default function AnalyzePage() {
  const [file, setFile] = useState<File | null>(null);
  const [analysis, setAnalysis] = useState<PaperAnalysis | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<{ answer: string; sources: { text: string; page: number }[]; grounded: boolean } | null>(null);
  const [loading, setLoading] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
          setFile(event.target.files?.[0] ?? null); setAnalysis(null); setAnswer(null); setError(null);
        }} className="block w-full text-sm text-ink-muted" />
        <button onClick={analyze} disabled={!file || loading} className="mt-4 bg-ink text-bone px-5 py-3 text-sm rounded-sm disabled:opacity-40">
          {loading ? "Analyzing…" : "Analyze PDF"}
        </button>
      </section>

      {error && <div role="alert" className="border border-stamp/40 bg-stamp/5 text-stamp text-sm px-4 py-3 rounded-sm mb-6">{error}</div>}

      {analysis && <>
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
    </div>
  );
}

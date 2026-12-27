"""PDF text extraction, section summaries, and traceable research-paper analysis."""
from __future__ import annotations

import io
import re
from collections import Counter
from typing import Any

from .summarization import SummaryConfig, generate_summary
from .text import clean_text, split_sentences, tokens

SECTION_ALIASES = {
    "abstract": ("abstract",),
    "introduction": ("introduction", "1 introduction", "1. introduction"),
    "methodology": ("methodology", "methods", "materials and methods", "proposed method"),
    "results": ("results", "experimental results", "experiments", "evaluation"),
    "discussion": ("discussion",),
    "conclusion": ("conclusion", "conclusions", "concluding remarks"),
    "limitations": ("limitations", "study limitations", "threats to validity"),
    "future_work": ("future work", "future directions", "future scope"),
    "references": ("references", "bibliography"),
}
HEADING_RE = re.compile(r"^\s*(?:(?:\d+(?:\.\d+)*|[IVXLC]+)[.)]?\s+)?([A-Za-z][A-Za-z &/()-]{2,58})\s*:?\s*$")


def _infer_title(metadata_title: str, text: str) -> str:
    if metadata_title and metadata_title.strip().lower() not in {"untitled", "unknown", "none", "document"}:
        return metadata_title.strip()
    for line in text.splitlines()[:12]:
        candidate = line.strip()
        if 8 <= len(candidate) <= 240 and candidate.lower() not in {"abstract", "keywords"}:
            return re.sub(r"\s+", " ", candidate)
    return "Untitled paper"


def _heading_key(line: str) -> str | None:
    match = HEADING_RE.match(line.strip())
    if not match:
        return None
    candidate = re.sub(r"\s+", " ", match.group(1).strip().lower()).rstrip(".:")
    for key, aliases in SECTION_ALIASES.items():
        if candidate in aliases:
            return key
    return None


def extract_pdf_bytes(content: bytes) -> dict[str, Any]:
    if not content:
        raise ValueError("The uploaded PDF is empty.")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Install backend/research-requirements.txt to process PDF files.") from exc
    try:
        reader = PdfReader(io.BytesIO(content), strict=False)
    except Exception as exc:
        raise ValueError("The uploaded file could not be parsed as a PDF.") from exc
    if reader.is_encrypted:
        raise ValueError("Password-protected PDFs are not supported.")
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        page_text = clean_text(page.extract_text() or "")
        if page_text:
            pages.append({"page": index, "text": page_text})
    full_text = clean_text("\n\n".join(p["text"] for p in pages))
    if not full_text:
        raise ValueError("No selectable text was found. The PDF may be scanned; OCR is not enabled.")
    metadata = reader.metadata
    metadata_title = getattr(metadata, "title", None)
    metadata_author = getattr(metadata, "author", None)
    if isinstance(metadata, dict):
        metadata_title = metadata_title or metadata.get("/Title")
        metadata_author = metadata_author or metadata.get("/Author")
    title = _infer_title(str(metadata_title or ""), full_text)
    authors = clean_text(str(metadata_author or ""))
    return {"title": title, "authors": authors, "page_count": len(reader.pages),
            "pages": pages, "extracted_text": full_text}


def detect_sections(pages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    sections: dict[str, dict[str, Any]] = {}
    current = None
    for page in pages:
        for line in page.get("text", "").splitlines():
            detected = _heading_key(line)
            if detected:
                current = detected
                sections.setdefault(current, {"text": "", "pages": []})
                continue
            if current:
                section = sections.setdefault(current, {"text": "", "pages": []})
                section["text"] += ("\n" if section["text"] else "") + line.strip()
                if page.get("page") not in section["pages"]:
                    section["pages"].append(page.get("page"))
    return {key: value for key, value in sections.items() if clean_text(value["text"])}


def _evidence(pages: list[dict[str, Any]], patterns: list[str], limit: int = 8) -> list[dict[str, Any]]:
    compiled = [re.compile(pattern, re.I) for pattern in patterns]
    found = []
    for page in pages:
        for sentence in split_sentences(page.get("text", "")):
            if any(pattern.search(sentence) for pattern in compiled):
                found.append({"text": sentence, "page": page.get("page")})
                if len(found) >= limit:
                    return found
    return found


def analyze_paper(document: dict[str, Any]) -> dict[str, Any]:
    text, pages = document["extracted_text"], document["pages"]
    sections = detect_sections(pages)
    abstract = sections.get("abstract", {}).get("text", "")
    if not abstract:
        match = re.search(r"(?is)\babstract\s*:?\s*(.{100,1800}?)(?:\n\s*(?:1[.)]?\s+)?introduction\b)", text)
        abstract = clean_text(match.group(1)) if match else ""
    section_summaries = {}
    for name, section in sections.items():
        if name == "references":
            continue
        section_summaries[name] = {
            "summary": generate_summary(section["text"], SummaryConfig(max_sentences=3))["summary"],
            "pages": section["pages"],
        }
    executive_source = abstract or text
    executive = generate_summary(executive_source, SummaryConfig(max_sentences=5))["summary"]
    method_text = sections.get("methodology", {}).get("text", "")
    reference_text = sections.get("references", {}).get("text", "")
    references = [line.strip() for line in reference_text.splitlines()
                  if re.search(r"\b(?:19|20)\d{2}\b", line)][:20]
    models = []
    for item in re.findall(r"\b(?:BERT|RoBERTa|BART|T5|FLAN-T5|GPT-2|GPT-3|CNN|LSTM|Transformer)\b", text, re.I):
        if item.lower() not in [x.lower() for x in models]:
            models.append(item)
    datasets = []
    for item in re.findall(r"\b(?:CNN/DailyMail|Gigaword|ImageNet|CIFAR-10|SQuAD|GLUE|MNIST)\b", text, re.I):
        if item.lower() not in [x.lower() for x in datasets]:
            datasets.append(item)
    result = {
        "title": document["title"], "authors": document.get("authors", ""),
        "page_count": document["page_count"], "abstract": abstract,
        "overview": executive, "executive_summary": executive,
        "section_summaries": section_summaries, "sections_detected": list(sections),
        "research_problem_evidence": _evidence(pages, [r"\bresearch problem\b", r"\bwe address\b", r"\bthis paper proposes\b"], 5),
        "research_objectives_evidence": _evidence(pages, [r"\bour objective\b", r"\bour goal\b", r"\bwe aim to\b"], 5),
        "methodology_summary": generate_summary(method_text, SummaryConfig(max_sentences=4))["summary"] if method_text else "Methodology section not confidently detected.",
        "models_and_datasets_mentions": models + datasets,
        "main_findings_evidence": _evidence(pages, [r"\bour results show\b", r"\bwe find that\b", r"\bresults indicate\b", r"\bwe demonstrate\b"], 8),
        "author_stated_limitations": _evidence(pages, [r"\blimitations?\b", r"\bthreats to validity\b", r"\blimited by\b", r"\bremains a challenge\b"], 8),
        "author_stated_future_work": _evidence(pages, [r"\bfuture work\b", r"\bfuture directions\b", r"\bfurther work\b", r"\bin future\b"], 8),
        "keywords": [word for word, _ in Counter(tokens(abstract or text)).most_common(12)],
        "important_references": references,
        "technical_assessment": {"strengths": [], "weaknesses": [],
            "note": "No unsupported technical strengths or weaknesses are asserted automatically."},
        "interpretation_label": "Machine-generated summaries and evidence; verify against the cited PDF pages.",
        "extracted_text": text, "pages": pages,
    }
    return result


def identify_research_gaps(analysis: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    stated = []
    for item in analysis.get("author_stated_limitations", []):
        stated.append({"type": "author-stated limitation", "description": item["text"],
                       "evidence": item["text"], "page": item["page"],
                       "confidence": "direct text evidence"})
    for item in analysis.get("author_stated_future_work", []):
        stated.append({"type": "author-stated future work", "description": item["text"],
                       "evidence": item["text"], "page": item["page"],
                       "confidence": "direct text evidence"})
    evidence_pool = analysis.get("author_stated_limitations", []) or analysis.get("research_problem_evidence", [])
    suggestions = []
    for evidence in evidence_pool[:3]:
        suggestions.append({
            "description": "Test whether the stated constraint changes across an additional dataset, domain, or evaluation setting.",
            "evidence": evidence["text"], "page": evidence["page"],
            "why_it_matters": "A controlled replication can test the scope and generalizability of the stated limitation.",
            "possible_direction": "Design a controlled follow-up experiment and report data, split, baseline, and metric details.",
            "confidence": "Low — hypothesis for researcher review, not a proven research gap.",
        })
    return {"author_stated_gaps": stated, "ai_suggested_opportunities": suggestions}

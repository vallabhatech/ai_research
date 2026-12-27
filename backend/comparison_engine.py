"""Deterministic multi-document comparison built on existing paper analyzers."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any
from uuid import uuid4

from backend.keywords_citations import extract_citations, extract_keywords
from backend.reproducibility_engine import analyze_reproducibility
from backend.research_gap_engine import analyze_research_gaps
from clone.src.claim_verification import analyze_claims
from clone.src.text import tokens

COMPARISON_NOTE = (
    "Heuristic comparison based solely on extracted text from the uploaded PDFs; lexical similarity "
    "does not imply semantic equivalence or superior scientific quality."
)
_ARTIFACT_KEYS = {
    "datasets": "datasets",
    "metrics": "metrics",
    "frameworks": "frameworks",
    "hardware": "hardware",
    "repositories": "repositories",
}


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _lexical_vector(text: str) -> Counter[str]:
    return Counter(tokens(text))


def cosine_lexical_similarity(text_a: str, text_b: str) -> float:
    """Cosine similarity over local unigram counts; this is lexical overlap only."""
    vector_a = _lexical_vector(text_a)
    vector_b = _lexical_vector(text_b)
    if not vector_a or not vector_b:
        return 0.0
    dot = sum(count * vector_b.get(term, 0) for term, count in vector_a.items())
    norm_a = math.sqrt(sum(count * count for count in vector_a.values()))
    norm_b = math.sqrt(sum(count * count for count in vector_b.values()))
    return round(dot / (norm_a * norm_b), 4) if norm_a and norm_b else 0.0


def _artifact_values(artifacts: dict[str, Any], category: str) -> list[str]:
    values = []
    for item in artifacts.get(category, []):
        value = item.get("value") if isinstance(item, dict) else None
        if isinstance(value, str) and value and value not in values:
            values.append(value)
    return values


def _analyze_document(document: dict[str, Any], index: int) -> dict[str, Any]:
    pages = document.get("pages", [])
    text = str(document.get("extracted_text", ""))
    if not text:
        text = "\n".join(str(page.get("text", "")) for page in pages if isinstance(page, dict))
    filename = str(document.get("filename") or f"paper_{index}.pdf")
    enriched = dict(document)
    enriched["filename"] = filename
    keyword_items = extract_keywords(pages)
    citation_report = extract_citations(pages)
    evidence_report = analyze_claims(pages, document_id=f"doc_{index:03d}")
    reproducibility_report = analyze_reproducibility(enriched)
    gap_report = analyze_research_gaps(enriched, evidence_report, reproducibility_report)
    evidence_summary = evidence_report["verification_summary"]
    artifacts = reproducibility_report["artifacts"]

    return {
        "document_id": f"doc_{index:03d}",
        "filename": filename,
        "title": document.get("title"),
        "page_count": document.get("page_count", len(pages)),
        "word_count": len(re.findall(r"\b[\w'-]+\b", text, re.UNICODE)),
        "keywords": keyword_items,
        "citations": {
            "in_text_count": citation_report["in_text_count"],
            "parsed_reference_count": citation_report["parsed_reference_count"],
            "top_cited_markers": citation_report["top_cited_markers"],
        },
        "evidence_summary": {
            status: evidence_summary.get(status, 0)
            for status in ("supported", "partially_supported", "contradicted", "insufficient_evidence")
        },
        "reproducibility": {
            "score": reproducibility_report["reproducibility_score"],
            "readiness_band": reproducibility_report["readiness_band"],
            **{category: _artifact_values(artifacts, category) for category in _ARTIFACT_KEYS},
        },
        "gaps_summary": {
            key: gap_report["summary_counts"][key]
            for key in ("contributions", "limitations", "future_work", "research_gaps", "high_priority_gaps")
        },
        "_text": text,
    }


def _display_labels(documents: list[dict[str, Any]]) -> list[str]:
    counts = Counter(document["filename"] for document in documents)
    seen: Counter[str] = Counter()
    labels = []
    for document in documents:
        filename = document["filename"]
        seen[filename] += 1
        labels.append(f"{filename} ({seen[filename]})" if counts[filename] > 1 else filename)
    return labels


def _shared_values(documents: list[dict[str, Any]], field: str) -> list[str]:
    values_by_doc = [
        {_normalized(item["term"] if field == "keywords" else item) for item in (
            document["keywords"] if field == "keywords" else document["reproducibility"][field]
        )}
        for document in documents
    ]
    counts = Counter(value for values in values_by_doc for value in values)
    shared = {value for value, count in counts.items() if count >= 2}
    display = {}
    for document in documents:
        values = (
            [item["term"] for item in document["keywords"]]
            if field == "keywords"
            else document["reproducibility"][field]
        )
        for value in values:
            display.setdefault(_normalized(value), value)
    return sorted((display[value] for value in shared), key=str.casefold)


def _unique_keywords(documents: list[dict[str, Any]], labels: list[str]) -> dict[str, list[str]]:
    keyword_sets = [
        {_normalized(item["term"]) for item in document["keywords"]}
        for document in documents
    ]
    result = {}
    for index, document in enumerate(documents):
        other_terms = set().union(*(terms for other_index, terms in enumerate(keyword_sets) if other_index != index))
        unique = [
            item["term"] for item in document["keywords"]
            if _normalized(item["term"]) not in other_terms
        ]
        result[labels[index]] = unique
    return result


def _comparison_highlights(documents: list[dict[str, Any]], labels: list[str]) -> list[str]:
    highlights = []
    for left_index, left in enumerate(documents):
        for right_index in range(left_index + 1, len(documents)):
            right = documents[right_index]
            left_score = left["reproducibility"]["score"]
            right_score = right["reproducibility"]["score"]
            if left_score != right_score:
                higher_index, lower_index = (
                    (left_index, right_index) if left_score > right_score else (right_index, left_index)
                )
                higher_score = documents[higher_index]["reproducibility"]["score"]
                lower_score = documents[lower_index]["reproducibility"]["score"]
                highlights.append(
                    f"{labels[higher_index]} has a higher heuristic reproducibility score "
                    f"({higher_score:.1f}) than {labels[lower_index]} ({lower_score:.1f})."
                )
            for category, label in (("datasets", "evaluate on"), ("metrics", "report")):
                left_values = {_normalized(value): value for value in left["reproducibility"][category]}
                right_values = {_normalized(value): value for value in right["reproducibility"][category]}
                shared_keys = sorted(set(left_values) & set(right_values))
                if shared_keys:
                    shared = ", ".join(left_values[key] for key in shared_keys)
                    verb = f"Both papers {label}" if category == "datasets" else "Both papers report"
                    highlights.append(f"{labels[left_index]} and {labels[right_index]} {verb} {shared}.")
    return list(dict.fromkeys(highlights))


def compare_documents(documents: list[dict[str, Any]]) -> dict[str, Any]:
    if not 2 <= len(documents) <= 4:
        raise ValueError("Compare between 2 and 4 PDF documents.")
    analyzed = [_analyze_document(document, index) for index, document in enumerate(documents, start=1)]
    labels = _display_labels(analyzed)
    overlaps = {
        "shared_keywords": _shared_values(analyzed, "keywords"),
        "shared_datasets": _shared_values(analyzed, "datasets"),
        "shared_metrics": _shared_values(analyzed, "metrics"),
        "shared_frameworks": _shared_values(analyzed, "frameworks"),
        "unique_keywords_per_doc": _unique_keywords(analyzed, labels),
    }
    pairwise = []
    for left_index, left in enumerate(analyzed):
        for right_index in range(left_index + 1, len(analyzed)):
            right = analyzed[right_index]
            pairwise.append({
                "doc_a": labels[left_index],
                "doc_b": labels[right_index],
                "lexical_similarity": cosine_lexical_similarity(left["_text"], right["_text"]),
            })
    public_documents = [{key: value for key, value in document.items() if key != "_text"} for document in analyzed]
    return {
        "comparison_id": str(uuid4()),
        "document_count": len(public_documents),
        "comparison_note": COMPARISON_NOTE,
        "documents": public_documents,
        "overlaps": overlaps,
        "pairwise_similarity": pairwise,
        "comparison_highlights": _comparison_highlights(analyzed, labels),
    }

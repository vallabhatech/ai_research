"""Lightweight, traceable claim extraction and evidence verification."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Literal
from uuid import uuid4

from .pdf_analysis import _heading_key, detect_sections
from .text import split_sentences, tokens

VerificationStatus = Literal[
    "supported",
    "partially_supported",
    "contradicted",
    "insufficient_evidence",
]

MAX_CLAIMS = 40
MAX_EVIDENCE_PER_CLAIM = 3
CONFIDENCE_NOTE = "Heuristic evidence-ranking score; not a probability that the claim is true."

_CLAIM_PATTERNS = (
    ("limitation", re.compile(
        r"\b(?:limitations?|limited by|remains? a challenge|cannot|unable to|fails? to|"
        r"does not|do not|did not|is not sufficient)\b",
        re.I,
    )),
    ("hypothesis", re.compile(
        r"\b(?:we hypothesi[sz]e|our hypothesis|we expect|we predict|we conjecture)\b",
        re.I,
    )),
    ("experimental_result", re.compile(
        r"\b(?:results? (?:show|indicate|demonstrate|suggest|confirm)|"
        r"we (?:find|found|show|demonstrate|observe|observed)|"
        r"achiev(?:e|es|ed|ing)|outperform(?:s|ed)?|improv(?:e|es|ed|ing)|"
        r"increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|"
        r"higher|lower|accuracy|precision|recall|f1|rouge|bleu|"
        r"statistically significant|significantly)\b",
        re.I,
    )),
    ("methodology", re.compile(
        r"\b(?:we (?:propose|present|introduce|develop)|"
        r"this paper (?:proposes|presents|introduces)|"
        r"our (?:method|model|approach|framework|system) (?:uses|combines|consists))\b",
        re.I,
    )),
    ("conclusion", re.compile(
        r"\b(?:we conclude|in conclusion|our findings|these results demonstrate|"
        r"this study demonstrates|the study shows)\b",
        re.I,
    )),
)
_NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)?%?")
_NEGATION_RE = re.compile(
    r"\b(?:not|no|never|without|cannot|can't|couldn't|unable|failed|fails|failure)\b",
    re.I,
)
_SUPPORT_CUE_RE = re.compile(
    r"\b(?:show(?:s|ed)?|indicat(?:e|es|ed)|demonstrat(?:e|es|ed)|"
    r"report(?:s|ed)?|confirm(?:s|ed)?|observ(?:e|es|ed)|"
    r"achiev(?:e|es|ed)|outperform(?:s|ed)?|improv(?:e|es|ed|ing)|"
    r"increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|"
    r"higher|lower|found|findings?)\b",
    re.I,
)
_COMPARISON_CONTEXT_RE = re.compile(
    r"\b(?:baseline|previous(?:ly)?|compared? (?:with|to)|versus|vs\.?)\b",
    re.I,
)
_CAPTION_RE = re.compile(r"^\s*(?:fig(?:ure)?|table)\s*\.?\s*\d+\b", re.I)
_REFERENCE_ENTRY_RE = re.compile(r"^\s*(?:\[\d+\]|\d{1,3}[.)])\s+")
_METRIC_TERMS = frozenset(
    {"accuracy", "precision", "recall", "f1", "rouge", "bleu", "auc", "score", "error", "latency"}
)
_STATUS_KEYS = (
    "supported",
    "partially_supported",
    "contradicted",
    "insufficient_evidence",
)
_SECTION_LABELS = {
    "abstract": "Abstract",
    "introduction": "Introduction",
    "methodology": "Methodology",
    "results": "Results",
    "discussion": "Discussion",
    "conclusion": "Conclusion",
    "limitations": "Limitations",
    "future_work": "Future Work",
    "references": "References",
}


def _normalized_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _source_sentences(text: str) -> list[str]:
    """Use the shared sentence splitter while returning the original page substrings."""
    sentence_input = "\n".join(
        line for line in text.splitlines()
        if not _heading_key(line)
    )
    result = []
    cursor = 0
    for sentence in split_sentences(sentence_input):
        words = sentence.split()
        if not words:
            continue
        pattern = re.compile(r"\s+".join(re.escape(word) for word in words), re.I)
        match = pattern.search(text, cursor)
        if match is None:
            continue
        original = match.group(0).strip()
        result.append(original)
        cursor = match.end()
    return result


def _section_context(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sections = detect_sections(pages)
    return [
        {
            "key": key,
            "label": _SECTION_LABELS.get(key, key.replace("_", " ").title()),
            "text": _normalized_text(section["text"]),
            "pages": set(section.get("pages", [])),
        }
        for key, section in sections.items()
    ]


def _section_for_text(
    text: str,
    page_number: int | None,
    sections: list[dict[str, Any]],
) -> str | None:
    normalized = _normalized_text(text)
    matching = [section for section in sections if normalized and normalized in section["text"]]
    if len(matching) == 1:
        return matching[0]["key"]
    page_matches = [
        section for section in sections
        if page_number is not None and page_number in section["pages"]
    ]
    if len(page_matches) == 1:
        return page_matches[0]["key"]
    return None


def _claim_type(text: str) -> str | None:
    for claim_type, pattern in _CLAIM_PATTERNS:
        if pattern.search(text):
            return claim_type
    return None


def extract_claims(
    pages: list[dict[str, Any]],
    max_claims: int = MAX_CLAIMS,
) -> list[dict[str, Any]]:
    """Extract a bounded set of assertion-bearing research sentences."""
    if not pages or max_claims <= 0:
        return []

    sections = _section_context(pages)
    claims = []
    seen = set()
    for page in pages:
        page_number = page.get("page")
        if not isinstance(page_number, int) or isinstance(page_number, bool):
            page_number = None
        page_text = page.get("text")
        if not isinstance(page_text, str) or not page_text.strip():
            continue

        for sentence in _source_sentences(page_text):
            section = _section_for_text(sentence, page_number, sections)
            if section == "references" or _CAPTION_RE.match(sentence) or _REFERENCE_ENTRY_RE.match(sentence):
                continue
            claim_type = _claim_type(sentence)
            if claim_type is None or len(tokens(sentence)) < 5:
                continue

            normalized = _normalized_text(sentence)
            if normalized in seen:
                continue
            seen.add(normalized)
            has_quantitative_detail = bool(_NUMBER_RE.search(sentence))
            importance = (
                "high"
                if has_quantitative_detail or claim_type == "experimental_result"
                else "medium"
            )
            claims.append({
                "claim_id": f"claim_{len(claims) + 1:03d}",
                "text": sentence,
                "claim_type": claim_type,
                "source_section": _SECTION_LABELS.get(section) if section else None,
                "source_page": page_number,
                "importance": importance,
            })
            if len(claims) >= max_claims:
                return claims
    return claims


def _build_passages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sections = _section_context(pages)
    passages = []
    seen = set()
    for page in pages:
        page_number = page.get("page")
        if not isinstance(page_number, int) or isinstance(page_number, bool):
            page_number = None
        page_text = page.get("text")
        if not isinstance(page_text, str) or not page_text.strip():
            continue
        for sentence in _source_sentences(page_text):
            section = _section_for_text(sentence, page_number, sections)
            if section == "references" or _REFERENCE_ENTRY_RE.match(sentence):
                continue
            normalized = _normalized_text(sentence)
            if normalized in seen:
                continue
            seen.add(normalized)
            passage_terms = set(tokens(sentence))
            if not passage_terms:
                continue
            passages.append({
                "text": sentence,
                "page": page_number,
                "section": _SECTION_LABELS.get(section) if section else None,
                "terms": passage_terms,
            })
    return passages


def _rank_passages(
    claim: dict[str, Any],
    passages: list[dict[str, Any]],
    document_frequency: Counter,
    top_k: int,
) -> list[dict[str, Any]]:
    query_terms = set(tokens(claim.get("text", "")))
    if not query_terms or top_k <= 0:
        return []

    total_passages = max(1, len(passages))
    idf = {
        term: math.log((total_passages + 1) / (document_frequency[term] + 1)) + 1
        for term in query_terms
    }
    query_weight = sum(weight * weight for weight in idf.values())
    source_page = claim.get("source_page")
    normalized_claim = _normalized_text(claim.get("text", ""))
    ranked = []
    for position, passage in enumerate(passages):
        if (
            passage["page"] == source_page
            and _normalized_text(passage["text"]) == normalized_claim
        ):
            continue
        overlap = query_terms & passage["terms"]
        if len(overlap) < 2:
            continue

        weighted_overlap = sum(idf[term] for term in overlap)
        weighted_coverage = weighted_overlap / sum(idf.values())
        passage_weight = sum(
            (math.log((total_passages + 1) / (document_frequency[term] + 1)) + 1) ** 2
            for term in passage["terms"]
        )
        cosine = (
            sum(idf[term] ** 2 for term in overlap)
            / math.sqrt(query_weight * passage_weight)
            if passage_weight and query_weight
            else 0.0
        )
        score = 0.75 * weighted_coverage + 0.25 * cosine
        if score < 0.12:
            continue
        ranked.append((score, position, passage))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    claim_id = claim.get("claim_id", "")
    return [
        {
            "evidence_id": f"evidence_{rank:03d}",
            "claim_id": claim_id,
            "text": passage["text"],
            "page": passage["page"],
            "section": passage["section"],
            "relevance_score": round(score, 4),
        }
        for rank, (score, _, passage) in enumerate(ranked[:top_k], start=1)
    ]


def retrieve_evidence(
    claim: dict[str, Any],
    pages: list[dict[str, Any]],
    top_k: int = MAX_EVIDENCE_PER_CLAIM,
) -> list[dict[str, Any]]:
    """Rank same-document passages; relevance is lexical ranking, not truth probability."""
    passages = _build_passages(pages)
    document_frequency = Counter(
        term for passage in passages for term in passage["terms"]
    )
    return _rank_passages(claim, passages, document_frequency, min(max(top_k, 0), 10))


def _normalized_tokens(text: str) -> set[str]:
    normalized = set()
    for term in tokens(text):
        if term.endswith("ies") and len(term) > 4:
            term = term[:-3] + "y"
        elif term.endswith("ing") and len(term) > 5:
            term = term[:-3]
            if term.endswith("v"):
                term += "e"
        elif term.endswith("ed") and len(term) > 4:
            term = term[:-2]
            if term.endswith("v"):
                term += "e"
        elif term.endswith("s") and len(term) > 4:
            term = term[:-1]
        normalized.add(term)
    return normalized


def _is_direct_contradiction(claim_text: str, evidence_text: str) -> bool:
    claim_terms = _normalized_tokens(claim_text)
    evidence_terms = _normalized_tokens(evidence_text)
    overlap = claim_terms & evidence_terms
    coverage = len(overlap) / max(1, len(claim_terms))
    if coverage < 0.5 or len(overlap) < 3:
        return False

    claim_is_negative = bool(_NEGATION_RE.search(claim_text))
    evidence_is_negative = bool(_NEGATION_RE.search(evidence_text))
    if claim_is_negative != evidence_is_negative:
        predicates = {
            "improve", "increase", "decrease", "achieve", "outperform",
            "support", "reduce", "fail", "effective",
        }
        if overlap & predicates:
            return True

    if (
        not _COMPARISON_CONTEXT_RE.search(claim_text)
        and not _COMPARISON_CONTEXT_RE.search(evidence_text)
        and claim_terms & _METRIC_TERMS
        and evidence_terms & _METRIC_TERMS
    ):
        claim_numbers = set(_NUMBER_RE.findall(claim_text))
        evidence_numbers = set(_NUMBER_RE.findall(evidence_text))
        if claim_numbers and evidence_numbers and claim_numbers.isdisjoint(evidence_numbers):
            return True
    return False


def verify_claim(claim: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply conservative textual rules and return an explanation for the status."""
    claim_text = claim.get("text", "")
    claim_terms = _normalized_tokens(claim_text)
    ranked = sorted(
        evidence,
        key=lambda item: item.get("relevance_score", 0.0),
        reverse=True,
    )
    confidence = max(
        (float(item.get("relevance_score", 0.0)) for item in ranked),
        default=0.0,
    )
    if not ranked:
        return {
            "status": "insufficient_evidence",
            "explanation": (
                "No sufficiently relevant passage was found in the extracted document. "
                "Missing evidence does not mean the claim is false."
            ),
            "evidence_ids": [],
            "confidence": 0.0,
            "confidence_note": CONFIDENCE_NOTE,
        }

    for item in ranked:
        if _is_direct_contradiction(claim_text, item["text"]):
            return {
                "status": "contradicted",
                "explanation": (
                    "A highly overlapping passage states an opposite polarity or a conflicting "
                    "value for the same metric. This is a heuristic textual conflict, not a "
                    "determination of scientific truth."
                ),
                "evidence_ids": [entry["evidence_id"] for entry in ranked],
                "confidence": round(confidence, 4),
                "confidence_note": CONFIDENCE_NOTE,
            }

    support_passages = []
    partial_passages = []
    for item in ranked:
        evidence_text = item["text"]
        evidence_terms = _normalized_tokens(evidence_text)
        overlap = claim_terms & evidence_terms
        coverage = len(overlap) / max(1, len(claim_terms))
        if not _SUPPORT_CUE_RE.search(evidence_text) or not overlap:
            continue
        claim_numbers = set(_NUMBER_RE.findall(claim_text))
        evidence_numbers = set(_NUMBER_RE.findall(evidence_text))
        numbers_match = not claim_numbers or claim_numbers.issubset(evidence_numbers)
        if coverage >= 0.65 and numbers_match:
            support_passages.append(item)
        elif coverage >= 0.25:
            partial_passages.append(item)

    if support_passages:
        status: VerificationStatus = "supported"
        explanation = (
            "A separate passage explicitly reports a matching outcome and covers the claim's "
            "key terms and quantitative details. This remains a heuristic textual assessment."
        )
    elif partial_passages:
        status = "partially_supported"
        explanation = (
            "A passage explicitly supports part of the claim's context or outcome, but does not "
            "establish all of its key details. Unmatched details remain unverified."
        )
    else:
        status = "insufficient_evidence"
        explanation = (
            "Retrieved passages share some terminology but do not directly establish the claim. "
            "Similarity alone is not support, and missing evidence does not mean the claim is false."
        )

    return {
        "status": status,
        "explanation": explanation,
        "evidence_ids": [entry["evidence_id"] for entry in ranked],
        "confidence": round(confidence, 4),
        "confidence_note": CONFIDENCE_NOTE,
    }


def analyze_claims(pages: list[dict[str, Any]], document_id: str | None = None) -> dict[str, Any]:
    """Extract, rank and conservatively classify claims from one parsed document."""
    claims = extract_claims(pages)
    passages = _build_passages(pages)
    document_frequency = Counter(term for passage in passages for term in passage["terms"])
    verification_counts = {status: 0 for status in _STATUS_KEYS}

    evidence_counter = 0
    for claim in claims:
        evidence = _rank_passages(
            claim,
            passages,
            document_frequency,
            MAX_EVIDENCE_PER_CLAIM,
        )
        for item in evidence:
            evidence_counter += 1
            item["evidence_id"] = f"evidence_{evidence_counter:03d}"
        verification = verify_claim(claim, evidence)
        claim.update(verification)
        claim["evidence"] = evidence
        verification_counts[claim["status"]] += 1

    return {
        "document_id": document_id or uuid4().hex,
        "total_claims": len(claims),
        "claim_limit": MAX_CLAIMS,
        "claim_limit_reached": len(claims) >= MAX_CLAIMS,
        "verification_summary": verification_counts,
        "claims": claims,
        "method_note": (
            "Rule-based lexical retrieval and conservative textual cues; relevance and confidence "
            "scores are not probabilities or proof. At most 40 claims are extracted. "
            "Review each quoted passage in the original PDF."
        ),
    }

"""Deterministic, source-traceable research gap and contribution extraction."""

from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from clone.src.pdf_analysis import _heading_key

GAP_NOTE = (
    "Heuristic extraction based solely on the uploaded PDF text. Candidate research gaps are "
    "NOT verified against external literature for global novelty."
)

_CONTRIBUTION_CUES = re.compile(
    r"\b(?:we propose|we introduce|we present|we develop|our main contributions?|"
    r"our contributions? (?:are|include)|to the best of our knowledge|first to|"
    r"novel (?:method|approach|framework|model|dataset|benchmark|system)|"
    r"we make the following contributions?|outperforms? existing)\b",
    re.I,
)
_LIMITATION_CUES = re.compile(
    r"\b(?:limitations?|drawbacks?|fail(?:s|ed)? to|does not generalize|do not generalize|"
    r"struggles? with|restricted to|only evaluated on|assumptions?|bottlenecks?|"
    r"computational overhead|bias(?:es)?|edge cases?|cannot|unable to|"
    r"limited to|remains a challenge|not evaluated|lack of)\b",
    re.I,
)
_FUTURE_CUES = re.compile(
    r"\b(?:future work|in the future|we plan to|we intend to|remains? an open question|"
    r"left for future|promising direction|would be interesting to|"
    r"could be extended to|future directions?|further work|we leave .* for future)\b",
    re.I,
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
_CONTRIBUTION_SECTIONS = {"abstract", "introduction", "conclusion"}
_LIMITATION_SECTIONS = {"limitations", "discussion", "conclusion"}
_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _split_source_sentences(text: str) -> list[str]:
    """Split at sentence boundaries while retaining the original passage text."""
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text)
        if sentence.strip()
    ]


def _source_sentences(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sentences: list[dict[str, Any]] = []
    current_section: str | None = None
    for page in pages:
        page_number = page.get("page")
        if not isinstance(page_number, int) or isinstance(page_number, bool):
            page_number = None
        text = page.get("text")
        if not isinstance(text, str) or not text:
            continue
        block: list[str] = []

        def flush() -> None:
            if not block:
                return
            for sentence in _split_source_sentences("\n".join(block)):
                sentences.append({
                    "text": sentence,
                    "page": page_number,
                    "section_key": current_section,
                    "section": _SECTION_LABELS.get(
                        current_section,
                        current_section.replace("_", " ").title() if current_section else None,
                    ),
                })
            block.clear()

        for line in text.splitlines():
            section = _heading_key(line)
            if section:
                flush()
                current_section = section
                continue
            if current_section == "references":
                continue
            if line.strip():
                block.append(line.strip())
        flush()
    return sentences


def _dedupe(items: list[dict[str, Any]], field: str = "text") -> list[dict[str, Any]]:
    found = set()
    result = []
    for item in items:
        key = _normalized(item[field])
        if key and key not in found:
            found.add(key)
            result.append(item)
    return result


def _contribution_type(text: str) -> str:
    value = text.casefold()
    if re.search(r"\b(?:dataset|corpus)\b", value):
        return "dataset"
    if re.search(r"\bbenchmark\b", value):
        return "benchmark"
    if re.search(r"\b(?:theorem|theory|theoretical|proof)\b", value):
        return "theory"
    if re.search(r"\b(?:system|toolkit|platform|pipeline)\b", value):
        return "system"
    if re.search(r"\b(?:outperform|achiev|show(?:s|ed)?|demonstrat|empirical|experiment|result)\w*", value):
        return "empirical_finding"
    if re.search(r"\b(?:method|approach|framework|model|algorithm|architecture)\b", value):
        return "method"
    return "other"


def _extract_contributions(sentences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for sentence in sentences:
        if sentence["section_key"] not in _CONTRIBUTION_SECTIONS and sentence["section_key"] is not None:
            continue
        if not _CONTRIBUTION_CUES.search(sentence["text"]):
            continue
        found.append({
            "text": sentence["text"],
            "contribution_type": _contribution_type(sentence["text"]),
            "importance": "high" if re.search(
                r"\b(?:main contribution|first to|to the best of our knowledge|novel|our main contributions?)\b",
                sentence["text"], re.I,
            ) else "medium",
            "page": sentence["page"],
            "section": sentence["section"],
        })
    items = _dedupe(found)
    for index, item in enumerate(items, start=1):
        item["contribution_id"] = f"contrib_{index:03d}"
    return items[:50]


def _limitation_category(text: str) -> str:
    value = text.casefold()
    if re.search(r"\b(?:does not generalize|do not generalize|generalizab|out.of.domain|cross.domain)\b", value):
        return "generalizability"
    if re.search(r"\b(?:dataset|data|corpus|sample|annotation|bias|demographic|ethical)\b", value):
        return "data" if not re.search(r"\b(?:bias|ethical|demographic)\b", value) else "ethical_bias"
    if re.search(r"\b(?:compute|computational|GPU|memory|runtime|overhead|bottleneck)\b", value, re.I):
        return "compute"
    if re.search(r"\b(?:method|methodology|assumption|evaluation|measure|experiment|protocol)\b", value):
        return "methodology"
    if re.search(r"\b(?:only|restricted|limited|scope|domain|population|setting)\b", value):
        return "scope"
    return "other"


def _extract_limitations(sentences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for sentence in sentences:
        if sentence["section_key"] not in _LIMITATION_SECTIONS and not _LIMITATION_CUES.search(sentence["text"]):
            continue
        if not _LIMITATION_CUES.search(sentence["text"]):
            continue
        found.append({
            "text": sentence["text"],
            "category": _limitation_category(sentence["text"]),
            "page": sentence["page"],
            "section": sentence["section"],
        })
    items = _dedupe(found)
    for index, item in enumerate(items, start=1):
        item["limitation_id"] = f"lim_{index:03d}"
    return items[:50]


def _extract_future_work(sentences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for sentence in sentences:
        if _FUTURE_CUES.search(sentence["text"]):
            found.append({
                "text": sentence["text"],
                "page": sentence["page"],
                "section": sentence["section"],
            })
    items = _dedupe(found)
    for index, item in enumerate(items, start=1):
        item["future_id"] = f"fut_{index:03d}"
    return items[:50]


def _priority(category: str, text: str, source_type: str) -> str:
    if category in {"generalizability", "data", "compute"} or re.search(
        r"\b(?:primary|main|major|critical|validity|does not generalize|only evaluated on|"
        r"no public code|missing dataset splits|missing hyperparameters|missing random seed)\b",
        text, re.I,
    ):
        return "high"
    if source_type == "author_stated" and re.search(
        r"\b(?:future work|would be interesting|could be extended|promising direction)\b",
        text, re.I,
    ):
        return "low"
    return "medium"


def _direction(category: str, text: str, source_type: str) -> str:
    if category == "generalizability":
        return "Evaluate the approach on additional domains or populations to assess how well the findings generalize."
    if category == "data":
        return "Test the approach with broader or independently collected data and report data provenance and sampling details."
    if category == "compute":
        return "Measure resource use under a clearly specified environment and explore less resource-intensive alternatives."
    if category == "methodology":
        return "Run a controlled follow-up study that tests the stated methodological assumption or evaluation constraint."
    if source_type == "reproducibility_gap":
        return f"Report and validate the missing experimental details: {text}."
    if source_type == "evidence_gap":
        return "Add direct evidence or a targeted experiment to substantiate the partially supported or unverified claim."
    if re.search(r"\b(?:future|extend|interesting|promising|plan to)\b", text, re.I):
        return "Design a follow-up study addressing this author-identified direction, with outcomes and scope defined in advance."
    return "Investigate the stated limitation with a focused experiment and report its scope and outcomes."


def _make_gap(title: str, description: str, source_type: str, category: str,
              text: str, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "title": title,
        "description": description,
        "source_type": source_type,
        "priority": _priority(category, text, source_type),
        "suggested_direction": _direction(category, text, source_type),
        "evidence": evidence,
    }


def _synthesize_gaps(
    limitations: list[dict[str, Any]],
    future_work: list[dict[str, Any]],
    evidence_report: dict[str, Any] | None,
    reproducibility_report: dict[str, Any] | None,
    source_sentences: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    gaps = []
    for item in limitations:
        label = item["category"].replace("_", " ")
        gaps.append(_make_gap(
            f"{label.title()} limitation",
            f"The authors report a {label} limitation: {item['text']}",
            "author_stated",
            item["category"],
            item["text"],
            [{"text": item["text"], "page": item["page"], "section": item["section"]}],
        ))
    for item in future_work:
        if any(_normalized(item["text"]) == _normalized(existing["text"]) for existing in limitations):
            continue
        gaps.append(_make_gap(
            "Author-identified future direction",
            f"The paper identifies this direction as future work: {item['text']}",
            "author_stated",
            "other",
            item["text"],
            [{"text": item["text"], "page": item["page"], "section": item["section"]}],
        ))

    if isinstance(evidence_report, dict):
        for claim in evidence_report.get("claims", []):
            if not isinstance(claim, dict) or claim.get("status") not in {"insufficient_evidence", "partially_supported"}:
                continue
            evidence = []
            claim_evidence = claim.get("evidence", [])
            for item in claim_evidence if isinstance(claim_evidence, list) else []:
                text = item.get("text") if isinstance(item, dict) else None
                if isinstance(text, str) and any(
                    _normalized(text) in _normalized(sentence["text"])
                    or _normalized(sentence["text"]) in _normalized(text)
                    for sentence in source_sentences
                ):
                    page = item.get("page")
                    evidence.append({"text": text, "page": page if isinstance(page, int) else None,
                                     "section": item.get("section")})
            if not evidence:
                claim_text = claim.get("text")
                if isinstance(claim_text, str):
                    match = next((sentence for sentence in source_sentences
                                  if _normalized(claim_text) in _normalized(sentence["text"])
                                  or _normalized(sentence["text"]) in _normalized(claim_text)), None)
                    if match:
                        evidence.append({"text": match["text"], "page": match["page"], "section": match["section"]})
            if evidence:
                gaps.append(_make_gap(
                    "Claim needs stronger evidence",
                    f"Part 1 marked this claim {claim['status']}: {claim.get('text', evidence[0]['text'])}",
                    "evidence_gap", "methodology", evidence[0]["text"], evidence,
                ))

    if isinstance(reproducibility_report, dict):
        critical_dimensions = {
            "code_availability": ("Code availability", "compute"),
            "dataset_availability": ("Dataset access and splits", "data"),
            "hyperparameters": ("Hyperparameter reporting", "methodology"),
            "randomness_and_controls": ("Randomness and experimental controls", "methodology"),
        }
        for dimension in reproducibility_report.get("dimensions", []):
            if not isinstance(dimension, dict) or dimension.get("status") != "missing":
                continue
            name = dimension.get("dimension")
            if name not in critical_dimensions:
                continue
            title, category = critical_dimensions[name]
            details = dimension.get("missing_items") or [dimension.get("summary", "details not reported")]
            detail_text = ", ".join(str(item) for item in details)
            quoted_evidence = []
            for item in dimension.get("evidence", []):
                if isinstance(item, dict) and isinstance(item.get("text"), str) and any(
                    _normalized(item["text"]) in _normalized(sentence["text"])
                    or _normalized(sentence["text"]) in _normalized(item["text"])
                    for sentence in source_sentences
                ):
                    page = item.get("page")
                    quoted_evidence.append({
                        "text": item["text"],
                        "page": page if isinstance(page, int) else None,
                        "section": item.get("section"),
                    })
            gaps.append(_make_gap(
                title,
                f"Part 2 marked this dimension missing: {detail_text}.",
                "reproducibility_gap", category, f"missing {detail_text}", quoted_evidence,
            ))

    gaps = _dedupe(gaps, field="description")
    gaps.sort(key=lambda gap: _PRIORITY_ORDER[gap["priority"]])
    for index, gap in enumerate(gaps[:100], start=1):
        gap["gap_id"] = f"gap_{index:03d}"
    return gaps[:100]


def analyze_research_gaps(
    document: dict[str, Any],
    evidence_report: dict[str, Any] | None = None,
    reproducibility_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pages = document.get("pages", [])
    sentences = _source_sentences(pages if isinstance(pages, list) else [])
    contributions = _extract_contributions(sentences)
    limitations = _extract_limitations(sentences)
    future_work = _extract_future_work(sentences)
    gaps = _synthesize_gaps(limitations, future_work, evidence_report, reproducibility_report, sentences)
    return {
        "document_id": str(uuid4()),
        "filename": document.get("filename", "paper.pdf"),
        "page_count": document.get("page_count", len(pages) if isinstance(pages, list) else 0),
        "gap_note": GAP_NOTE,
        "summary_counts": {
            "contributions": len(contributions),
            "limitations": len(limitations),
            "future_work": len(future_work),
            "research_gaps": len(gaps),
            "high_priority_gaps": sum(gap["priority"] == "high" for gap in gaps),
        },
        "contributions": contributions,
        "limitations": limitations,
        "future_work": future_work,
        "research_gaps": gaps,
    }

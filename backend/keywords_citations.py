"""Deterministic keyword, citation-marker, and bibliography extraction."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from clone.src.pdf_analysis import _heading_key
from clone.src.text import tokens

_KEYWORD_STOPWORDS = frozenset(
    "abstract introduction background method methods methodology results result conclusion "
    "discussion paper study work approach proposed propose presents presented using used use "
    "based show shows shown demonstrate demonstrated evaluate evaluated evaluation analysis "
    "research new different well also however therefore moreover figure table section".split()
)
_AUTHOR_KEYWORD_RE = re.compile(r"^\s*(?:keywords?|index\s+terms?)\s*:\s*(.*)$", re.I)
_NUMERIC_CITATION_RE = re.compile(
    r"\[(\d{1,3}(?:\s*[-–]\s*\d{1,3})?(?:\s*,\s*\d{1,3}(?:\s*[-–]\s*\d{1,3})?)*)\]"
)
_AUTHOR_YEAR_RE = re.compile(
    r"\([A-Z][A-Za-z'’\-]+(?:\s+(?:et al\.|&\s*[A-Z][A-Za-z'’\-]+|and\s+[A-Z][A-Za-z'’\-]+))?,\s*(?:19|20)\d{2}[a-z]?\)",
)
_REFERENCE_START_RE = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])\s*(.*)$")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})[a-z]?\b")
_TOKEN_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)


def _page_number(page: dict[str, Any]) -> int | None:
    value = page.get("page")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _all_text(pages: list[dict[str, Any]]) -> str:
    return "\n".join(str(page.get("text", "")) for page in pages if isinstance(page, dict))


def _explicit_keywords(pages: list[dict[str, Any]]) -> list[tuple[str, int | None]]:
    found = []
    current: list[tuple[str, int | None]] = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        page_number = _page_number(page)
        lines = str(page.get("text", "")).splitlines()
        collecting = False
        for line in lines:
            match = _AUTHOR_KEYWORD_RE.match(line)
            if match:
                collecting = True
                current.extend((term, page_number) for term in _split_keyword_list(match.group(1)))
            elif collecting:
                if not line.strip() or _heading_key(line):
                    collecting = False
                elif len(current) and len(line) < 200:
                    current.extend((term, page_number) for term in _split_keyword_list(line))
                else:
                    collecting = False
        found.extend(current)
        current = []
    deduped = []
    seen = set()
    for term, page in found:
        key = term.casefold()
        if key and key not in seen:
            deduped.append((term, page))
            seen.add(key)
    return deduped


def _split_keyword_list(value: str) -> list[str]:
    value = value.strip().strip(" .;")
    if not value:
        return []
    terms = re.split(r"\s*(?:;|,|•|\u00b7)\s*", value)
    return [re.sub(r"\s+", " ", term).strip(" .;") for term in terms if term.strip(" .;")]


def _term_frequency(text: str, term: str) -> int:
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    return sum(1 for _ in pattern.finditer(text))


def _first_page(pages: list[dict[str, Any]], term: str) -> int | None:
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    for page in pages:
        if not isinstance(page, dict):
            continue
        if pattern.search(str(page.get("text", ""))):
            return _page_number(page)
    return None


def _keyword_text_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    section = None
    for page in pages:
        if not isinstance(page, dict):
            continue
        lines = []
        collecting_keywords = False
        for line in str(page.get("text", "")).splitlines():
            if _AUTHOR_KEYWORD_RE.match(line):
                collecting_keywords = True
                continue
            heading = _heading_key(line)
            if heading:
                collecting_keywords = False
                section = heading
                continue
            if collecting_keywords:
                if not line.strip():
                    collecting_keywords = False
                continue
            if section != "references":
                lines.append(line)
        result.append({"page": _page_number(page), "text": "\n".join(lines)})
    return result


def extract_keywords(pages: list[dict[str, Any]], top_n: int = 15) -> list[dict[str, Any]]:
    """Return author-listed terms first, then normalized frequency/IDF-ranked phrases."""
    limit = max(0, min(int(top_n), 100))
    if limit == 0:
        return []
    keyword_pages = _keyword_text_pages(pages)
    page_texts = [str(page.get("text", "")) for page in keyword_pages]
    original_text = _all_text(pages)
    explicit = _explicit_keywords(pages)
    result = []
    included = set()
    for term, page in explicit:
        if len(result) >= limit:
            break
        result.append({
            "term": term,
            "score": 1.0,
            "frequency": _term_frequency(original_text, term),
            "source": "author_listed",
            "first_page": _first_page(keyword_pages, term) if _first_page(keyword_pages, term) is not None else page,
        })
        included.add(term.casefold())

    term_frequency: Counter[str] = Counter()
    document_frequency: Counter[str] = Counter()
    token_pages: list[list[str]] = []
    for page_text in page_texts:
        page_tokens = [
            token.casefold()
            for token in tokens(page_text)
            if len(token) > 1
        ]
        token_pages.append(page_tokens)
        page_terms = set()
        for size in (1, 2, 3):
            for index in range(len(page_tokens) - size + 1):
                phrase_tokens = page_tokens[index:index + size]
                if any(token in _KEYWORD_STOPWORDS for token in phrase_tokens):
                    continue
                phrase = " ".join(phrase_tokens)
                if not any(char.isalpha() for char in phrase):
                    continue
                term_frequency[phrase] += 1
                page_terms.add(phrase)
        document_frequency.update(page_terms)

    raw_scores = {}
    page_count = max(1, len(token_pages))
    for term, frequency in term_frequency.items():
        if term in included or all(word in _KEYWORD_STOPWORDS for word in term.split()):
            continue
        inverse_page_frequency = math.log((1 + page_count) / (1 + document_frequency[term]))
        phrase_weight = 1 + 0.15 * (len(term.split()) - 1)
        raw_scores[term] = frequency * (1 + inverse_page_frequency) * phrase_weight
    maximum = max(raw_scores.values(), default=0.0)
    ranked = sorted(raw_scores, key=lambda term: (-raw_scores[term], -term_frequency[term], term))
    for term in ranked:
        if len(result) >= limit:
            break
        result.append({
            "term": term,
            "score": round(raw_scores[term] / maximum, 4) if maximum else 0.0,
            "frequency": term_frequency[term],
            "source": "extracted",
            "first_page": _first_page(keyword_pages, term),
        })
    return result


def _citation_body(pages: list[dict[str, Any]]) -> str:
    body = []
    in_references = False
    for page in pages:
        if not isinstance(page, dict):
            continue
        for line in str(page.get("text", "")).splitlines():
            section = _heading_key(line)
            if section == "references":
                in_references = True
                continue
            if section and in_references:
                in_references = False
            if not in_references:
                body.append(line)
    return "\n".join(body)


def _expand_numeric_group(group: str) -> list[int]:
    numbers = []
    for part in re.split(r"\s*,\s*", group):
        bounds = re.split(r"\s*[-–]\s*", part)
        try:
            start = int(bounds[0])
            end = int(bounds[-1])
        except ValueError:
            continue
        if end < start:
            start, end = end, start
        if end - start > 500:
            continue
        numbers.extend(range(start, end + 1))
    return numbers


def _parse_references(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_references = False

    def finish() -> None:
        nonlocal current
        if current is None:
            return
        raw_text = re.sub(r"\s+", " ", current.pop("_parts")).strip()
        year_match = _YEAR_RE.search(raw_text)
        entries.append({
            "ref_id": current["ref_id"],
            "raw_text": raw_text,
            "year": int(year_match.group(1)) if year_match else None,
            "page": current["page"],
        })
        current = None

    for page in pages:
        if not isinstance(page, dict):
            continue
        page_number = _page_number(page)
        for line in str(page.get("text", "")).splitlines():
            section = _heading_key(line)
            if section == "references":
                finish()
                in_references = True
                continue
            if section and in_references:
                finish()
                in_references = False
            if not in_references or not line.strip():
                continue
            start = _REFERENCE_START_RE.match(line)
            if start:
                finish()
                number = start.group(1) or start.group(2)
                current = {"ref_id": f"[{number}]", "page": page_number, "_parts": start.group(3)}
                continue
            if current is None and _YEAR_RE.search(line) and len(line.strip()) >= 20:
                current = {"ref_id": f"ref_{len(entries) + 1:03d}", "page": page_number, "_parts": line.strip()}
            elif current is not None:
                current["_parts"] += " " + line.strip()
    finish()
    return entries


def extract_citations(pages: list[dict[str, Any]]) -> dict[str, Any]:
    body = _citation_body(pages)
    numeric_matches = list(_NUMERIC_CITATION_RE.finditer(body))
    author_year_matches = list(_AUTHOR_YEAR_RE.finditer(body))
    counts: Counter[int] = Counter()
    for match in numeric_matches:
        counts.update(_expand_numeric_group(match.group(1)))
    references = _parse_references(pages)
    top_markers = [
        {"marker": f"[{number}]", "count": count}
        for number, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:10]
    ]
    return {
        "in_text_count": len(numeric_matches) + len(author_year_matches),
        "parsed_reference_count": len(references),
        "top_cited_markers": top_markers,
        "references": references,
    }


def extract_metadata(document: dict[str, Any]) -> dict[str, Any]:
    pages = document.get("pages", [])
    text = str(document.get("extracted_text", ""))
    if not text and isinstance(pages, list):
        text = _all_text(pages)
    citations = extract_citations(pages if isinstance(pages, list) else [])
    return {
        "document_id": str(document.get("document_id") or ""),
        "filename": document.get("filename", "paper.pdf"),
        "page_count": document.get("page_count", len(pages) if isinstance(pages, list) else 0),
        "word_count": len(_TOKEN_RE.findall(text)),
        "keywords": extract_keywords(pages if isinstance(pages, list) else []),
        "citations": {key: value for key, value in citations.items() if key != "references"},
        "references": citations["references"],
    }

"""Deterministic ROUGE and source-groundedness metrics with optional BERTScore."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from clone.src.text import split_sentences, tokens

_METRIC_TOKEN_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
_NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)?%?")
_ENTITY_RE = re.compile(
    r"\b(?:[A-Z]{2,}|[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?)"
    r"(?:\s+(?:[A-Z]{2,}|[A-Z][a-z]+)){0,2}\b"
)
_NON_ENTITY_CAPITALIZED = frozenset({"A", "An", "And", "But", "For", "In", "It", "The", "This", "These", "We"})


def _metric_tokens(text: str) -> list[str]:
    return [token.casefold() for token in _METRIC_TOKEN_RE.findall(text)]


def _ngram_counts(items: list[str], size: int) -> Counter[tuple[str, ...]]:
    return Counter(tuple(items[index:index + size]) for index in range(len(items) - size + 1))


def _prf(overlap: int, reference_count: int, prediction_count: int) -> dict[str, float]:
    precision = overlap / prediction_count if prediction_count else 0.0
    recall = overlap / reference_count if reference_count else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def _lcs_length(left: list[str], right: list[str]) -> int:
    previous = [0] * (len(right) + 1)
    for left_token in left:
        current = [0]
        for index, right_token in enumerate(right, start=1):
            current.append(previous[index - 1] + 1 if left_token == right_token else max(previous[index], current[-1]))
        previous = current
    return previous[-1]


def calculate_rouge(reference: str, prediction: str) -> dict[str, dict[str, float]]:
    """Compute unsmoothed ROUGE-1/2/L precision, recall and F1."""
    reference_tokens = _metric_tokens(reference)
    prediction_tokens = _metric_tokens(prediction)
    result = {}
    for name, size in (("rouge1", 1), ("rouge2", 2)):
        reference_ngrams = _ngram_counts(reference_tokens, size)
        prediction_ngrams = _ngram_counts(prediction_tokens, size)
        overlap = sum((reference_ngrams & prediction_ngrams).values())
        result[name] = _prf(overlap, sum(reference_ngrams.values()), sum(prediction_ngrams.values()))
    result["rougeL"] = _prf(
        _lcs_length(reference_tokens, prediction_tokens),
        len(reference_tokens),
        len(prediction_tokens),
    )
    return result


def _entity_mentions(text: str) -> set[str]:
    return {
        entity.casefold()
        for entity in _ENTITY_RE.findall(text)
        if entity.split()[0] not in _NON_ENTITY_CAPITALIZED
    }


def _sentence_lexical_coverage(source: str, summary: str) -> float:
    source_sentences = [set(tokens(sentence)) for sentence in split_sentences(source)]
    source_sentences = [sentence for sentence in source_sentences if sentence]
    summary_sentences = split_sentences(summary) or ([summary] if summary.strip() else [])
    if not summary_sentences:
        return 0.0
    coverages = []
    for sentence in summary_sentences:
        summary_terms = set(tokens(sentence))
        if not summary_terms:
            coverages.append(0.0)
            continue
        coverages.append(max(
            (len(summary_terms & source_terms) / len(summary_terms) for source_terms in source_sentences),
            default=0.0,
        ))
    return sum(coverages) / len(coverages)


def factual_consistency(article: str, summary: str) -> dict[str, float]:
    """Return a lexical source-groundedness proxy, not a truth/entailment score."""
    source_terms = set(tokens(article))
    summary_terms = set(tokens(summary))
    token_coverage = len(source_terms & summary_terms) / len(summary_terms) if summary_terms else 0.0

    summary_numbers = _NUMBER_RE.findall(summary)
    source_numbers = set(_NUMBER_RE.findall(article))
    number_coverage = (
        sum(number in source_numbers for number in summary_numbers) / len(summary_numbers)
        if summary_numbers else 1.0
    )
    summary_entities = _entity_mentions(summary)
    source_entities = _entity_mentions(article)
    entity_coverage = (
        len(summary_entities & source_entities) / len(summary_entities)
        if summary_entities else 1.0
    )
    sentence_coverage = _sentence_lexical_coverage(article, summary)
    score = (
        0.35 * token_coverage
        + 0.30 * sentence_coverage
        + 0.20 * number_coverage
        + 0.15 * entity_coverage
    ) if article.strip() and summary.strip() else 0.0

    source_word_count = len(_metric_tokens(article))
    summary_word_count = len(_metric_tokens(summary))
    compression = summary_word_count / source_word_count if source_word_count else 0.0
    summary_bigrams = _ngram_counts(_metric_tokens(summary), 2)
    source_bigrams = set(_ngram_counts(_metric_tokens(article), 2))
    total_bigrams = sum(summary_bigrams.values())
    novel_ratio = (
        sum(count for ngram, count in summary_bigrams.items() if ngram not in source_bigrams) / total_bigrams
        if total_bigrams else 0.0
    )
    return {
        "heuristic_factual_consistency": round(score, 6),
        "token_coverage": round(token_coverage, 6),
        "sentence_lexical_coverage": round(sentence_coverage, 6),
        "number_preservation": round(number_coverage, 6),
        "entity_preservation": round(entity_coverage, 6),
        "compression_ratio": round(compression, 6),
        "novel_ngram_ratio": round(novel_ratio, 6),
    }


def calculate_pair_metrics(article: str, reference: str, summary: str) -> dict[str, Any]:
    """Calculate per-paper automatic metrics, leaving optional BERTScore explicit."""
    return {
        **calculate_rouge(reference, summary),
        **factual_consistency(article, summary),
        "bertscore_precision": None,
        "bertscore_recall": None,
        "bertscore_f1": None,
        "bertscore_note": "Not requested; pass --enable-bertscore to opt in.",
    }


def calculate_bertscore(
    predictions: list[str],
    references: list[str],
    enabled: bool = False,
) -> tuple[list[dict[str, float | None]], str | None]:
    """Optionally compute BERTScore; unavailable model/dependency is reported, not fabricated."""
    if not enabled:
        return ([{"precision": None, "recall": None, "f1": None} for _ in predictions],
                "Not requested; pass --enable-bertscore to opt in.")
    if len(predictions) != len(references):
        raise ValueError("predictions and references must have the same length.")
    try:
        from bert_score import score
    except ImportError:
        return ([{"precision": None, "recall": None, "f1": None} for _ in predictions],
                "bert-score is not installed; install it with: pip install bert-score")
    try:
        precision, recall, f1 = score(predictions, references, lang="en", verbose=False, device="cpu")
        values = [
            {
                "precision": round(float(p.item()), 6),
                "recall": round(float(r.item()), 6),
                "f1": round(float(value.item()), 6),
            }
            for p, r, value in zip(precision, recall, f1)
        ]
        return values, None
    except Exception as exc:
        return (
            [{"precision": None, "recall": None, "f1": None} for _ in predictions],
            f"BERTScore was not computed ({type(exc).__name__}); verify dependencies and model availability.",
        )

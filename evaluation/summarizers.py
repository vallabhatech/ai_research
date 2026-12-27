"""CPU TextRank and opt-in transformer/hybrid summarization methods."""

from __future__ import annotations

import importlib.util
import math
import re
import time
import tracemalloc
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from clone.src.text import clean_text, split_sentences, tokens


@dataclass(frozen=True)
class SummaryResult:
    summary_text: str
    latency_ms: float
    peak_memory_mb: float
    method_name: str
    model_id: str | None
    status: str
    skip_reason: str | None = None


def _sentence_vector(sentence: str, inverse_document_frequency: dict[str, float]) -> dict[str, float]:
    counts = Counter(tokens(sentence))
    return {term: count * inverse_document_frequency[term] for term, count in counts.items()}


def _cosine(left: dict[str, float], right: dict[str, float]) -> float:
    dot = sum(weight * right.get(term, 0.0) for term, weight in left.items())
    left_norm = math.sqrt(sum(weight * weight for weight in left.values()))
    right_norm = math.sqrt(sum(weight * weight for weight in right.values()))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def textrank_sentences(text: str, max_sentences: int = 5) -> list[str]:
    """Rank sentences with TF-IDF cosine edges and deterministic PageRank."""
    if max_sentences < 1:
        raise ValueError("max_sentences must be at least 1.")
    source = clean_text(text)
    if not source:
        return []
    sentences = split_sentences(source)
    if not sentences:
        return [source]
    if len(sentences) == 1:
        return sentences
    document_frequency = Counter(
        term for sentence in sentences for term in set(tokens(sentence))
    )
    sentence_count = len(sentences)
    inverse_document_frequency = {
        term: math.log((1 + sentence_count) / (1 + frequency)) + 1
        for term, frequency in document_frequency.items()
    }
    vectors = [_sentence_vector(sentence, inverse_document_frequency) for sentence in sentences]
    graph = [[0.0] * sentence_count for _ in range(sentence_count)]
    for left_index in range(sentence_count):
        for right_index in range(left_index + 1, sentence_count):
            weight = _cosine(vectors[left_index], vectors[right_index])
            graph[left_index][right_index] = weight
            graph[right_index][left_index] = weight

    rank = [1.0 / sentence_count] * sentence_count
    damping = 0.85
    for _ in range(100):
        next_rank = [(1.0 - damping) / sentence_count] * sentence_count
        for source_index, outgoing in enumerate(graph):
            total_weight = sum(outgoing)
            if total_weight:
                contribution = damping * rank[source_index] / total_weight
                for target_index, weight in enumerate(outgoing):
                    if weight:
                        next_rank[target_index] += contribution * weight
            else:
                share = damping * rank[source_index] / sentence_count
                next_rank = [value + share for value in next_rank]
        if sum(abs(current - updated) for current, updated in zip(rank, next_rank)) < 1e-10:
            rank = next_rank
            break
        rank = next_rank

    count = min(max_sentences, sentence_count)
    selected = sorted(sorted(range(sentence_count), key=lambda index: (-rank[index], index))[:count])
    return [sentences[index] for index in selected]


def _run_transformer(text: str, model_id: str, max_sentences: int) -> tuple[str, str]:
    if importlib.util.find_spec("torch") is None or importlib.util.find_spec("transformers") is None:
        raise ImportError("Install torch and transformers to enable abstractive summarization.")
    from clone.src.summarization import SummaryConfig, generate_summary

    transformer_input = f"summarize: {text}" if re.search(r"(^|/)t5|flan-t5", model_id, re.I) else text
    result = generate_summary(
        transformer_input,
        SummaryConfig(
            method="abstractive",
            model_name=model_id,
            max_sentences=max_sentences,
            max_input_tokens=512,
            max_new_tokens=max(48, max_sentences * 32),
            min_new_tokens=0,
            device="cpu",
        ),
    )
    if result["model"] == "none":
        raise RuntimeError("The input was too short to invoke the selected transformer.")
    return result["summary"], result["model"]


def _hybrid_fallback(text: str, max_sentences: int) -> str:
    candidates = textrank_sentences(text, max_sentences=max(1, max_sentences * 2))
    unique_sentences = []
    seen = set()
    for sentence in candidates:
        normalized = re.sub(r"\s+", " ", sentence).strip().casefold()
        if normalized and normalized not in seen:
            unique_sentences.append(sentence)
            seen.add(normalized)
    return " ".join(textrank_sentences(" ".join(unique_sentences), max_sentences))


def _measure(
    method_name: str,
    model_id: str | None,
    operation: Callable[[], tuple[str, str, str, str | None]],
) -> SummaryResult:
    started_tracing = tracemalloc.is_tracing()
    if not started_tracing:
        tracemalloc.start()
    tracemalloc.reset_peak()
    before_current, _ = tracemalloc.get_traced_memory()
    started = time.perf_counter()
    try:
        summary_text, actual_method, actual_model, reason = operation()
        status = "fallback" if actual_method.endswith("_fallback") else ("skipped" if reason else "executed")
    finally:
        latency_ms = (time.perf_counter() - started) * 1000
        _, peak = tracemalloc.get_traced_memory()
        if not started_tracing:
            tracemalloc.stop()
    return SummaryResult(
        summary_text=summary_text,
        latency_ms=round(max(0.0, latency_ms), 4),
        peak_memory_mb=round(max(0, peak - before_current) / (1024 * 1024), 6),
        method_name=actual_method,
        model_id=actual_model,
        status=status,
        skip_reason=reason,
    )


def summarize(
    text: str,
    max_sentences: int = 5,
    *,
    method: str = "extractive",
    model_name: str = "t5-small",
    enable_transformers: bool = False,
) -> SummaryResult:
    """Run an ablation method and report explicit execution/fallback status."""
    if max_sentences < 1:
        raise ValueError("max_sentences must be at least 1.")
    if method not in {"extractive", "abstractive", "hybrid"}:
        raise ValueError("method must be extractive, abstractive, or hybrid.")
    source = clean_text(text)

    if method == "extractive":
        return _measure(
            "extractive_textrank",
            None,
            lambda: (" ".join(textrank_sentences(source, max_sentences)), "extractive_textrank", None, None),
        )

    if method == "abstractive":
        if not enable_transformers:
            return _measure(
                "abstractive_transformer",
                model_name,
                lambda: ("", "abstractive_transformer", model_name, "Not enabled; pass --enable-transformers."),
            )

        def run_abstractive() -> tuple[str, str, str, str | None]:
            try:
                summary, actual_model = _run_transformer(source, model_name, max_sentences)
                return summary, "abstractive_transformer", actual_model, None
            except Exception as exc:
                return "", "abstractive_transformer", model_name, (
                    f"Transformer run skipped ({type(exc).__name__}); verify optional dependencies and model weights."
                )

        return _measure("abstractive_transformer", model_name, run_abstractive)

    salient = textrank_sentences(source, max_sentences=max(1, max_sentences * 2))
    reduced_input = " ".join(salient)
    if enable_transformers:

        def run_hybrid() -> tuple[str, str, str | None, str | None]:
            try:
                summary, actual_model = _run_transformer(reduced_input, model_name, max_sentences)
                return summary, "hybrid_textrank_transformer", actual_model, None
            except Exception as exc:
                fallback = _hybrid_fallback(reduced_input, max_sentences)
                reason = f"Transformer unavailable ({type(exc).__name__}); used labeled extractive fallback."
                return fallback, "hybrid_extractive_fallback", "none", reason

        return _measure("hybrid_textrank_transformer", model_name, run_hybrid)

    return _measure(
        "hybrid_extractive_fallback",
        "none",
        lambda: (
            _hybrid_fallback(reduced_input, max_sentences),
            "hybrid_extractive_fallback",
            "none",
            None,
        ),
    )

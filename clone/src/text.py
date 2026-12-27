"""Dependency-light text utilities shared by summarization and paper analysis."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]{1,}")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])" )
_STOPWORDS = frozenset(
    "a an and are as at be been being by for from had has have he her hers him his "
    "i if in into is it its may might more most no not of on or our ours she should "
    "so than that the their theirs them then there these they this those to was we "
    "were what when where which who will with would you your yours based using used "
    "paper study method methods result results conclusion introduction abstract".split()
)


def clean_text(value: str) -> str:
    """Normalize whitespace while preserving paragraph boundaries."""
    value = value.replace("\x00", " ").replace("\u00ad", "")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def split_sentences(text: str) -> list[str]:
    """Split extracted prose without requiring downloaded NLTK tokenizers."""
    normalized = clean_text(text).replace("\n", " ")
    if not normalized:
        return []
    # Avoid treating common academic abbreviations as sentence endings.
    normalized = re.sub(r"\b(e\.g|i\.e|et al|Fig|Dr|vs)\.", r"\1<prd>", normalized, flags=re.I)
    parts = _SENTENCE_RE.split(normalized)
    sentences = [p.replace("<prd>", ".").strip() for p in parts]
    return [s for s in sentences if len(s) >= 20]


def tokens(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(text) if w.lower() not in _STOPWORDS]


def lexical_sentence_scores(sentences: Iterable[str]) -> list[float]:
    """Score sentences by normalized term salience and document centrality."""
    items = list(sentences)
    if not items:
        return []
    tokenized = [tokens(s) for s in items]
    frequencies = Counter(word for sentence in tokenized for word in sentence)
    if not frequencies:
        return [0.0] * len(items)
    max_frequency = max(frequencies.values())
    weights = {word: count / max_frequency for word, count in frequencies.items()}
    raw = [sum(weights.get(word, 0.0) for word in sentence) / math.sqrt(max(len(sentence), 1))
           for sentence in tokenized]
    maximum = max(raw) or 1.0
    return [score / maximum for score in raw]


def select_summary_sentences(text: str, max_sentences: int = 5) -> list[str]:
    """Select salient sentences and restore their original reading order."""
    sentences = split_sentences(text)
    if not sentences:
        compact = clean_text(text)
        return [compact] if compact else []
    limit = max(1, min(int(max_sentences), len(sentences)))
    scores = lexical_sentence_scores(sentences)
    chosen = sorted(sorted(range(len(sentences)), key=lambda idx: scores[idx], reverse=True)[:limit])
    return [sentences[idx] for idx in chosen]

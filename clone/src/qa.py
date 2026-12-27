"""Evidence retrieval and extractive Q&A without unsupported generated claims."""
from __future__ import annotations

from .text import split_sentences, tokens


def answer_from_document(question: str, pages: list[dict], top_k: int = 5) -> dict:
    question_terms = set(tokens(question))
    if not question_terms:
        return {"answer": "Ask a question containing searchable terms.", "sources": [], "grounded": False}

    candidates = []
    for page in pages:
        page_number = page.get("page")
        for sentence in split_sentences(page.get("text", "")):
            sentence_terms = set(tokens(sentence))
            overlap = len(question_terms & sentence_terms)
            if overlap == 0:
                continue
            score = overlap / ((len(question_terms) * len(sentence_terms)) ** 0.5)
            candidates.append({"score": round(score, 4), "text": sentence, "page": page_number})

    candidates.sort(key=lambda item: item["score"], reverse=True)
    sources = candidates[:max(1, min(int(top_k), 10))]
    if not sources or sources[0]["score"] < 0.05:
        return {
            "answer": "I could not find supporting text for this question in the supplied paper.",
            "sources": [],
            "grounded": False,
        }

    answer = "\n".join(
        f"- {item['text']} (page {item['page']})" for item in sources
    )
    return {
        "answer": answer,
        "sources": sources,
        "grounded": True,
        "method": "extractive evidence retrieval; no generative model used",
    }

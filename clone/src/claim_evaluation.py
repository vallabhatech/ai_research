"""Offline metrics for manually annotated claim-verification examples."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

VERIFICATION_STATUSES = (
    "supported",
    "partially_supported",
    "contradicted",
    "insufficient_evidence",
)
RETRIEVAL_CUTOFFS = (1, 3, 5)


def normalize_claim_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def _f1(precision: float, recall: float) -> float:
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def _validate_annotation(annotation: dict[str, Any]) -> None:
    if not isinstance(annotation, dict):
        raise ValueError("Each annotation must be an object")
    required = (
        "document_id",
        "claim_text",
        "expected_status",
        "expected_supporting_page",
        "expected_evidence_passage",
        "annotation_notes",
    )
    missing = [key for key in required if key not in annotation]
    if missing:
        raise ValueError(f"Annotation is missing required fields: {', '.join(missing)}")
    for key in ("document_id", "claim_text", "expected_status"):
        if not isinstance(annotation[key], str) or not annotation[key].strip():
            raise ValueError(f"Annotation field {key} must be a non-empty string")
    if annotation["expected_status"] not in VERIFICATION_STATUSES:
        raise ValueError(f"Unsupported expected_status: {annotation['expected_status']}")
    page = annotation.get("expected_supporting_page")
    if page is not None and (not isinstance(page, int) or isinstance(page, bool) or page < 1):
        raise ValueError("expected_supporting_page must be a positive integer or null")
    passage = annotation.get("expected_evidence_passage", "")
    if not isinstance(passage, str):
        raise ValueError("expected_evidence_passage must be a string")
    if not isinstance(annotation["annotation_notes"], str):
        raise ValueError("annotation_notes must be a string")


def _prediction_map(documents: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    predictions = {}
    for document in documents:
        if not isinstance(document, dict):
            raise ValueError("Each prediction document must be an object")
        verification = document.get("claim_verification", document)
        if not isinstance(verification, dict):
            raise ValueError("claim_verification must be an object")
        document_id = verification.get("document_id", document.get("document_id"))
        if not isinstance(document_id, str) or not document_id:
            raise ValueError("Each prediction document must contain a non-empty document_id")
        claims = verification.get("claims", [])
        if not isinstance(claims, list):
            raise ValueError("Prediction claims must be a list")
        for claim in claims:
            if not isinstance(claim, dict):
                raise ValueError("Each predicted claim must be an object")
            claim_text = claim.get("text")
            if not isinstance(claim_text, str) or not claim_text.strip():
                continue
            key = (document_id, normalize_claim_text(claim_text))
            predictions.setdefault(key, claim)
    return predictions


def evaluate_claim_predictions(
    documents: list[dict[str, Any]],
    annotations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute extraction, evidence-ranking, status, and page-reference metrics."""
    if not annotations:
        raise ValueError("At least one manually annotated example is required")
    for annotation in annotations:
        _validate_annotation(annotation)

    predicted = _prediction_map(documents)
    annotation_keys = [
        (annotation["document_id"], normalize_claim_text(annotation["claim_text"]))
        for annotation in annotations
    ]
    if len(set(annotation_keys)) != len(annotation_keys):
        raise ValueError("Annotations must contain one row per document_id and normalized claim_text")
    gold_keys = set(annotation_keys)
    matched_keys = gold_keys & set(predicted)
    true_positives = len(matched_keys)
    extraction_precision = _ratio(true_positives, len(predicted))
    extraction_recall = _ratio(true_positives, len(gold_keys))

    per_status = {}
    matched_annotations = []
    for annotation in annotations:
        key = (annotation["document_id"], normalize_claim_text(annotation["claim_text"]))
        claim = predicted.get(key)
        if claim is not None:
            matched_annotations.append((annotation, claim))
    for status in VERIFICATION_STATUSES:
        tp = fp = fn = 0
        for annotation, key in zip(annotations, annotation_keys):
            claim = predicted.get(key)
            expected = annotation["expected_status"]
            actual = claim.get("status") if claim is not None else None
            if actual not in VERIFICATION_STATUSES:
                actual = None
            if actual == status and expected == status:
                tp += 1
            elif actual == status:
                fp += 1
            elif expected == status:
                fn += 1
        precision = _ratio(tp, tp + fp)
        recall = _ratio(tp, tp + fn)
        per_status[status] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(_f1(precision, recall), 4),
            "support": sum(1 for annotation in annotations if annotation["expected_status"] == status),
        }
    macro_f1 = _ratio(sum(item["f1"] for item in per_status.values()), len(per_status))

    retrieval_hits = Counter()
    reciprocal_rank_sum = 0.0
    retrieval_examples = 0
    page_correct = 0
    page_examples = 0
    for annotation in annotations:
        key = (annotation["document_id"], normalize_claim_text(annotation["claim_text"]))
        claim = predicted.get(key)
        if claim is None:
            if annotation.get("expected_evidence_passage") or annotation.get("expected_supporting_page") is not None:
                retrieval_examples += 1
                page_examples += annotation.get("expected_supporting_page") is not None
            continue

        evidence = claim.get("evidence", [])
        if not isinstance(evidence, list):
            raise ValueError("Predicted claim evidence must be a list")
        if any(not isinstance(item, dict) for item in evidence):
            raise ValueError("Each predicted evidence passage must be an object")
        expected_passage = normalize_claim_text(annotation.get("expected_evidence_passage", ""))
        expected_page = annotation.get("expected_supporting_page")
        if expected_passage or expected_page is not None:
            retrieval_examples += 1
            matching_rank = None
            for rank, item in enumerate(evidence, start=1):
                passage_matches = (
                    not expected_passage
                    or normalize_claim_text(item.get("text", "")) == expected_passage
                )
                page_matches = expected_page is None or item.get("page") == expected_page
                if passage_matches and page_matches:
                    matching_rank = rank
                    break
            if matching_rank is not None:
                reciprocal_rank_sum += 1 / matching_rank
                for cutoff in RETRIEVAL_CUTOFFS:
                    if matching_rank <= cutoff:
                        retrieval_hits[cutoff] += 1

        if expected_page is not None:
            page_examples += 1
            if evidence and evidence[0].get("page") == expected_page:
                page_correct += 1

    return {
        "annotated_claims": len(gold_keys),
        "predicted_claims": len(predicted),
        "matched_claims": true_positives,
        "unmatched_gold_claims": len(gold_keys) - true_positives,
        "unmatched_predictions": len(set(predicted) - gold_keys),
        "claim_extraction": {
            "precision": round(extraction_precision, 4),
            "recall": round(extraction_recall, 4),
            "f1": round(_f1(extraction_precision, extraction_recall), 4),
        },
        "verification_classification": {
            "per_status": per_status,
            "macro_f1": round(macro_f1, 4),
            "matched_claims_evaluated": len(matched_annotations),
        },
        "evidence_retrieval": {
            f"recall_at_{cutoff}": round(_ratio(retrieval_hits[cutoff], retrieval_examples), 4)
            for cutoff in RETRIEVAL_CUTOFFS
        } | {
            "mrr": round(_ratio(round(reciprocal_rank_sum, 8), retrieval_examples), 4),
            "examples_with_evidence_annotation": retrieval_examples,
        },
        "page_reference_accuracy": {
            "accuracy": round(_ratio(page_correct, page_examples), 4),
            "correct": page_correct,
            "annotated_pages": page_examples,
        },
        "limitations": (
            "Claims are matched by normalized exact text. Retrieval targets use exact normalized "
            "passage text and page; results are meaningful only with independently reviewed annotations."
        ),
    }

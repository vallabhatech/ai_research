from __future__ import annotations

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.claim_evaluation import evaluate_claim_predictions
from src.claim_verification import (
    analyze_claims,
    extract_claims,
    retrieve_evidence,
    verify_claim,
)


class ClaimExtractionTests(unittest.TestCase):
    def test_extracts_research_assertions_and_filters_generic_and_duplicate_text(self):
        pages = [{
            "page": 4,
            "text": (
                "Results\n"
                "Our model achieved 92% accuracy on the test dataset. "
                "Machine learning is widely used in many fields and supports a broad range of applications. "
                "Our model achieved 92% accuracy on the test dataset."
            ),
        }]

        claims = extract_claims(pages)

        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["claim_type"], "experimental_result")
        self.assertEqual(claims[0]["source_section"], "Results")
        self.assertEqual(claims[0]["source_page"], 4)
        self.assertIn("92%", claims[0]["text"])

    def test_empty_input_and_unknown_page_are_handled_without_inventing_pages(self):
        self.assertEqual(extract_claims([]), [])
        claims = extract_claims([{
            "text": "Our model achieved a strong accuracy result on the test dataset."
        }])
        self.assertEqual(len(claims), 1)
        self.assertIsNone(claims[0]["source_page"])

    def test_claim_extraction_limit_is_reported_to_callers(self):
        text = " ".join(
            f"Our model achieved {value} percent accuracy on test data."
            for value in range(40)
        )
        result = analyze_claims([{"page": 1, "text": text}], document_id="doc-limit")
        self.assertEqual(result["total_claims"], 40)
        self.assertEqual(result["claim_limit"], 40)
        self.assertTrue(result["claim_limit_reached"])


class EvidenceAndVerificationTests(unittest.TestCase):
    def setUp(self):
        self.claim = {
            "claim_id": "claim_001",
            "text": "Our model achieved 92% accuracy on the test dataset.",
            "source_page": 1,
        }
        self.pages = [
            {"page": 1, "text": self.claim["text"]},
            {"page": 2, "text": "Results show our model achieved 92% accuracy on the test dataset."},
            {"page": 3, "text": "The model achieved 92% accuracy across the test dataset, as reported in results."},
            {"page": 4, "text": "Researchers discuss transformer architectures for language generation tasks."},
        ]

    def test_relevant_evidence_ranks_above_unrelated_and_preserves_pages(self):
        evidence = retrieve_evidence(self.claim, self.pages, top_k=3)
        self.assertGreaterEqual(len(evidence), 2)
        self.assertEqual(evidence[0]["page"], 2)
        self.assertEqual(evidence[0]["text"], self.pages[1]["text"])
        self.assertNotIn(4, [item["page"] for item in evidence])

    def test_multiple_evidence_passages_are_supported(self):
        evidence = retrieve_evidence(self.claim, self.pages, top_k=3)
        self.assertEqual({item["page"] for item in evidence}, {2, 3})

    def test_empty_retrieval_is_insufficient_not_contradicted(self):
        evidence = retrieve_evidence(
            {"claim_id": "claim_002", "text": "Quantum batteries store coherent energy in entangled states."},
            [{"page": 9, "text": "This paper studies transformer architectures for language tasks."}],
        )
        verification = verify_claim(
            {"text": "Quantum batteries store coherent energy in entangled states."},
            evidence,
        )
        self.assertEqual(evidence, [])
        self.assertEqual(verification["status"], "insufficient_evidence")

    def test_supported_classification_requires_direct_result_cues(self):
        evidence = retrieve_evidence(self.claim, self.pages[:2], top_k=3)
        verification = verify_claim(self.claim, evidence)
        self.assertEqual(verification["status"], "supported")
        self.assertTrue(verification["evidence_ids"])
        self.assertIn("not a probability", verification["confidence_note"])

    def test_partial_classification_does_not_overstate_unverified_details(self):
        claim = {
            "claim_id": "claim_partial",
            "text": "Our model improves accuracy and reduces inference time across both datasets.",
            "source_page": 1,
        }
        evidence = retrieve_evidence(claim, [
            {"page": 1, "text": claim["text"]},
            {"page": 2, "text": "Results show the proposed model improves accuracy on the image dataset."},
        ])
        verification = verify_claim(claim, evidence)
        self.assertEqual(verification["status"], "partially_supported")
        self.assertIn("not", verification["explanation"])

    def test_explicit_opposite_polarity_is_contradicted(self):
        claim = {
            "claim_id": "claim_conflict",
            "text": "Our model improves accuracy on dataset A.",
            "source_page": 1,
        }
        evidence = retrieve_evidence(claim, [
            {"page": 1, "text": claim["text"]},
            {"page": 2, "text": "Results show our model does not improve accuracy on dataset A."},
        ])
        verification = verify_claim(claim, evidence)
        self.assertEqual(verification["status"], "contradicted")
        self.assertIn("heuristic textual conflict", verification["explanation"])

    def test_unqualified_metric_value_conflict_is_contradicted(self):
        claim = {
            "claim_id": "claim_metric",
            "text": "Our model achieved 92 percent accuracy on the test dataset.",
            "source_page": 1,
        }
        evidence = retrieve_evidence(claim, [
            {"page": 1, "text": claim["text"]},
            {"page": 2, "text": "Results show our model achieved 81 percent accuracy on the test dataset."},
        ])
        verification = verify_claim(claim, evidence)
        self.assertEqual(verification["status"], "contradicted")

    def test_metric_difference_with_comparison_context_is_not_contradiction(self):
        claim = {
            "claim_id": "claim_baseline",
            "text": "Our model achieved 92 percent accuracy on the test dataset.",
            "source_page": 1,
        }
        evidence = retrieve_evidence(claim, [
            {"page": 1, "text": claim["text"]},
            {"page": 2, "text": "Compared with the baseline, results show our model achieved 81 percent accuracy on the test dataset."},
        ])
        verification = verify_claim(claim, evidence)
        self.assertNotEqual(verification["status"], "contradicted")

    def test_similar_terms_without_assertion_cue_remain_insufficient(self):
        claim = {"text": "Our model improves accuracy on the test dataset."}
        verification = verify_claim(claim, [{
            "evidence_id": "evidence_001",
            "text": "Our model accuracy and test dataset results are discussed in detail.",
            "page": 2,
            "relevance_score": 0.8,
        }])
        self.assertEqual(verification["status"], "insufficient_evidence")

    def test_analyze_claims_has_all_summary_buckets(self):
        result = analyze_claims(self.pages, document_id="doc-test")
        self.assertEqual(result["document_id"], "doc-test")
        self.assertEqual(result["total_claims"], len(result["claims"]))
        self.assertEqual(set(result["verification_summary"]), {
            "supported", "partially_supported", "contradicted", "insufficient_evidence"
        })


class ClaimEvaluationTests(unittest.TestCase):
    def test_evaluation_reports_extraction_retrieval_classification_and_page_metrics(self):
        documents = [{
            "document_id": "doc-1",
            "claims": [{
                "text": "The method improved accuracy on dataset A.",
                "status": "supported",
                "evidence": [
                    {"text": "Results show the method improved accuracy on dataset A.", "page": 7},
                    {"text": "Additional results are reported.", "page": 8},
                ],
            }],
        }]
        annotations = [{
            "document_id": "doc-1",
            "claim_text": "The method improved accuracy on dataset A.",
            "expected_status": "supported",
            "expected_supporting_page": 7,
            "expected_evidence_passage": "Results show the method improved accuracy on dataset A.",
            "annotation_notes": "Reviewed against the PDF.",
        }]

        metrics = evaluate_claim_predictions(documents, annotations)

        self.assertEqual(metrics["claim_extraction"]["precision"], 1.0)
        self.assertEqual(metrics["claim_extraction"]["recall"], 1.0)
        self.assertEqual(metrics["evidence_retrieval"]["mrr"], 1.0)
        self.assertEqual(metrics["page_reference_accuracy"]["accuracy"], 1.0)
        self.assertEqual(metrics["verification_classification"]["per_status"]["supported"]["f1"], 1.0)

    def test_evaluation_requires_nonempty_annotated_ground_truth(self):
        with self.assertRaises(ValueError):
            evaluate_claim_predictions([], [])

    def test_evaluation_accepts_full_paper_analysis_response_and_counts_extraction_misses(self):
        documents = [{
            "claim_verification": {
                "document_id": "doc-2",
                "claims": [{
                    "text": "The method improved accuracy on dataset A.",
                    "status": "supported",
                    "evidence": [],
                }],
            },
        }]
        annotations = [
            {
                "document_id": "doc-2",
                "claim_text": "The method improved accuracy on dataset A.",
                "expected_status": "supported",
                "expected_supporting_page": None,
                "expected_evidence_passage": "",
                "annotation_notes": "",
            },
            {
                "document_id": "doc-2",
                "claim_text": "A second annotated claim was missed by extraction.",
                "expected_status": "supported",
                "expected_supporting_page": None,
                "expected_evidence_passage": "",
                "annotation_notes": "",
            },
        ]

        metrics = evaluate_claim_predictions(documents, annotations)

        supported = metrics["verification_classification"]["per_status"]["supported"]
        self.assertEqual(supported["support"], 2)
        self.assertEqual(supported["recall"], 0.5)
        self.assertEqual(metrics["verification_classification"]["matched_claims_evaluated"], 1)

    def test_evaluation_rejects_duplicate_normalized_annotation_keys(self):
        annotation = {
            "document_id": "doc-3",
            "claim_text": "The method improved accuracy.",
            "expected_status": "supported",
            "expected_supporting_page": None,
            "expected_evidence_passage": "",
            "annotation_notes": "",
        }
        duplicate = {**annotation, "claim_text": "The method improved accuracy!"}
        with self.assertRaisesRegex(ValueError, "one row per"):
            evaluate_claim_predictions([], [annotation, duplicate])


if __name__ == "__main__":
    unittest.main()

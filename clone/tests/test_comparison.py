from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend import research_api
from backend.comparison_engine import compare_documents, cosine_lexical_similarity


def _pdf_with_text(lines: list[str]) -> bytes:
    content = bytearray(b"BT\n/F1 12 Tf\n50 750 Td\n")
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content.extend(f"({safe}) Tj\n0 -18 Td\n".encode("ascii", "replace"))
    content.extend(b"ET\n")
    content = bytes(content)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"endstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode("ascii"))
        data.extend(body)
        data.extend(b"\nendobj\n")
    xref_offset = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(data)


def _document(filename: str, text: str) -> dict:
    return {
        "filename": filename,
        "title": filename.removesuffix(".pdf"),
        "page_count": 1,
        "pages": [{"page": 1, "text": text}],
        "extracted_text": text,
    }


class ComparisonEngineTests(unittest.TestCase):
    def test_shared_and_unique_artifacts_for_two_and_three_documents(self):
        docs = [
            _document("a.pdf", "Abstract\nGraph neural networks use CIFAR-10 and Accuracy. PyTorch trains graph neural networks."),
            _document("b.pdf", "Abstract\nGraph neural networks use CIFAR-10 and Accuracy. PyTorch supports distillation."),
            _document("c.pdf", "Abstract\nDiffusion models use ImageNet and F1. TensorFlow supports diffusion models."),
        ]
        result = compare_documents(docs)
        self.assertEqual(result["document_count"], 3)
        self.assertIn("cifar-10", {value.casefold() for value in result["overlaps"]["shared_datasets"]})
        self.assertIn("accuracy", {value.casefold() for value in result["overlaps"]["shared_metrics"]})
        self.assertIn("pytorch", {value.casefold() for value in result["overlaps"]["shared_frameworks"]})
        self.assertEqual(set(result["overlaps"]["unique_keywords_per_doc"]), {"a.pdf", "b.pdf", "c.pdf"})
        self.assertEqual(len(result["pairwise_similarity"]), 3)
        self.assertTrue(all(0 <= item["lexical_similarity"] <= 1 for item in result["pairwise_similarity"]))
        self.assertTrue(all(doc["evidence_summary"]["supported"] == 0 for doc in result["documents"]))

    def test_pairwise_cosine_is_symmetric_bounded_and_deterministic(self):
        left = "graph neural network graph classification"
        right = "graph neural network node classification"
        score = cosine_lexical_similarity(left, right)
        self.assertEqual(score, cosine_lexical_similarity(right, left))
        self.assertEqual(score, cosine_lexical_similarity(left, right))
        self.assertTrue(0 <= score <= 1)


class ComparisonApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(research_api.app)

    def test_metadata_endpoint_returns_extraction_schema(self):
        pdf = _pdf_with_text([
            "Abstract",
            "Graph neural networks use CIFAR-10 and Accuracy.",
            "Keywords: graph neural networks, citation analysis",
            "References",
            "[1] Smith, J. Research on graph networks. 2022.",
        ])
        response = self.client.post("/api/metadata/extract", files={"file": ("paper.pdf", pdf, "application/pdf")})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(
            set(payload),
            {"document_id", "filename", "page_count", "word_count", "keywords", "citations", "references"},
        )
        self.assertEqual(payload["filename"], "paper.pdf")
        self.assertEqual(payload["citations"]["parsed_reference_count"], 1)

    def test_compare_endpoint_enforces_document_count_and_returns_complete_report(self):
        pdf = _pdf_with_text(["Abstract", "Graph neural networks use CIFAR-10 and Accuracy. PyTorch."])
        one = self.client.post("/api/compare/analyze", files=[("files", ("one.pdf", pdf, "application/pdf"))])
        five = self.client.post(
            "/api/compare/analyze",
            files=[("files", (f"{index}.pdf", pdf, "application/pdf")) for index in range(5)],
        )
        self.assertEqual(one.status_code, 400)
        self.assertEqual(five.status_code, 400)
        two = self.client.post(
            "/api/compare/analyze",
            files=[
                ("files", ("one.pdf", pdf, "application/pdf")),
                ("files", ("two.pdf", pdf, "application/pdf")),
            ],
        )
        self.assertEqual(two.status_code, 200, two.text)
        payload = two.json()
        self.assertEqual(payload["document_count"], 2)
        self.assertEqual(len(payload["documents"]), 2)
        self.assertIn("evidence_summary", payload["documents"][0])
        self.assertIn("overlaps", payload)
        self.assertEqual(len(payload["pairwise_similarity"]), 1)

    def test_metadata_and_comparison_reject_invalid_empty_and_corrupt_pdfs(self):
        bad_name = self.client.post("/api/metadata/extract", files={"file": ("paper.txt", b"no", "text/plain")})
        empty = self.client.post("/api/metadata/extract", files={"file": ("empty.pdf", b"", "application/pdf")})
        corrupt = self.client.post(
            "/api/compare/analyze",
            files=[
                ("files", ("good.pdf", _pdf_with_text(["Readable text here."]), "application/pdf")),
                ("files", ("bad.pdf", b"not pdf", "application/pdf")),
            ],
        )
        self.assertEqual(bad_name.status_code, 400)
        self.assertEqual(empty.status_code, 400)
        self.assertIn(corrupt.status_code, (400, 422))


if __name__ == "__main__":
    unittest.main()

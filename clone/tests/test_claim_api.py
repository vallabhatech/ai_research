from __future__ import annotations

import unittest
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend import research_api


def _pdf_with_text(lines: list[str]) -> bytes:
    content = bytearray(b"BT\n/F1 12 Tf\n50 750 Td\n")
    for line in lines:
        content.extend(f"({line}) Tj\n0 -18 Td\n".encode("ascii"))
    content.extend(b"ET\n")
    content = bytes(content)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n"
        + content + b"endstream",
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
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(data)


def _text_pdf() -> bytes:
    return _pdf_with_text([
        "Our model achieved 92 percent accuracy on the test dataset.",
        "Results show our model achieved 92 percent accuracy on the test dataset.",
    ])


class ClaimApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(research_api.app)

    def test_existing_pdf_analysis_includes_claim_verification(self):
        response = self.client.post(
            "/api/papers/analyze",
            files={"file": ("paper.pdf", _text_pdf(), "application/pdf")},
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["page_count"], 1)
        self.assertIn("claim_verification", payload)
        verification = payload["claim_verification"]
        self.assertEqual(verification["claim_limit"], 40)
        self.assertIsInstance(verification["claim_limit_reached"], bool)
        self.assertEqual(verification["total_claims"], len(verification["claims"]))
        claim = verification["claims"][0]
        self.assertEqual(claim["source_page"], 1)
        self.assertTrue(claim["evidence"])
        self.assertEqual(claim["evidence"][0]["page"], 1)
        self.assertEqual(
            set(verification["verification_summary"]),
            {"supported", "partially_supported", "contradicted", "insufficient_evidence"},
        )

    def test_dedicated_evidence_endpoint_returns_document_summary(self):
        response = self.client.post(
            "/api/evidence/analyze",
            files={"file": ("paper.pdf", _text_pdf(), "application/pdf")},
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertTrue(payload["document_id"])
        self.assertEqual(payload["total_claims"], len(payload["claims"]))

    def test_invalid_upload_name_empty_pdf_and_malformed_request_are_rejected(self):
        invalid_name = self.client.post(
            "/api/evidence/analyze",
            files={"file": ("paper.txt", b"not a pdf", "text/plain")},
        )
        empty_pdf = self.client.post(
            "/api/evidence/analyze",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        malformed_pdf = self.client.post(
            "/api/evidence/analyze",
            files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
        )
        missing_file = self.client.post("/api/evidence/analyze")

        self.assertEqual(invalid_name.status_code, 400)
        self.assertEqual(empty_pdf.status_code, 422)
        self.assertEqual(malformed_pdf.status_code, 422)
        self.assertEqual(missing_file.status_code, 422)

    def test_valid_pdf_without_extractable_text_is_rejected(self):
        response = self.client.post(
            "/api/evidence/analyze",
            files={"file": ("blank.pdf", _pdf_with_text([]), "application/pdf")},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("No selectable text", response.json()["detail"])

    def test_configured_upload_limit_is_enforced(self):
        with patch.object(research_api, "MAX_UPLOAD_BYTES", 1):
            response = self.client.post(
                "/api/evidence/analyze",
                files={"file": ("paper.pdf", _text_pdf(), "application/pdf")},
            )
        self.assertEqual(response.status_code, 413)


if __name__ == "__main__":
    unittest.main()

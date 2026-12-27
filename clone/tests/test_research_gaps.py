from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend import research_api
from backend.research_gap_engine import analyze_research_gaps


def _pdf_with_text(lines: list[str]) -> bytes:
    content = bytearray(b"BT\n/F1 12 Tf\n50 750 Td\n")
    for line in lines:
        safe_line = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content.extend(f"({safe_line}) Tj\n0 -18 Td\n".encode("ascii", "replace"))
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


class ResearchGapEngineTests(unittest.TestCase):
    def test_extracts_contributions_limitations_future_work_and_real_locations(self):
        pages = [
            {"page": 1, "text": (
                "Abstract\nWe propose a novel method for robust classification. "
                "Our main contribution is a new benchmark for evaluation.\n"
                "1 Introduction\nWe propose a novel method for robust classification. "
                "We introduce a new dataset for this task. We use an optimizer."
            )},
            {"page": 4, "text": (
                "Limitations\nOur method was only evaluated on one domain and does not generalize well. "
                "The compute overhead remains a bottleneck.\n"
                "Future Work\nIn future work, we plan to test the method across multiple domains."
            )},
        ]
        report = analyze_research_gaps({"pages": pages, "page_count": 4, "filename": "paper.pdf"})
        self.assertEqual(len(report["contributions"]), 3)
        self.assertEqual(report["contributions"][0]["page"], 1)
        self.assertEqual(report["contributions"][0]["contribution_type"], "method")
        self.assertEqual(report["contributions"][1]["contribution_type"], "benchmark")
        self.assertEqual(report["contributions"][2]["contribution_type"], "dataset")
        self.assertIn("We propose a novel method", report["contributions"][0]["text"])
        self.assertEqual(len(report["limitations"]), 2)
        self.assertEqual(report["limitations"][0]["category"], "generalizability")
        self.assertEqual(report["limitations"][0]["page"], 4)
        self.assertEqual(report["future_work"][0]["page"], 4)
        self.assertTrue(report["research_gaps"])
        self.assertEqual(report["research_gaps"][0]["source_type"], "author_stated")

    def test_optional_part_signals_only_generate_grounded_gaps(self):
        pages = [{"page": 2, "text": "Methods\nThe method is reliable. The study uses a fixed threshold for classification."}]
        report = analyze_research_gaps(
            {"pages": pages},
            evidence_report={"claims": [{
                "text": "The method is reliable.",
                "status": "insufficient_evidence",
                "evidence": [{
                    "text": "The method is reliable.",
                    "page": 2,
                    "section": "Methods",
                }],
                "source_page": 2,
                "source_section": "Methods",
            }, {
                "text": "An invented claim not found in the uploaded paper.",
                "status": "insufficient_evidence",
                "evidence": [],
            }]},
            reproducibility_report={"dimensions": [{
                "dimension": "hyperparameters",
                "status": "missing",
                "summary": "No learning rate or batch size reported.",
                "missing_items": ["learning rate", "batch size"],
                "evidence": [{
                    "text": "The study uses a fixed threshold for classification.",
                    "page": 2,
                    "section": "Methods",
                }],
            }]},
        )
        sources = {gap["source_type"] for gap in report["research_gaps"]}
        self.assertIn("evidence_gap", sources)
        self.assertIn("reproducibility_gap", sources)
        self.assertEqual(sum(gap["source_type"] == "evidence_gap" for gap in report["research_gaps"]), 1)
        for gap in report["research_gaps"]:
            self.assertTrue(gap["evidence"])
            self.assertIsNotNone(gap["evidence"][0]["page"])

    def test_priority_sorting_is_stable_and_deterministic(self):
        pages = [{"page": 3, "text": (
            "Limitations\nThe primary limitation is that this method does not generalize across domains. "
            "A minor drawback is its long compile time.\n"
            "Future Work\nFuture work could explore a larger sample."
        )}]
        report = analyze_research_gaps({"pages": pages})
        priorities = [gap["priority"] for gap in report["research_gaps"]]
        self.assertEqual(priorities, ["high", "medium", "low"])

    def test_empty_and_unknown_page_input_does_not_invent_evidence(self):
        report = analyze_research_gaps({"pages": [{"page": None, "text": ""}]})
        self.assertEqual(report["contributions"], [])
        self.assertEqual(report["limitations"], [])
        self.assertEqual(report["future_work"], [])
        self.assertEqual(report["research_gaps"], [])
        self.assertEqual(report["summary_counts"]["high_priority_gaps"], 0)


class ResearchGapApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(research_api.app)

    def test_valid_pdf_returns_report_schema_and_health(self):
        pdf = _pdf_with_text([
            "Abstract",
            "We propose a novel method to improve robust classification.",
            "Limitations",
            "The method was only evaluated on one domain and does not generalize.",
            "Future Work",
            "We plan to evaluate the method on additional domains.",
        ])
        response = self.client.post("/api/gaps/analyze", files={"file": ("paper.pdf", pdf, "application/pdf")})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(
            set(payload),
            {"document_id", "filename", "page_count", "gap_note", "summary_counts",
             "contributions", "limitations", "future_work", "research_gaps"},
        )
        self.assertEqual(payload["filename"], "paper.pdf")
        self.assertEqual(payload["contributions"][0]["importance"], "high")
        self.assertEqual(self.client.get("/health").json()["status"], "ok")

    def test_optional_part_reports_are_accepted_as_multipart_json(self):
        pdf = _pdf_with_text([
            "Methods",
            "The method is reliable.",
            "The study uses a fixed threshold for classification.",
        ])
        response = self.client.post(
            "/api/gaps/analyze",
            files={"file": ("paper.pdf", pdf, "application/pdf")},
            data={
                "evidence_report": '{"claims":[{"text":"The method is reliable.","status":"insufficient_evidence","evidence":[],"source_page":1}]}',
                "reproducibility_report": '{"dimensions":[{"dimension":"hyperparameters","status":"missing","missing_items":["learning rate"],"evidence":[{"text":"The study uses a fixed threshold for classification.","page":1,"section":"Methods"}]}]}',
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            {gap["source_type"] for gap in response.json()["research_gaps"]},
            {"evidence_gap", "reproducibility_gap"},
        )

    def test_invalid_empty_corrupt_and_scanned_pdfs_are_rejected(self):
        invalid = self.client.post("/api/gaps/analyze", files={"file": ("paper.txt", b"no", "text/plain")})
        empty = self.client.post("/api/gaps/analyze", files={"file": ("paper.pdf", b"", "application/pdf")})
        corrupt = self.client.post("/api/gaps/analyze", files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
        scanned = self.client.post("/api/gaps/analyze", files={"file": ("scan.pdf", _pdf_with_text([]), "application/pdf")})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(empty.status_code, 400)
        self.assertIn(corrupt.status_code, (400, 422))
        self.assertEqual(scanned.status_code, 422)
        self.assertIn("OCR is not enabled", scanned.json()["detail"])

    def test_malformed_optional_report_is_rejected(self):
        response = self.client.post(
            "/api/gaps/analyze",
            files={"file": ("paper.pdf", _pdf_with_text(["A sentence from the paper."]), "application/pdf")},
            data={"evidence_report": "not-json"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("evidence_report must be valid JSON", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()

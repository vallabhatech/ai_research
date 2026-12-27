from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend import research_api
from backend.reproducibility_engine import (
    calculate_reproducibility_score,
    extract_artifacts,
)


def _pdf_with_text(lines: list[str]) -> bytes:
    content = bytearray(b"BT\n/F1 12 Tf\n50 750 Td\n")
    for line in lines:
        content.extend(f"({line.replace(chr(40), ' ').replace(chr(41), ' ')}) Tj\n0 -18 Td\n".encode("ascii", "replace"))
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
    xref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(data)


class ReproducibilityUnitTests(unittest.TestCase):
    def test_artifacts_extract_key_values_and_strip_urls(self):
        pages = [{"page": 3, "text": (
            "We use ImageNet and CIFAR-10. learning_rate = 1e-4, batch size 64, "
            "epochs = 50, AdamW optimizer, dropout 0.1, and cosine scheduler. "
            "Accuracy was 92 percent with 95% CI and standard deviation 1.2. "
            "We use PyTorch 2.1 on 2x NVIDIA A100 80GB and CUDA 12. "
            "Code is at https://github.com/org/project. Seed 42 and 5 independent runs."
        )}]
        artifacts = extract_artifacts(pages)
        self.assertIn("1e-4", " ".join(x["value"] for x in artifacts["hyperparameters"]))
        self.assertTrue(any("batch_size" in x["value"] for x in artifacts["hyperparameters"]))
        self.assertTrue(any("PyTorch" in x["value"] for x in artifacts["frameworks"]))
        self.assertTrue(any("A100" in x["value"] for x in artifacts["hardware"]))
        self.assertEqual(artifacts["repositories"][0]["value"], "https://github.com/org/project")

    def test_url_trailing_punctuation_is_removed_and_empty_text_is_safe(self):
        pages = [{"page": None, "text": "See https://github.com/org/repo)."}]
        artifacts = extract_artifacts(pages)
        self.assertEqual(artifacts["repositories"][0]["value"], "https://github.com/org/repo")
        self.assertEqual(extract_artifacts([{"page": None, "text": ""}])["datasets"], [])
        self.assertEqual(extract_artifacts([]), {
            "datasets": [], "metrics": [], "hyperparameters": [], "hardware": [],
            "frameworks": [], "repositories": [], "seeds_and_runs": [],
        })

    def test_scoring_and_band_boundaries(self):
        dims = [{"weight": 15, "status": "present"}, {"weight": 15, "status": "present"},
                {"weight": 12, "status": "partial"}]
        self.assertEqual(calculate_reproducibility_score(dims), 36.0)
        all_present = [{"weight": w, "status": "present"} for w in (15, 15, 12, 15, 12, 10, 11, 10)]
        all_missing = [{"weight": w, "status": "missing"} for w in (15, 15, 12, 15, 12, 10, 11, 10)]
        self.assertEqual(calculate_reproducibility_score(all_present), 100.0)
        self.assertEqual(calculate_reproducibility_score(all_missing), 0.0)


class ReproducibilityApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(research_api.app)

    def test_valid_pdf_returns_report(self):
        pdf = _pdf_with_text([
            "We use ImageNet with train, validation and test splits.",
            "We use a Transformer with 12 layers and learning_rate 1e-4.",
            "Code is available at https://github.com/org/paper.",
            "We train on PyTorch 2.1 using NVIDIA A100 80GB hardware.",
            "Accuracy and F1 are reported with standard deviation across 5 seeds.",
        ])
        response = self.client.post("/api/reproducibility/analyze", files={"file": ("paper.pdf", pdf, "application/pdf")})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(len(payload["dimensions"]), 8)
        self.assertEqual(set(payload["artifacts"]), {"datasets", "metrics", "hyperparameters", "hardware", "frameworks", "repositories", "seeds_and_runs"})

    def test_invalid_empty_malformed_and_scanned_uploads(self):
        invalid = self.client.post("/api/reproducibility/analyze", files={"file": ("paper.txt", b"text", "text/plain")})
        empty = self.client.post("/api/reproducibility/analyze", files={"file": ("paper.pdf", b"", "application/pdf")})
        malformed = self.client.post("/api/reproducibility/analyze", files={"file": ("paper.pdf", b"not pdf", "application/pdf")})
        blank = self.client.post("/api/reproducibility/analyze", files={"file": ("blank.pdf", _pdf_with_text([]), "application/pdf")})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(empty.status_code, 400)
        self.assertIn(malformed.status_code, (400, 422))
        self.assertEqual(blank.status_code, 422)

    def test_health_and_part_one_still_work(self):
        self.assertEqual(self.client.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()

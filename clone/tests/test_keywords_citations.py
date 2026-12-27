from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.keywords_citations import extract_citations, extract_keywords


class KeywordExtractionTests(unittest.TestCase):
    def test_extracts_author_keyword_and_index_terms_blocks(self):
        pages = [{"page": 1, "text": (
            "Abstract\nGraph neural networks use message passing.\n"
            "Keywords: graph neural networks; citation analysis, reproducible systems\n"
            "Index Terms: attention models, robust evaluation"
        )}]
        keywords = extract_keywords(pages)
        author_terms = {item["term"] for item in keywords if item["source"] == "author_listed"}
        self.assertIn("graph neural networks", author_terms)
        self.assertIn("citation analysis", author_terms)
        self.assertIn("attention models", author_terms)
        self.assertTrue(all(0 <= item["score"] <= 1 for item in keywords))
        self.assertTrue(all(item["first_page"] == 1 for item in keywords))

    def test_extracts_ranked_keyphrases_filters_boilerplate_and_is_deterministic(self):
        pages = [
            {"page": 1, "text": "Abstract\nGraph neural networks learn representations. Graph neural networks model citation networks."},
            {"page": 2, "text": "Methods\nGraph neural networks improve citation analysis. The paper presents methods and results."},
        ]
        first = extract_keywords(pages, top_n=8)
        self.assertEqual(first, extract_keywords(pages, top_n=8))
        self.assertTrue(any("graph neural networks" == item["term"] for item in first))
        self.assertNotIn("paper", {item["term"] for item in first})
        self.assertTrue(all(item["source"] == "extracted" for item in first))
        self.assertTrue(all(0 <= item["score"] <= 1 for item in first))

    def test_empty_and_malformed_text_are_safe(self):
        self.assertEqual(extract_keywords([]), [])
        self.assertEqual(extract_keywords([{"page": None, "text": "!!! \u2603"}]), [])


class CitationExtractionTests(unittest.TestCase):
    def test_counts_numeric_and_author_year_markers_and_parses_references(self):
        pages = [
            {"page": 2, "text": (
                "Introduction\nPrior work [1] and [2, 3] inform this method [1-4]. "
                "The transformer model (Vaswani & Shazeer, 2017) and later review (Smith et al., 2023) support it."
            )},
            {"page": 8, "text": (
                "References\n[1] Smith, J. A study of graphs. 2023.\n"
                "[2] Vaswani, A. Attention is all you need. 2017."
            )},
        ]
        report = extract_citations(pages)
        self.assertEqual(report["in_text_count"], 5)
        self.assertEqual(report["parsed_reference_count"], 2)
        self.assertEqual(report["top_cited_markers"][0], {"marker": "[1]", "count": 2})
        self.assertEqual(report["references"][0]["ref_id"], "[1]")
        self.assertEqual(report["references"][0]["year"], 2023)
        self.assertEqual(report["references"][0]["page"], 8)

    def test_malformed_markers_and_missing_references_do_not_fabricate_entries(self):
        report = extract_citations([{"page": 1, "text": "Body [abc] [1-] [2020] and (Smith et al., 20xx)."}])
        self.assertEqual(report["in_text_count"], 0)
        self.assertEqual(report["parsed_reference_count"], 0)
        self.assertEqual(report["references"], [])
        self.assertEqual(report["top_cited_markers"], [])


if __name__ == "__main__":
    unittest.main()

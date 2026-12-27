from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pdf_analysis import _infer_title, detect_sections, identify_research_gaps
from src.qa import answer_from_document
from src.summarization import SummaryConfig, generate_summary
from src.text import clean_text, select_summary_sentences, split_sentences
from src.training import _SentenceDataset


class TextTests(unittest.TestCase):
    def test_split_and_normalize(self):
        text = "  Transformers improve language modeling.\n\nThey are widely used in research.  "
        self.assertEqual(len(split_sentences(clean_text(text))), 2)

    def test_extractive_summary_is_ordered_and_bounded(self):
        text = ("A transformer encoder represents contextual information. "
                "Researchers evaluate models on several datasets. "
                "The evaluation reports accuracy and robustness across tasks.")
        selected = select_summary_sentences(text, max_sentences=2)
        self.assertGreaterEqual(len(selected), 1)
        self.assertLessEqual(len(selected), 2)
        result = generate_summary(text, SummaryConfig(max_sentences=2))
        self.assertTrue(result["summary"])
        self.assertEqual(result["method"], "extractive")


class PaperTests(unittest.TestCase):
    def test_section_detection(self):
        pages = [{"page": 1, "text": "Abstract\nThis paper proposes a method.\n1 Introduction\nThis is the introduction with enough text."}]
        sections = detect_sections(pages)
        self.assertIn("abstract", sections)
        self.assertIn("introduction", sections)

    def test_generic_pdf_metadata_does_not_hide_the_document_title(self):
        self.assertEqual(_infer_title("untitled", "A Real Research Paper Title\nAbstract\nText"), "A Real Research Paper Title")

    def test_article_sentence_dataset_uses_local_offsets(self):
        dataset = _SentenceDataset([(["a", "b"], [1.0, 0.0]), (["c"], [1.0])])
        self.assertEqual(len(dataset), 3)
        self.assertEqual(dataset[0], ("a", 1.0))
        self.assertEqual(dataset[2], ("c", 1.0))

    def test_gap_types_are_separated(self):
        analysis = {"author_stated_limitations": [{"text": "The dataset is limited.", "page": 2}],
                    "author_stated_future_work": [], "research_problem_evidence": []}
        gaps = identify_research_gaps(analysis)
        self.assertEqual(gaps["author_stated_gaps"][0]["type"], "author-stated limitation")
        self.assertIn("not a proven research gap", gaps["ai_suggested_opportunities"][0]["confidence"])

    def test_qa_returns_page_citations(self):
        pages = [{"page": 3, "text": "The proposed model uses transformer encoders for document classification."}]
        result = answer_from_document("Which encoders does the model use?", pages)
        self.assertTrue(result["grounded"])
        self.assertEqual(result["sources"][0]["page"], 3)


if __name__ == "__main__":
    unittest.main()

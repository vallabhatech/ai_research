from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.dataset_loader import DatasetError, FIXTURE_PATH, load_local_dataset, load_source
from evaluation.metrics import calculate_rouge, factual_consistency
from evaluation.summarizers import summarize


class TextRankTests(unittest.TestCase):
    def test_textrank_returns_bounded_summary_and_measurements(self):
        text = (
            "Researchers developed a graph model for scientific papers. "
            "The model connects related studies using citation links. "
            "Experiments evaluated the method on two public datasets. "
            "Results showed improved retrieval accuracy over the baseline."
        )
        result = summarize(text, method="extractive", max_sentences=2)
        self.assertTrue(result.summary_text)
        self.assertLessEqual(len(result.summary_text.split(". ")), 2)
        self.assertGreaterEqual(result.latency_ms, 0)
        self.assertGreaterEqual(result.peak_memory_mb, 0)
        self.assertEqual(result.status, "executed")

    def test_textrank_handles_short_empty_and_invalid_sentence_limit(self):
        short = summarize("A concise input.", method="extractive")
        self.assertEqual(short.summary_text, "A concise input.")
        empty = summarize("", method="extractive")
        self.assertEqual(empty.summary_text, "")
        self.assertGreaterEqual(empty.latency_ms, 0)
        with self.assertRaises(ValueError):
            summarize("Some text.", method="extractive", max_sentences=0)

    def test_abstractive_method_is_explicitly_skipped_without_opt_in(self):
        result = summarize("A sufficiently long input sentence for a model summary.", method="abstractive")
        self.assertEqual(result.status, "skipped")
        self.assertIn("enable", result.skip_reason.lower())

    def test_hybrid_without_transformer_has_explicit_extractive_fallback(self):
        result = summarize(
            "Researchers developed a graph model for papers. The graph model ranks related studies. "
            "The method uses citation links to improve discovery.",
            method="hybrid",
        )
        self.assertEqual(result.status, "fallback")
        self.assertEqual(result.method_name, "hybrid_extractive_fallback")


class RougeTests(unittest.TestCase):
    def test_identical_and_disjoint_text(self):
        self.assertEqual(calculate_rouge("alpha beta gamma", "alpha beta gamma")["rouge1"]["f1"], 1.0)
        self.assertEqual(calculate_rouge("alpha beta", "delta epsilon")["rouge1"]["f1"], 0.0)

    def test_partial_overlap_precision_recall_and_f1(self):
        scores = calculate_rouge("alpha beta", "alpha gamma")
        self.assertEqual(scores["rouge1"], {"precision": 0.5, "recall": 0.5, "f1": 0.5})


class FactualConsistencyTests(unittest.TestCase):
    def test_source_grounded_summary_scores_above_fabricated_numbers_and_entities(self):
        source = (
            "The study enrolled 120 adults at three clinics. Participants received treatment for eight weeks. "
            "Results showed a 15 percent reduction in reported symptoms."
        )
        grounded = "The study treated 120 adults for eight weeks and reported a 15 percent symptom reduction."
        fabricated = "The study treated 900 children on Mars for eight weeks and reported a 95 percent reduction."
        self.assertGreater(
            factual_consistency(source, grounded)["heuristic_factual_consistency"],
            factual_consistency(source, fabricated)["heuristic_factual_consistency"],
        )

    def test_empty_source_and_summary_are_safe(self):
        result = factual_consistency("", "")
        self.assertEqual(result["heuristic_factual_consistency"], 0.0)
        self.assertEqual(result["compression_ratio"], 0.0)
        self.assertEqual(result["novel_ngram_ratio"], 0.0)


class DatasetLoaderTests(unittest.TestCase):
    def test_loads_six_labeled_fixture_records(self):
        papers, source, is_fixture = load_source("fixture", limit=10)
        self.assertEqual(len(papers), 6)
        self.assertEqual(source, "fixture")
        self.assertTrue(is_fixture)
        self.assertEqual(sum(paper["source"] == "arxiv" for paper in papers), 3)
        self.assertEqual(sum(paper["source"] == "pubmed" for paper in papers), 3)

    def test_rejects_malformed_jsonl_with_line_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "malformed.jsonl"
            valid_row = FIXTURE_PATH.read_text(encoding="utf-8").splitlines()[0]
            path.write_text(f"{valid_row}\n{{not-json}}\n", encoding="utf-8")
            with self.assertRaisesRegex(DatasetError, "line 2"):
                load_local_dataset(path)

    def test_loads_schema_valid_csv(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "papers.csv"
            path.write_text(
                "id,source,title,article,reference_summary\n"
                '"local-1","pubmed","Example","Article text.","Reference text."\n',
                encoding="utf-8",
            )
            papers = load_local_dataset(path)
            self.assertEqual(papers[0]["id"], "local-1")
            self.assertEqual(papers[0]["source"], "pubmed")


class RunnerIntegrationTests(unittest.TestCase):
    def test_cli_writes_fixture_json_csv_and_markdown(self):
        with tempfile.TemporaryDirectory() as temporary:
            subprocess.run(
                [
                    sys.executable, "-m", "evaluation.run_ablation",
                    "--source", "fixture", "--methods", "extractive,hybrid",
                    "--output-dir", temporary,
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
            json_path = Path(temporary) / "ablation_results.json"
            csv_path = Path(temporary) / "ablation_summary.csv"
            report_path = Path(temporary) / "ablation_report.md"
            self.assertTrue(json_path.is_file())
            self.assertTrue(csv_path.is_file())
            self.assertTrue(report_path.is_file())

            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertTrue(payload["is_fixture_data"])
            self.assertEqual(payload["dataset"]["paper_count"], 6)
            self.assertEqual(len(payload["runs"]), 12)
            self.assertEqual(
                payload["aggregate_by_method"]["hybrid"]["method_names"],
                ["hybrid_extractive_fallback"],
            )
            for aggregate in payload["aggregate_by_method"].values():
                rouge_summary = aggregate["metrics"]["rouge1_f1"]
                self.assertEqual(rouge_summary["count"], 6)
                self.assertTrue(math.isfinite(rouge_summary["mean"]))
                self.assertTrue(math.isfinite(rouge_summary["std"]))
            for run in payload["runs"]:
                if run["status"] in {"executed", "fallback"}:
                    self.assertTrue(math.isfinite(run["metrics"]["rouge1"]["f1"]))
                    self.assertTrue(math.isfinite(run["metrics"]["heuristic_factual_consistency"]))

            with csv_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 12)
            report = report_path.read_text(encoding="utf-8")
            self.assertIn("Fixture smoke test", report)
            self.assertIn("is_fixture_data: true", report)


if __name__ == "__main__":
    unittest.main()

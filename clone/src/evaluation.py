"""Reproducible text-generation evaluation and result export."""

from __future__ import annotations

import csv
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


def calculate_metrics(predictions: Sequence[str], references: Sequence[str], include_bertscore: bool = False) -> dict:
    if len(predictions) != len(references):
        raise ValueError("predictions and references must have the same length")
    if not predictions:
        raise ValueError("at least one prediction/reference pair is required")
    try:
        from rouge_score import rouge_scorer
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Install rouge-score to calculate ROUGE metrics.") from exc
    scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeL"], use_stemmer=True)
    totals = {name: 0.0 for name in ("rouge1", "rouge2", "rougeL")}
    for prediction, reference in zip(predictions, references):
        scores = scorer.score(reference, prediction)
        for name in totals:
            totals[name] += scores[name].fmeasure
    metrics = {f"{name}_f1": round(value / len(predictions), 6) for name, value in totals.items()}
    try:
        from nltk.translate.meteor_score import meteor_score
        meteor = [meteor_score([ref.split()], pred.split()) for pred, ref in zip(predictions, references)]
        metrics["meteor"] = round(sum(meteor) / len(meteor), 6)
    except (ImportError, LookupError, ValueError):
        metrics["meteor"] = None
        metrics["meteor_note"] = "Not computed: NLTK/WordNet resources are unavailable."
    if include_bertscore:
        try:
            from bert_score import score as bert_score
            precision, recall, f1 = bert_score(list(predictions), list(references), lang="en", verbose=False)
            metrics["bertscore_precision"] = round(float(precision.mean().item()), 6)
            metrics["bertscore_recall"] = round(float(recall.mean().item()), 6)
            metrics["bertscore_f1"] = round(float(f1.mean().item()), 6)
        except Exception as exc:
            metrics["bertscore_precision"] = None
            metrics["bertscore_recall"] = None
            metrics["bertscore_f1"] = None
            metrics["bertscore_note"] = f"Not computed: optional BERTScore failed ({type(exc).__name__})."
    else:
        metrics["bertscore_f1"] = None
        metrics["bertscore_note"] = "Not requested; enable --bertscore for this additional model download."
    return metrics


def build_experiment_record(predictions: Sequence[str], references: Sequence[str], *,
                            model_name: str, dataset: str, split: str,
                            seed: int, hardware: str, config: dict,
                            elapsed_seconds: float, include_bertscore: bool = False) -> dict:
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": model_name,
        "dataset": dataset,
        "split": split,
        "sample_count": len(predictions),
        "seed": seed,
        "hardware": hardware,
        "python_version": platform.python_version(),
        "configuration": config,
        "elapsed_seconds": round(elapsed_seconds, 4),
        "latency_seconds_per_sample": round(elapsed_seconds / len(predictions), 6),
        "package_versions": _package_versions(),
        "metrics": calculate_metrics(predictions, references, include_bertscore=include_bertscore),
        "status": "executed in this run",
    }


def _package_versions() -> dict[str, str | None]:
    from importlib.metadata import PackageNotFoundError, version
    versions = {}
    for package in ("torch", "transformers", "datasets", "rouge-score", "nltk", "bert-score"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def export_results(record: dict, output_dir: str | Path) -> tuple[Path, Path]:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = directory / f"evaluation-{stamp}.json"
    csv_path = directory / f"evaluation-{stamp}.csv"
    json_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["model", "dataset", "split", "sample_count", "seed",
                                                       "elapsed_seconds", "status", "metrics"])
        writer.writeheader()
        row = {key: record.get(key) for key in writer.fieldnames}
        row["metrics"] = json.dumps(record.get("metrics", {}), sort_keys=True)
        writer.writerow(row)
    return json_path, csv_path

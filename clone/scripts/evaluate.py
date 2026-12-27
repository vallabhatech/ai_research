#!/usr/bin/env python3
"""Run a bounded evaluation against a selected Hugging Face dataset split."""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.evaluation import build_experiment_record, export_results
from src.summarization import SummaryConfig, generate_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["cnn_dailymail", "gigaword"], required=True)
    parser.add_argument("--model", choices=["extractive", "transformer-extractive", "distilbart", "bart-large", "flan-t5-small"], default="extractive")
    parser.add_argument("--split", choices=["validation", "test"], default="test")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--encoder-model", default="sentence-transformers/all-MiniLM-L6-v2")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--bertscore", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100:
        parser.error("--samples must be between 1 and 100 for controlled runs.")

    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit("Install clone/requirements.txt to load evaluation datasets.") from exc

    random.seed(args.seed)
    if args.dataset == "cnn_dailymail":
        rows = load_dataset("cnn_dailymail", "3.0.0", split=f"{args.split}[:{args.samples}]")
        source_key, reference_key = "article", "highlights"
        dataset_config = "3.0.0"
    else:
        rows = load_dataset("gigaword", split=f"{args.split}[:{args.samples}]")
        source_key, reference_key = "document", "summary"
        dataset_config = "default"

    model_ids = {
        "extractive": ("extractive", None),
        "transformer-extractive": ("transformer-extractive", args.encoder_model),
        "distilbart": ("abstractive", "sshleifer/distilbart-cnn-12-6"),
        "bart-large": ("abstractive", "facebook/bart-large-cnn"),
        "flan-t5-small": ("abstractive", "google/flan-t5-small"),
    }
    method, model_name = model_ids[args.model]
    predictions, references = [], []
    started = time.perf_counter()
    for row in rows:
        result = generate_summary(
            row[source_key],
            SummaryConfig(method=method, model_name=model_name, checkpoint_path=args.checkpoint)
        )
        predictions.append(result["summary"])
        references.append(row[reference_key])
    elapsed = time.perf_counter() - started

    try:
        import torch
        hardware = "CUDA" if torch.cuda.is_available() else "CPU"
    except ImportError:
        hardware = "CPU"
    record = build_experiment_record(
        predictions, references, model_name=model_name or "lexical-extractive-baseline",
        dataset=args.dataset, split=args.split, seed=args.seed, hardware=hardware,
        config={"method": method, "samples": args.samples, "checkpoint": args.checkpoint,
                "dataset_config": dataset_config},
        elapsed_seconds=elapsed, include_bertscore=args.bertscore
    )
    json_path, csv_path = export_results(record, args.output_dir)
    print(f"Experiment completed: {json_path}\nCSV: {csv_path}")
    print(f"Metrics: {record['metrics']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

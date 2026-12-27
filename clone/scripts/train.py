#!/usr/bin/env python3
"""Fine-tune a sentence-level extractive summarizer on a bounded HF dataset slice."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.training import train_extractive  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["cnn_dailymail", "gigaword"], required=True)
    parser.add_argument("--model", default="bert-base-uncased", help="Any compatible Hugging Face AutoModel encoder ID")
    parser.add_argument("--split", default="train")
    parser.add_argument("--examples", type=int, default=500)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "checkpoints" / "experiment")
    args = parser.parse_args()
    if not 10 <= args.examples <= 100_000:
        parser.error("--examples must be between 10 and 100000")
    if not 1 <= args.epochs <= 20:
        parser.error("--epochs must be between 1 and 20")
    if not 1 <= args.batch_size <= 128:
        parser.error("--batch-size must be between 1 and 128")
    result = train_extractive(dataset_name=args.dataset, model_name=args.model, split=args.split,
        max_examples=args.examples, epochs=args.epochs, batch_size=args.batch_size,
        learning_rate=args.learning_rate, seed=args.seed, output_dir=str(args.output_dir))
    print(f"Training metadata: {result['checkpoint']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

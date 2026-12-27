#!/usr/bin/env python3
"""Summarize a text file with the local baseline or a lazily loaded transformer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.summarization import SummaryConfig, generate_summary  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 text file to summarize")
    parser.add_argument("--method", choices=["extractive", "transformer-extractive", "abstractive"], default="extractive")
    parser.add_argument("--model", default=None, help="Hugging Face model ID for a transformer backend")
    parser.add_argument("--checkpoint", default=None, help="Optional trained sentence-ranker checkpoint")
    parser.add_argument("--max-sentences", type=int, default=5)
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path")
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Input file does not exist: {args.input}")
    result = generate_summary(args.input.read_text(encoding="utf-8"), SummaryConfig(
        method=args.method, model_name=args.model, checkpoint_path=args.checkpoint, max_sentences=args.max_sentences))
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

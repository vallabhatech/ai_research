#!/usr/bin/env python3
"""Evaluate claim verification predictions against manually reviewed JSONL labels."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.claim_evaluation import evaluate_claim_predictions  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True, help="JSON API response object or array")
    parser.add_argument("--annotations", type=Path, required=True, help="One manually labeled JSON object per line")
    args = parser.parse_args()

    try:
        loaded_predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
        documents = loaded_predictions if isinstance(loaded_predictions, list) else [loaded_predictions]
        annotations = [
            json.loads(line)
            for line in args.annotations.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        result = evaluate_claim_predictions(documents, annotations)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

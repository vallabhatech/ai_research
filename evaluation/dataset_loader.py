"""Load local scientific summary pairs or bounded Hugging Face samples."""

from __future__ import annotations

import csv
import itertools
import json
from pathlib import Path
from typing import Any

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_papers.jsonl"
_REQUIRED_FIELDS = ("id", "source", "title", "article", "reference_summary")
_VALID_SOURCES = {"arxiv", "pubmed"}


class DatasetError(ValueError):
    """Raised when a requested dataset cannot be loaded or validated."""


def _validate_record(record: Any, location: str) -> dict[str, str]:
    if not isinstance(record, dict):
        raise DatasetError(f"{location}: each paper must be a JSON object or CSV row.")
    missing = [field for field in _REQUIRED_FIELDS if field not in record]
    if missing:
        raise DatasetError(f"{location}: missing required fields: {', '.join(missing)}.")
    normalized = {}
    for field in _REQUIRED_FIELDS:
        value = record[field]
        if not isinstance(value, str) or not value.strip():
            raise DatasetError(f"{location}: field '{field}' must be a non-empty string.")
        normalized[field] = value.strip()
    normalized["source"] = normalized["source"].casefold()
    if normalized["source"] not in _VALID_SOURCES:
        raise DatasetError(f"{location}: source must be 'arxiv' or 'pubmed'.")
    return normalized


def load_local_dataset(path: str | Path, limit: int | None = None) -> list[dict[str, str]]:
    """Read schema-validated JSONL or CSV records from a local path."""
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise DatasetError(f"Dataset file does not exist: {dataset_path}")
    suffix = dataset_path.suffix.casefold()
    records: list[dict[str, str]] = []
    try:
        if suffix in {".jsonl", ".ndjson"}:
            with dataset_path.open(encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    if not line.strip():
                        continue
                    try:
                        raw = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise DatasetError(f"{dataset_path}: malformed JSON on line {line_number}: {exc.msg}.") from exc
                    records.append(_validate_record(raw, f"{dataset_path}, line {line_number}"))
                    if limit is not None and len(records) >= limit:
                        break
        elif suffix == ".csv":
            with dataset_path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                missing = [field for field in _REQUIRED_FIELDS if field not in (reader.fieldnames or [])]
                if missing:
                    raise DatasetError(f"{dataset_path}: CSV header is missing required fields: {', '.join(missing)}.")
                for row_number, raw in enumerate(reader, start=2):
                    records.append(_validate_record(raw, f"{dataset_path}, row {row_number}"))
                    if limit is not None and len(records) >= limit:
                        break
        else:
            raise DatasetError("Dataset path must end in .jsonl, .ndjson, or .csv.")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"Dataset file is not valid UTF-8: {dataset_path}") from exc
    if not records:
        raise DatasetError(f"Dataset file contains no usable records: {dataset_path}")
    return records


def load_source(source: str, limit: int = 10) -> tuple[list[dict[str, str]], str, bool]:
    """Load fixture or the first `limit` records of a scientific_papers HF split."""
    if limit < 1:
        raise DatasetError("limit must be at least 1.")
    if source == "fixture":
        papers = load_local_dataset(FIXTURE_PATH, limit=limit)
        return papers, "fixture", True
    if source not in _VALID_SOURCES:
        raise DatasetError("source must be one of: fixture, arxiv, pubmed.")
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise DatasetError(
            "The optional 'datasets' package is required for arXiv/PubMed sources. "
            "Install it with: pip install datasets"
        ) from exc
    try:
        stream = load_dataset("scientific_papers", source, split="test", streaming=True)
        papers = []
        for index, row in enumerate(itertools.islice(stream, limit), start=1):
            article = row.get("article")
            abstract = row.get("abstract")
            if not isinstance(article, str) or not article.strip():
                raise DatasetError(f"scientific_papers {source} record {index} has no article text.")
            if not isinstance(abstract, str) or not abstract.strip():
                raise DatasetError(f"scientific_papers {source} record {index} has no reference abstract.")
            identifier = row.get("id")
            record_id = str(identifier).strip() if identifier is not None else f"{source}-{index:06d}"
            title = row.get("title")
            papers.append(_validate_record({
                "id": record_id,
                "source": source,
                "title": str(title).strip() if title else f"Dataset record {record_id}",
                "article": article,
                "reference_summary": abstract,
            }, f"scientific_papers {source} record {index}"))
    except DatasetError:
        raise
    except Exception as exc:
        raise DatasetError(
            f"Could not stream the Hugging Face scientific_papers {source} test split "
            f"({type(exc).__name__}). Check datasets installation and network access."
        ) from exc
    if not papers:
        raise DatasetError(f"The scientific_papers {source} test split returned no records.")
    return papers, source, False

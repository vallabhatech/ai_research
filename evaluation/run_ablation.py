"""Run a reproducible extractive/abstractive/hybrid summarization ablation."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import shlex
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from evaluation.dataset_loader import DatasetError, FIXTURE_PATH, load_local_dataset, load_source
from evaluation.metrics import calculate_bertscore, calculate_pair_metrics
from evaluation.summarizers import SummaryResult, summarize

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "results"
_METHODS = ("extractive", "abstractive", "hybrid")
_METRIC_NAMES = tuple(
    f"{name}_{part}"
    for name in ("rouge1", "rouge2", "rougeL")
    for part in ("precision", "recall", "f1")
) + (
    "heuristic_factual_consistency", "token_coverage",
    "sentence_lexical_coverage", "number_preservation", "entity_preservation",
    "compression_ratio", "novel_ngram_ratio", "bertscore_precision", "bertscore_recall",
    "bertscore_f1", "latency_ms", "peak_memory_mb",
)


def _arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-path", type=Path, help="Local JSONL/CSV paper-summary pairs; overrides --source.")
    parser.add_argument("--source", choices=("fixture", "arxiv", "pubmed"), default="fixture")
    parser.add_argument("--limit", type=int, default=10, help="Maximum papers to load.")
    parser.add_argument(
        "--methods", "--mode", dest="methods", default="all",
        help="Comma-separated extractive,abstractive,hybrid, or all (alias: --mode).",
    )
    parser.add_argument("--model-name", default="t5-small", help="Hugging Face BART/T5 model ID for opt-in inference.")
    parser.add_argument("--enable-transformers", action="store_true", help="Opt in to CPU transformer inference and model downloads.")
    parser.add_argument("--enable-bertscore", action="store_true", help="Opt in to BERTScore and its model download.")
    parser.add_argument("--dry-run", action="store_true", help="Load and validate data, then write artifacts without inference or scores.")
    parser.add_argument("--max-sentences", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be at least 1.")
    if args.max_sentences < 1:
        parser.error("--max-sentences must be at least 1.")
    requested = [part.strip().casefold() for part in args.methods.split(",") if part.strip()]
    if requested == ["all"]:
        args.methods = list(_METHODS)
    elif not requested or any(method not in _METHODS for method in requested) or len(set(requested)) != len(requested):
        parser.error("--methods must be 'all' or a comma-separated list of extractive,abstractive,hybrid (without duplicates).")
    else:
        args.methods = requested
    return args


def _load_papers(args: argparse.Namespace) -> tuple[list[dict[str, str]], str, bool]:
    if args.dataset_path:
        papers = load_local_dataset(args.dataset_path, limit=args.limit)
        is_fixture = args.dataset_path.resolve() == FIXTURE_PATH.resolve()
        source_label = (
            "bundled local sample fixture (not arXiv/PubMed benchmark data)"
            if is_fixture else f"local file: {args.dataset_path.resolve()}"
        )
        return papers, source_label, is_fixture
    papers, source, is_fixture = load_source(args.source, limit=args.limit)
    source_label = (
        "bundled local sample fixture (not arXiv/PubMed benchmark data)"
        if is_fixture else f"Hugging Face scientific_papers/{source} test split"
    )
    return papers, source_label, is_fixture


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _system_note() -> dict[str, Any]:
    ram_total_gb = None
    try:
        import psutil
        ram_total_gb = round(psutil.virtual_memory().total / (1024 ** 3), 2)
    except ImportError:
        if os.name == "nt":
            try:
                import ctypes

                class MemoryStatus(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]

                status = MemoryStatus()
                status.dwLength = ctypes.sizeof(status)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                    ram_total_gb = round(status.ullTotalPhys / (1024 ** 3), 2)
            except (AttributeError, OSError):
                ram_total_gb = None
    return {
        "platform": platform.platform(),
        "processor": platform.processor() or "unspecified CPU",
        "logical_cpu_count": os.cpu_count(),
        "total_ram_gb": ram_total_gb,
        "memory_note": (
            "peak_memory_mb is Python tracemalloc peak delta; native framework, OS, and GPU allocations are not included."
        ),
    }


def _package_versions() -> dict[str, str | None]:
    packages = ("torch", "transformers", "datasets", "rouge-score", "bert-score", "nltk")
    result = {}
    for package in packages:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def _empty_metrics(reason: str) -> dict[str, Any]:
    return {
        **{name: {"precision": None, "recall": None, "f1": None} for name in ("rouge1", "rouge2", "rougeL")},
        "heuristic_factual_consistency": None,
        "token_coverage": None,
        "sentence_lexical_coverage": None,
        "number_preservation": None,
        "entity_preservation": None,
        "compression_ratio": None,
        "novel_ngram_ratio": None,
        "bertscore_precision": None,
        "bertscore_recall": None,
        "bertscore_f1": None,
        "bertscore_note": reason,
    }


def _run_one(
    paper: dict[str, str],
    method: str,
    model_name: str,
    max_sentences: int,
    enable_transformers: bool,
    dry_run: bool,
) -> dict[str, Any]:
    if dry_run:
        result = SummaryResult("", 0.0, 0.0, method, None, "dry_run", "Inference skipped by --dry-run.")
        metrics = _empty_metrics("Not computed during --dry-run.")
    else:
        result = summarize(
            paper["article"],
            max_sentences=max_sentences,
            method=method,
            model_name=model_name,
            enable_transformers=enable_transformers,
        )
        metrics = (
            calculate_pair_metrics(paper["article"], paper["reference_summary"], result.summary_text)
            if result.status in {"executed", "fallback"}
            else _empty_metrics(result.skip_reason or "Summary method was not executed.")
        )
        metrics["latency_ms"] = result.latency_ms
        metrics["peak_memory_mb"] = result.peak_memory_mb
    return {
        "paper_id": paper["id"],
        "source": paper["source"],
        "title": paper["title"],
        "requested_method": method,
        "method_name": result.method_name,
        "model_id": result.model_id,
        "status": result.status,
        "skip_reason": result.skip_reason,
        "summary_text": result.summary_text,
        "reference_summary": paper["reference_summary"],
        "metrics": metrics,
        "latency_ms": result.latency_ms,
        "peak_memory_mb": result.peak_memory_mb,
        "papers_per_min": round(60000 / result.latency_ms, 6) if result.latency_ms > 0 else None,
    }


def _with_bertscore(runs: list[dict[str, Any]], enabled: bool) -> str | None:
    eligible = [run for run in runs if run["status"] in {"executed", "fallback"}]
    if not eligible:
        note = "No generated summaries available for BERTScore."
        for run in runs:
            run["metrics"]["bertscore_note"] = note
        return note
    scores, note = calculate_bertscore(
        [run["summary_text"] for run in eligible],
        [run["reference_summary"] for run in eligible],
        enabled=enabled,
    )
    for run, score in zip(eligible, scores):
        run["metrics"].update({
            "bertscore_precision": score["precision"],
            "bertscore_recall": score["recall"],
            "bertscore_f1": score["f1"],
            "bertscore_note": note,
        })
    for run in runs:
        if run not in eligible:
            run["metrics"]["bertscore_note"] = note or "Summary was not generated."
    return note


def _aggregates(runs: list[dict[str, Any]], methods: list[str]) -> dict[str, Any]:
    result = {}
    for method in methods:
        method_runs = [run for run in runs if run["requested_method"] == method]
        completed = [run for run in method_runs if run["status"] in {"executed", "fallback"}]
        metric_aggregates = {}
        for name in _METRIC_NAMES:
            values = []
            for run in completed:
                if name.startswith(("rouge1_", "rouge2_", "rougeL_")):
                    metric, part = name.rsplit("_", 1)
                    value = run["metrics"].get(metric, {}).get(part)
                else:
                    value = run["metrics"].get(name)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    values.append(float(value))
            if values:
                metric_aggregates[name] = {
                    "mean": round(statistics.mean(values), 6),
                    "std": round(statistics.pstdev(values), 6),
                    "count": len(values),
                }
            else:
                metric_aggregates[name] = {"mean": None, "std": None, "count": 0}
        elapsed_ms = sum(run["latency_ms"] for run in completed)
        status_counts = {status: sum(run["status"] == status for run in method_runs)
                         for status in ("executed", "fallback", "skipped", "dry_run")}
        actual_methods = sorted({run["method_name"] for run in method_runs})
        result[method] = {
            "method_names": actual_methods,
            "paper_count": len(method_runs),
            "completed_count": len(completed),
            "status_counts": status_counts,
            "throughput_papers_per_min": round(len(completed) * 60000 / elapsed_ms, 6) if elapsed_ms else None,
            "metrics": metric_aggregates,
        }
    return result


def _format_metric(aggregate: dict[str, Any], name: str, digits: int = 4) -> str:
    metric = aggregate["metrics"][name]
    value = metric["mean"]
    if value is None:
        return "N/A"
    return f"{value:.{digits}f} ± {metric['std']:.{digits}f}"


def _markdown_report(payload: dict[str, Any]) -> str:
    source = payload["dataset"]
    label = "Fixture smoke test" if payload["is_fixture_data"] else "Dataset evaluation"
    lines = [
        f"# {label}: Summarization Ablation",
        "",
        f"- **Created:** {payload['created_at']}",
        f"- **Data source:** {source['source_label']}",
        f"- is_fixture_data: {str(payload['is_fixture_data']).lower()}",
        f"- **Papers loaded:** {source['paper_count']}",
        f"- **Git commit:** {payload['git_commit'] or 'unavailable'}",
        f"- **Run mode:** {'dry run (no scores computed)' if payload['config']['dry_run'] else 'executed inference'}",
        "- **Factual consistency:** heuristic source-groundedness proxy; not factual verification.",
        "- **Peak memory:** Python tracemalloc peak delta; does not include native framework allocations.",
        "",
        "## Aggregate results",
        "",
        "Table entries are mean ± population standard deviation over completed papers.",
        "",
        "| Requested method | Actual implementation | ROUGE-1 F1 (mean ± std) | ROUGE-2 F1 (mean ± std) | ROUGE-L F1 (mean ± std) | BERTScore F1 (mean ± std) | Heuristic groundedness (mean ± std) | Compression (mean ± std) | Novel bigrams (mean ± std) | Latency ms/paper (mean ± std) | Peak Python MB (mean ± std) | Papers/min | Status |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    aggregates = payload["aggregate_by_method"]
    for method, aggregate in aggregates.items():
        names = ", ".join(aggregate["method_names"])
        statuses = ", ".join(f"{key}={value}" for key, value in aggregate["status_counts"].items() if value)
        throughput = aggregate["throughput_papers_per_min"]
        lines.append(
            f"| {method} | {names} | {_format_metric(aggregate, 'rouge1_f1')} "
            f"| {_format_metric(aggregate, 'rouge2_f1')} | {_format_metric(aggregate, 'rougeL_f1')} "
            f"| {_format_metric(aggregate, 'bertscore_f1')} | {_format_metric(aggregate, 'heuristic_factual_consistency')} "
            f"| {_format_metric(aggregate, 'compression_ratio')} | {_format_metric(aggregate, 'novel_ngram_ratio')} "
            f"| {_format_metric(aggregate, 'latency_ms', 2)} | {_format_metric(aggregate, 'peak_memory_mb', 4)} "
            f"| {'N/A' if throughput is None else f'{throughput:.2f}'} | {statuses or 'no inference'} |"
        )

    baseline = aggregates.get("extractive", {}).get("metrics", {})
    lines.extend(["", "## Ablation deltas vs. extractive baseline", ""])
    lines.append("Positive values indicate a higher metric; they do not imply scientific superiority.")
    lines.append("")
    lines.append("| Method | ROUGE-1 F1 delta | Heuristic groundedness delta |")
    lines.append("|---|---:|---:|")
    for method, aggregate in aggregates.items():
        if method == "extractive":
            continue
        deltas = []
        for metric in ("rouge1_f1", "heuristic_factual_consistency"):
            method_value = aggregate["metrics"][metric]["mean"]
            baseline_value = baseline.get(metric, {}).get("mean")
            deltas.append(
                "N/A" if method_value is None or baseline_value is None
                else f"{method_value - baseline_value:+.4f}"
            )
        lines.append(f"| {method} | {deltas[0]} | {deltas[1]} |")

    lines.extend([
        "",
        "## Limitations",
        "",
        "- Fixture rows are local illustrative samples and are not arXiv or PubMed benchmark data.",
        "- BART/T5 summaries are skipped unless `--enable-transformers` is supplied and dependencies plus model weights are available.",
        "- A hybrid run without a working transformer uses the clearly labeled `hybrid_extractive_fallback`.",
        "- BERTScore is null unless requested and successfully computed; metric/model failures are reported in JSON.",
        "- The source-groundedness metric is a lexical heuristic and cannot establish factual entailment.",
        "",
        "## Reproduction command",
        "",
        "```powershell",
        payload["reproduction_command"],
        "```",
        "",
        "Per-paper records, including measured summaries and metric values, are in `ablation_results.json`.",
        "This report contains only values computed during this run; unavailable metrics are shown as N/A.",
        "",
    ])
    return "\n".join(lines)


def _write_outputs(payload: dict[str, Any], output_dir: Path) -> tuple[Path, Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "ablation_results.json"
    csv_path = output_dir / "ablation_summary.csv"
    markdown_path = output_dir / "ablation_report.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    fieldnames = [
        "paper_id", "source", "title", "requested_method", "method_name", "model_id", "status", "skip_reason",
        *[f"{name}_{part}" for name in ("rouge1", "rouge2", "rougeL") for part in ("precision", "recall", "f1")],
        "bertscore_precision", "bertscore_recall", "bertscore_f1", "heuristic_factual_consistency",
        "token_coverage", "sentence_lexical_coverage", "number_preservation", "entity_preservation",
        "compression_ratio", "novel_ngram_ratio", "latency_ms", "peak_memory_mb", "papers_per_min",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for run in payload["runs"]:
            row = {key: run.get(key) for key in fieldnames}
            for metric in ("rouge1", "rouge2", "rougeL"):
                for part in ("precision", "recall", "f1"):
                    row[f"{metric}_{part}"] = run["metrics"][metric][part]
            row.update({name: run["metrics"].get(name) for name in fieldnames if name in run["metrics"]})
            writer.writerow(row)
    markdown_path.write_text(_markdown_report(payload), encoding="utf-8")
    return json_path, csv_path, markdown_path


def run(args: argparse.Namespace) -> dict[str, Any]:
    papers, source_label, is_fixture = _load_papers(args)
    created_at = datetime.now(timezone.utc).isoformat()
    reproduction_args = ["python", "-m", "evaluation.run_ablation", *sys.argv[1:]]
    reproduction_command = subprocess.list2cmdline(reproduction_args) if os.name == "nt" else shlex.join(reproduction_args)
    runs = []
    method_bertscore_notes = {}
    for method in args.methods:
        method_runs = [
            _run_one(
                paper, method, args.model_name, args.max_sentences,
                args.enable_transformers, args.dry_run,
            )
            for paper in papers
        ]
        method_bertscore_notes[method] = _with_bertscore(method_runs, args.enable_bertscore and not args.dry_run)
        runs.extend(method_runs)

    payload = {
        "created_at": created_at,
        "git_commit": _git_commit(),
        "python_version": platform.python_version(),
        "system": _system_note(),
        "dataset": {
            "source_label": source_label,
            "source_counts": {
                source: sum(paper["source"] == source for paper in papers)
                for source in ("arxiv", "pubmed")
            },
            "paper_count": len(papers),
            "requested_limit": args.limit,
            "is_fixture_data": is_fixture,
            "records": [
                {"id": paper["id"], "source": paper["source"], "title": paper["title"]}
                for paper in papers
            ],
        },
        "is_fixture_data": is_fixture,
        "config": {
            "methods": args.methods,
            "model_name": args.model_name,
            "enable_transformers": args.enable_transformers,
            "enable_bertscore": args.enable_bertscore,
            "max_sentences": args.max_sentences,
            "dry_run": args.dry_run,
        },
        "reproduction_command": reproduction_command,
        "bertscore_notes": method_bertscore_notes,
        "runs": runs,
        "aggregate_by_method": _aggregates(runs, args.methods),
    }
    paths = _write_outputs(payload, args.output_dir)
    print(f"Evaluation source: {source_label}")
    print(f"Fixture data: {str(is_fixture).lower()} | papers: {len(papers)}")
    for method, aggregate in payload["aggregate_by_method"].items():
        print(
            f"{method}: actual={','.join(aggregate['method_names'])}; "
            f"completed={aggregate['completed_count']}/{aggregate['paper_count']}; "
            f"papers/min={aggregate['throughput_papers_per_min']}"
        )
    for path in paths:
        print(f"Wrote {path}")
    return payload


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    try:
        run(args)
    except DatasetError as exc:
        raise SystemExit(f"Dataset error: {exc}") from exc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

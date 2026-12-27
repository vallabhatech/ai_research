# Scientific Summarization Evaluation & Ablation

The isolated `evaluation` package compares three requested summarization methods:
CPU TextRank extraction, optional transformer abstraction, and hybrid
TextRank/transformer refinement. It writes JSON, CSV, and Markdown artifacts
without changing the optional FastAPI or hosted Gradio services.

## CPU-only fixture smoke test

The bundled fixture contains six illustrative paper/abstract pairs (three tagged
`arxiv`, three `pubmed`). It is not downloaded research data and must not be
reported as an arXiv or PubMed benchmark.

From the repository root in PowerShell:

```powershell
python -m evaluation.run_ablation --source fixture --methods extractive,hybrid --output-dir evaluation\results
```

This needs no model download and runs on CPU. The generated
`evaluation\results\ablation_results.json` stores per-paper results,
environment/run metadata, and mean/population-standard-deviation aggregates.
`ablation_summary.csv` is spreadsheet-ready; `ablation_report.md` contains the
comparative table, ablation deltas, limitations, and reproduction command.
The checked-in result files are explicitly labeled `is_fixture_data: true`.
They are smoke-test output only, not a scientific benchmark result.
See the checked-in [fixture smoke report](evaluation/results/ablation_report.md).

To validate input and output generation without running inference:

```powershell
python -m evaluation.run_ablation --source fixture --methods all --dry-run --output-dir evaluation\results\dry-run
```

Dry-run metrics are null, not fabricated zeros. A selected abstractive method
without `--enable-transformers` is recorded as skipped. Hybrid without a
transformer uses the explicitly named `hybrid_extractive_fallback`.

## Local JSONL/CSV data

`--dataset-path` accepts `.jsonl`, `.ndjson`, or `.csv` with these required
fields:

```json
{"id":"paper-001","source":"arxiv","title":"Paper title","article":"Full article text","reference_summary":"Reference abstract"}
```

`source` must be `arxiv` or `pubmed`. The runner reads at most `--limit` rows.
Local files are reported as local data; only the bundled fixture is marked as
fixture data.

## Optional arXiv and PubMed runs

The `arxiv` and `pubmed` sources stream the corresponding `test` split of the
Hugging Face `scientific_papers` dataset. These are real dataset records, but a
run is still bounded by `--limit` and by the selected split. Downloaded model
weights and dataset/network access are needed for the full transformer
evaluation.

Install CPU PyTorch and the optional model/dataset/metric packages in PowerShell:

```powershell
python -m pip install --upgrade pip
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install "transformers>=4.39,<5" datasets sentencepiece bert-score
```

For an arXiv run with BART:

```powershell
python -m evaluation.run_ablation --source arxiv --limit 10 --methods all --model-name facebook/bart-large-cnn --enable-transformers --enable-bertscore --output-dir evaluation\results\arxiv-bart
```

For a PubMed run with T5:

```powershell
python -m evaluation.run_ablation --source pubmed --limit 10 --methods all --model-name t5-small --enable-transformers --enable-bertscore --output-dir evaluation\results\pubmed-t5
```

The default model mode is CPU. The transformer model is loaded lazily, and its
weights may be several GB; use a small `--limit` first on an 8 GB machine. Do not
enable BERTScore unless its extra model load/download is acceptable. If a
transformer dependency, weight, or remote resource is unavailable, the run
records a skipped abstractive result or a labeled hybrid fallback instead of
claiming a transformer score.

## Metrics

- **ROUGE-1/2/L**: unsmoothed word-level n-gram overlap and longest-common-
  subsequence overlap, each with precision, recall, and F1. No stemming or
  external metric package is required for these scores.
- **BERTScore P/R/F1**: optional contextual embedding similarity against the
  reference summary. Values remain null, with a reason, unless explicitly
  requested and successfully computed.
- **Heuristic factual consistency**: source-groundedness proxy combining
  summary-token coverage (35%), best source-sentence lexical coverage (30%),
  numeric preservation (20%), and capitalized-entity preservation (15%). It
  does not establish entailment, factual truth, or scientific validity.
- **Compression ratio**: summary word-token count divided by article word-token
  count.
- **Novel n-gram ratio**: fraction of summary bigrams not present in the source.
- **Latency**: measured per-paper summarizer wall time in milliseconds.
- **Peak memory**: Python `tracemalloc` peak delta in MB. Native framework
  allocations, operating-system memory, and GPU memory are not included.
- **Throughput**: completed papers per minute calculated from summed
  summarizer latency for that method.

Every score in these outputs is calculated during that run. Compare
fixture-smoke numbers only with other fixture runs. Use actual arXiv/PubMed
source labels and recorded configuration when reporting dataset runs, and do
not mix fixture smoke results with those benchmark claims.

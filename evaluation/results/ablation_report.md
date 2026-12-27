# Fixture smoke test: Summarization Ablation

- **Created:** 2026-12-27T17:29:58.612055+00:00
- **Data source:** bundled local sample fixture (not arXiv/PubMed benchmark data)
- is_fixture_data: true
- **Papers loaded:** 6
- **Git commit:** 233635c441933e0956dc570fe42c4c79000d9276
- **Run mode:** executed inference
- **Factual consistency:** heuristic source-groundedness proxy; not factual verification.
- **Peak memory:** Python tracemalloc peak delta; does not include native framework allocations.

## Aggregate results

Table entries are mean ± population standard deviation over completed papers.

| Requested method | Actual implementation | ROUGE-1 F1 (mean ± std) | ROUGE-2 F1 (mean ± std) | ROUGE-L F1 (mean ± std) | BERTScore F1 (mean ± std) | Heuristic groundedness (mean ± std) | Compression (mean ± std) | Novel bigrams (mean ± std) | Latency ms/paper (mean ± std) | Peak Python MB (mean ± std) | Papers/min | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| extractive | extractive_textrank | 0.3048 ± 0.0758 | 0.1504 ± 0.0974 | 0.2389 ± 0.0841 | N/A | 1.0000 ± 0.0000 | 0.7208 ± 0.0496 | 0.0134 ± 0.0150 | 6.28 ± 1.68 | 0.0154 ± 0.0028 | 9552.34 | executed=6 |
| hybrid | hybrid_extractive_fallback | 0.3048 ± 0.0758 | 0.1504 ± 0.0974 | 0.2389 ± 0.0841 | N/A | 1.0000 ± 0.0000 | 0.7208 ± 0.0496 | 0.0134 ± 0.0150 | 14.94 ± 5.14 | 0.0174 ± 0.0006 | 4016.92 | fallback=6 |

## Ablation deltas vs. extractive baseline

Positive values indicate a higher metric; they do not imply scientific superiority.

| Method | ROUGE-1 F1 delta | Heuristic groundedness delta |
|---|---:|---:|
| hybrid | +0.0000 | +0.0000 |

## Limitations

- Fixture rows are local illustrative samples and are not arXiv or PubMed benchmark data.
- BART/T5 summaries are skipped unless `--enable-transformers` is supplied and dependencies plus model weights are available.
- A hybrid run without a working transformer uses the clearly labeled `hybrid_extractive_fallback`.
- BERTScore is null unless requested and successfully computed; metric/model failures are reported in JSON.
- The source-groundedness metric is a lexical heuristic and cannot establish factual entailment.

## Reproduction command

```powershell
python -m evaluation.run_ablation --source fixture --methods extractive,hybrid --output-dir evaluation/results
```

Per-paper records, including measured summaries and metric values, are in `ablation_results.json`.
This report contains only values computed during this run; unavailable metrics are shown as N/A.

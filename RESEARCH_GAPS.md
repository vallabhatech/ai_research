# Research Gap, Limitations & Contribution Intelligence

Part 3 completes the Research Intelligence Suite:

- **Part 1 — Claim-to-Evidence:** ranks supporting passages for extracted paper claims.
- **Part 2 — Reproducibility:** checks whether experimental details are reported.
- **Part 3 — Gap Intelligence:** extracts claimed contributions, author-stated limitations and
  future work, then turns grounded statements and supplied Part 1/2 signals into candidate gaps.

## Extracted information

The engine identifies contributions in abstracts, introductions, and conclusions; explicit
limitations in relevant sections or wherever limitation cues appear; and future-work/open-question
statements. Each passage keeps its source quote, page (or `null` when unavailable), and section
(or `null` when undetected).

Gap cards identify their origin as `author_stated`, `evidence_gap`, or `reproducibility_gap`.
Part 1/2 gap signals are optional inputs to the engine: a missing report produces no corresponding
signal. Part 1 findings are emitted only when a source quote can be matched to the uploaded PDF.
Part 2 findings cite only supplied passages that match the uploaded PDF; otherwise the gap remains
clearly marked as an analysis signal without direct passage evidence.

Priority is deterministic: gaps relating to validity, generalizability, data, compute, or explicit
primary/major/critical constraints rank high; other substantive limitations rank medium; incremental
future extensions rank low. Ranking is a triage aid, not a novelty or impact judgment.

Every response contains this disclaimer:

> Heuristic extraction based solely on the uploaded PDF text. Candidate research gaps are NOT
> verified against external literature for global novelty.

## API

`POST /api/gaps/analyze` accepts a PDF in multipart field `file`. Optional multipart JSON fields
`evidence_report` and `reproducibility_report` supply results from Parts 1 and 2; the Analyze UI
includes those reports when already available. Invalid JSON or non-object JSON is rejected with
HTTP 422. Without a supplied report, that source type is omitted. Its JSON response includes
`document_id`, `filename`, `page_count`, `gap_note`, `summary_counts`, `contributions`,
`limitations`, `future_work`, and `research_gaps`.

PowerShell example:

```powershell
curl.exe -F "file=@C:\path\paper.pdf" http://localhost:8000/api/gaps/analyze
```

Each gap includes a stable response-local ID, title, grounded description, source type, priority,
neutral suggested direction, and source evidence. Each evidence item includes text, page, and
section.

## Windows validation

```powershell
python -m unittest discover -s clone/tests -v
npx tsc --noEmit
npm run build
```

## Limitations

Extraction and prioritization use deterministic rules and can miss domain-specific phrasing or
misclassify ambiguous sentences. The engine does not search external literature and cannot assess
global novelty. Scanned PDFs without selectable text are rejected because OCR is not enabled.
Optional Part 1/2 signals are only included when explicitly supplied; the upload endpoint does not
silently run those analyses.

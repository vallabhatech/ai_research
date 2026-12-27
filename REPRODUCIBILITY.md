# Reproducibility and Methodology Intelligence

Part 2 complements the Claim-to-Evidence engine. Claim verification checks whether assertions
have supporting passages; this feature audits whether the paper reports the practical details
needed to repeat an experiment.

## Dimensions and scoring

| Dimension | Weight |
|---|---:|
| Code Availability | 15 |
| Dataset & Splits | 15 |
| Model Architecture | 12 |
| Hyperparameters | 15 |
| Evaluation Metrics & Stats | 12 |
| Baselines & Ablations | 10 |
| Compute & Environment | 11 |
| Randomness & Controls | 10 |

Each dimension is `present`, `partial`, or `missing`. Its contribution is:
`weight * (1.0, 0.5, or 0.0)`. The final score is the sum, rounded to one decimal place.

- 75.0 or above: `high_readiness`
- 45.0 to 74.9: `moderate_readiness`
- below 45.0: `low_readiness`

The result includes an explicit heuristic disclaimer.

## Extraction

The engine extracts datasets, metrics, hyperparameters, hardware, frameworks, repository URLs,
and seed/run information. Every artifact includes a page and section when available; it does not
invent page numbers. Repository URLs are cleaned and never fetched or validated over the network.

## API

`POST /api/reproducibility/analyze`

Send a PDF as multipart form field `file`.

PowerShell:

```powershell
curl.exe -F "file=@C:\path\paper.pdf" http://localhost:8000/api/reproducibility/analyze
```

The response contains `document_id`, `filename`, `page_count`, `reproducibility_score`,
`readiness_band`, `score_note`, `summary_counts`, `dimensions`, `artifacts`, and
`missing_details_checklist`.

## Windows testing

```powershell
python -m pip install -r backend/research-requirements.txt
python -m unittest discover -s clone/tests -v
npx tsc --noEmit
npm run build
uvicorn backend.research_api:app --host 0.0.0.0 --port 8000
```

## Limitations

This is a rule-based completeness heuristic, not a guarantee of code availability or
experimental validity. Scanned PDFs require OCR outside this feature. External repositories,
appendices, and links are not fetched. Domain-specific notation may not be recognized.

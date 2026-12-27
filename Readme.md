# AI Research Assistant

This repository contains the Next.js research-search frontend and an optional, separate research-document analysis toolkit. The existing hosted research search remains on the Hugging Face Space \`vallabha1243/ai-research-backend\`, accessed through the existing Gradio client.

## Existing paper archive — preserved

The 15,000-paper archive and its search/indexing implementation live in the separate Hugging Face Space, not in this GitHub repository. This integration does not load, rebuild, overwrite, migrate, or write to that index. Existing search, Ask, topics, and PDF matching continue to use the existing Space. The original legacy backend files are retained; the new \`backend/research_api.py\` is optional and standalone.

## Research analysis features

- CPU extractive summary baseline with no model download.
- Optional lazy transformer extractive and abstractive summarization backends.
- Long-document chunking and reduction for abstractive inference.
- PDF text extraction, best-effort section detection, page-linked evidence, and structured summaries.
- Claim-to-evidence review with source-linked passages and conservative, explicitly heuristic statuses.
- Explicit author-stated limitations/future work separated from tentative AI-suggested opportunities.
- Evidence-retrieval Q&A that returns supporting page passages and says when it cannot find support.
- ROUGE and optional METEOR/BERTScore experiment reporting, with JSON/CSV output.
- Reproducible training/evaluation entry points and isolated deterministic unit tests.

## Claim-to-evidence review

The document analysis page extracts up to 40 assertion-bearing sentences from a selectable-text PDF, ranks other passages in that same PDF, and shows each claim's source page, explanation, status, and evidence references. The standalone `POST /api/evidence/analyze` endpoint returns this claim-verification object directly; the existing `POST /api/papers/analyze` response includes it as `claim_verification`.

Call the standalone route directly after starting the API:

```powershell
curl.exe -X POST -F "file=@paper.pdf" http://localhost:8000/api/evidence/analyze
```

Statuses are produced by conservative lexical rules, not a language model or a scientific truth check. Similarity scores are not probabilities. A missing passage is labeled insufficient evidence, never treated as proof that a claim is false. Inspect the cited text and original PDF before relying on any label. Scanned PDFs are not OCR'd.

To label a prediction for evaluation, use the stable `document_id` from the API response and write one manually reviewed annotation per claim, following `clone/configs/claim-evaluation.schema.json`. The checked-in JSONL template is instructional only and is not ground truth. Evaluate predictions and annotations with:

```powershell
.\.venv\Scripts\python.exe clone\scripts\evaluate_claims.py --predictions predictions.json --annotations annotations.jsonl
```

The report includes claim extraction precision/recall/F1, per-status classification metrics, exact-passage Recall@K/MRR, and top-ranked page accuracy. Annotations must be independently reviewed; no benchmark labels or evaluation scores are included in this repository.

## Run the optional document API

\`\`\`bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/research-requirements.txt
pip install -r clone/requirements.txt
uvicorn backend.research_api:app --host 0.0.0.0 --port 8000
\`\`\`

Open \`http://localhost:8000/docs\`. The default extractive summarizer runs on CPU without downloading weights. Transformer backends download their selected model on first use. GPU is optional.

## Frontend

Copy \`.env.local.example\` to \`.env.local\`. Keep the existing \`NEXT_PUBLIC_GRADIO_SPACE\` value. Set \`NEXT_PUBLIC_RESEARCH_API_URL=http://localhost:8000\`, then:

\`\`\`bash
npm ci
npm run dev
\`\`\`

Open \`http://localhost:3000/analyze\`. This page uses the optional document API; existing search pages remain wired to Gradio. For a hosted frontend, set \`RESEARCH_API_ALLOWED_ORIGINS\` on the API service to the exact frontend origin.

## CLI

\`\`\`bash
python clone/scripts/summarize.py paper.txt --method extractive
python clone/scripts/summarize.py paper.txt --method transformer-extractive
python clone/scripts/summarize.py paper.txt --method abstractive --model sshleifer/distilbart-cnn-12-6
python clone/scripts/evaluate.py --dataset cnn_dailymail --model extractive --split test --samples 20
python clone/scripts/train.py --dataset cnn_dailymail --examples 500 --epochs 1
\`\`\`

Training and model-backed evaluation are intentionally manual and can download large datasets/weights. Generated files, caches, checkpoints, and results are git-ignored.

## Tests and checks

\`\`\`bash
python -m compileall -q clone backend/research_api.py
python -m unittest discover -s clone/tests -v
\`\`\`

The default GitHub Actions check validates Python syntax, notebook JSON, deterministic tests, API imports, required docs/configuration, and the frontend build. A separate manual workflow runs a bounded summarization evaluation and uploads its outputs. Neither workflow trains a model or deploys production.

## Reproducibility and limitations

Upstream metrics remain upstream-reported until independently reproduced. New results must record model, dataset/split, seed, configuration, execution environment, and latency. Scanned PDFs without selectable text are rejected clearly; OCR is not included. Section detection and author-claim extraction are heuristic and require source-PDF review. Technical strengths/weaknesses are not invented automatically. Model weights and large datasets are not committed to Git.

See [\`clone/README.md\`](clone/README.md) and [\`clone/UPSTREAM.md\`](clone/UPSTREAM.md) for model, dataset, attribution, and reproducibility details.

For the Part 2 methodology completeness audit, API contract, scoring formula, and limitations,
see [\`REPRODUCIBILITY.md\`](REPRODUCIBILITY.md).

For Part 3 contribution, limitation, and grounded research-gap extraction, see
[\`RESEARCH_GAPS.md\`](RESEARCH_GAPS.md).

For Part 4 keyword and citation extraction, multi-paper comparison, API contracts,
and interpretation limits, see [\`MULTI_DOC_COMPARISON.md\`](MULTI_DOC_COMPARISON.md).

For the verified architecture, API contracts, runtime configuration, file inventory, and operations runbook, see [\`ARCHITECTURE.md\`](ARCHITECTURE.md).

# Architecture and operations reference

This document describes the tracked, repository-owned application code. It excludes installed packages, model weights, generated results, and ignored local files. Legacy notebooks and upstream scripts are inventoried but are not claimed to have been rerun or independently reproduced.

## System overview

The repository contains a Next.js user interface and two distinct Python services:

1. Existing archive search pages call the Hugging Face Gradio Space configured by `NEXT_PUBLIC_GRADIO_SPACE`. The 15,000-paper corpus and its search index are hosted outside this repository.
2. The optional document API (`backend/research_api.py`) analyzes text-based PDFs, summarizes text, performs extractive evidence retrieval, identifies research-gap evidence, and calculates evaluation metrics. It does not access or rebuild the archive index.
3. The separate legacy API (`backend/main.py`) implements archive search endpoints and loads the paper corpus, models, FAISS index, and Groq client at startup. The root UI currently uses the hosted Gradio Space for archive workflows rather than this API.
4. `clone/` contains a configurable summarization/evaluation/training toolkit plus preserved upstream study materials.

```mermaid
flowchart LR
  Browser[Next.js browser UI]
  Gradio[Hugging Face Gradio Space]
  DocAPI[Optional FastAPI document API]
  Legacy[Legacy FastAPI archive API]
  Data[(External archive data and model artifacts)]
  Groq[Groq chat completions]
  HF[Hugging Face model/dataset downloads]
  Toolkit[clone CLI and Python modules]

  Browser -->|search, ask, topics, PDF match via @gradio/client| Gradio
  Browser -->|analyze PDF and ask document| DocAPI
  Legacy --> Data
  Legacy -->|/ask| Groq
  DocAPI -->|lazy transformer backends, when selected| HF
  Toolkit -->|optional models and datasets| HF
  Legacy -. separate deployment .-> Browser
```

There is no application database or repository-defined persistence service. The optional document API processes uploaded PDF bytes in memory; its API routes do not persist them. The legacy API reads precomputed files from `DATA_DIR` or downloads/builds a corpus when those artifacts are absent.

## Repository inventory

```text
.
├── .env.local.example                 # Public frontend configuration template
├── .github/workflows/
│   ├── transformer-study-checks.yml   # CI syntax, tests, configuration, and frontend build
│   └── transformer-study-evaluation.yml # Manually dispatched bounded evaluation
├── .gitignore                         # Local secrets, environments, caches, and build outputs
├── ARCHITECTURE.md                    # This architecture/API/operations reference
├── NLP_Project_organized.ipynb        # Root research notebook
├── Readme.md                          # Project overview and quick start
├── app/
│   ├── analyze/page.tsx               # Optional document analysis and evidence Q&A UI
│   ├── ask/page.tsx                   # Archive question-answering UI
│   ├── topics/page.tsx                # Topic list and cluster paper browser
│   ├── upload/page.tsx                # Archive PDF matching UI
│   ├── globals.css                    # Global Tailwind and design styles
│   ├── layout.tsx                     # Shared layout, metadata, fonts, navigation, analytics
│   └── page.tsx                       # Archive semantic-search UI
├── backend/
│   ├── Dockerfile                     # Legacy API container; listens on PORT (default 7860)
│   ├── logging_config.py              # JSON log formatter and LOG_LEVEL setup
│   ├── main.py                        # Legacy indexed-paper FastAPI service
│   ├── precompute.py                  # Creates legacy dataset/index/topic artifacts
│   ├── requirements.txt               # Legacy API dependencies
│   ├── research_api.py                # Optional PDF/document FastAPI service
│   └── research-requirements.txt      # Lightweight document API dependencies
├── clone/
│   ├── .gitignore                      # Ignore rules for clone-local data and model outputs
│   ├── __init__.py                     # Package marker
│   ├── A_Comprehensive_Study_of_Extractive_Summarization_with_Transformer_Models.pdf
│   ├── BART_CNN.py                     # Preserved upstream BART/CNN-DailyMail experiment
│   ├── BART_Eval_CNN.ipynb             # Historical BART/CNN-DailyMail evaluation
│   ├── BART_Eval_GIGA.ipynb             # Historical BART/Gigaword evaluation
│   ├── BART_GIGA.py                    # Preserved upstream BART/Gigaword experiment
│   ├── BERT_BART_ROBERTA_FLAN_T5_GPT2_QUALITATIVE_CNNDAILYMAIL.ipynb
│   ├── BERT_BART_ROBERTA_FLAN_T5_GPT2_QUALITATIVE_GIGAWORD.ipynb
│   ├── BERT_CNN.py                     # Preserved upstream BERT/CNN-DailyMail experiment
│   ├── BERT_GIGA.py                    # Preserved upstream BERT/Gigaword experiment
│   ├── Bert_Eval_CNN.ipynb             # Historical BERT/CNN-DailyMail evaluation
│   ├── Bert_Eval_GIGA.ipynb            # Historical BERT/Gigaword evaluation
│   ├── FLAN_T5_CNN.py                  # Preserved upstream FLAN-T5/CNN-DailyMail experiment
│   ├── FLAN_T5_GIGA.py                 # Preserved upstream FLAN-T5/Gigaword experiment
│   ├── FLAN_T5_SMALL_CNN_EVAL.ipynb    # Historical FLAN-T5-small/CNN-DailyMail evaluation
│   ├── FLAN_T5_SMALL_GIGA_Eval (1).ipynb # Historical FLAN-T5-small/Gigaword evaluation
│   ├── GPT-2_CNN.ipynb                 # Historical GPT-2/CNN-DailyMail experiment
│   ├── GPT-2giga.ipynb                 # Historical GPT-2/Gigaword experiment
│   ├── GPT2_Giga.py                    # Preserved upstream GPT-2/Gigaword experiment
│   ├── LICENSE                         # Upstream study license
│   ├── Roberta_CNN.py                  # Preserved upstream RoBERTa/CNN-DailyMail experiment
│   ├── Roberta_Eval_CNN.ipynb          # Historical RoBERTa/CNN-DailyMail evaluation
│   ├── Roberta_Eval_GIGA.ipynb         # Historical RoBERTa/Gigaword evaluation
│   ├── Roberta_Giga.py                 # Preserved upstream RoBERTa/Gigaword experiment
│   ├── README.md                       # Toolkit and upstream-study usage guide
│   ├── UPSTREAM.md                     # Provenance and reproducibility notes
│   ├── comprehensive_extractive_summarization_transformers_report.pdf
│   ├── configs/default.json            # Default experiment metadata/configuration
│   ├── requirements.txt                # Toolkit and experiment dependencies
│   ├── scripts/
│   │   ├── evaluate.py                 # Bounded evaluation CLI
│   │   ├── evaluate_claims.py           # Offline claim/evidence annotation evaluator
│   │   ├── summarize.py                # Text-file summarization CLI
│   │   └── train.py                    # Sentence-ranker training CLI
│   ├── src/
│   │   ├── __init__.py                 # Package marker
│   │   ├── claim_evaluation.py          # Extraction, classification, retrieval, and page metrics
│   │   ├── claim_verification.py        # Claim extraction, evidence ranking, and heuristic labels
│   │   ├── evaluation.py               # Metrics, experiment record, JSON/CSV export
│   │   ├── pdf_analysis.py             # PDF extraction, sections, evidence, gap suggestions
│   │   ├── qa.py                       # Extractive document evidence retrieval
│   │   ├── summarization.py            # Lazy baseline/transformer summary implementations
│   │   ├── text.py                     # Text normalization, tokenization, sentence selection
│   │   └── training.py                 # Extractive sentence-classifier training
│   ├── configs/
│   │   ├── claim-evaluation.schema.json # JSON Schema for human-reviewed JSONL annotations
│   │   └── claim-evaluation.template.jsonl # Example annotation shape, explicitly not ground truth
│   └── tests/
│       ├── test_claim_api.py            # PDF upload and claim API contract tests
│       ├── test_claim_verification.py   # Claim, evidence, status, and evaluation tests
│       └── test_core.py                # Deterministic unit tests for toolkit behavior
├── components/
│   ├── EntityTag.tsx                   # Entity/category badge
│   ├── PaperCard.tsx                   # Search result presentation
│   └── Sidebar.tsx                     # Responsive navigation
├── lib/
│   ├── api.ts                          # Gradio Space client and response mapping
│   ├── client-logging.ts               # Safe structured browser-console event logger
│   └── research-api.ts                 # Document API types and fetch client
├── next-env.d.ts                       # Next.js generated TypeScript declarations
├── next.config.js                      # Next.js configuration
├── package-lock.json                   # npm dependency lockfile
├── package.json                        # Frontend scripts and dependencies
├── postcss.config.js                   # PostCSS configuration
├── responsive-fix.patch                # Preserved UI patch file
├── tailwind.config.ts                  # Tailwind configuration
└── tsconfig.json                       # TypeScript configuration
```

The two `clone/` PDFs and notebooks are tracked research artifacts. The root research notebook is separate from the clean toolkit. The ignored `.venv/` tree was present and tracked before this change; it is excluded from the source inventory and is being removed from version control without deleting the local environment.

## Runtime configuration

| Variable | Required | Default / example | Type | Purpose |
|---|---|---|---|---|
| `NEXT_PUBLIC_GRADIO_SPACE` | No | `vallabha1243/ai-research-backend` | string | Gradio Space id used by `lib/api.ts`. The checked-in `.env.local.example` sets this value. |
| `NEXT_PUBLIC_RESEARCH_API_URL` | For document UI | Empty string in code; example `http://localhost:8000` | URL string | Base URL for `lib/research-api.ts`. Without it, document API calls fail with a configuration error. |
| `ALLOWED_ORIGINS` | No | `*` | Comma-separated origins | CORS allowlist for `backend/main.py`. |
| `DATA_DIR` | No | `data` | filesystem path | Directory containing legacy `papers.parquet`, `paper_embeddings.npy`, `paper_faiss.index`, and `bertopic_model`. |
| `GROQ_API_KEY` | Required by the legacy Groq client | No code-level default | secret string | Credential passed to the legacy `Groq` client at startup and used by `/ask`. Never put a real value in tracked files. |
| `RESEARCH_API_ALLOWED_ORIGINS` | No | `http://localhost:3000` | Comma-separated origins | CORS allowlist for `backend/research_api.py`. |
| `MAX_PDF_UPLOAD_BYTES` | No | `20971520` (20 MiB) | integer | Document API upload byte limit. |
| `MAX_PDF_PAGES` | No | `300` | integer | Maximum page count for document API PDF analysis. |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` | Threshold for JSON logs emitted by the two FastAPI services. Invalid values fail during logging configuration. |
| `PORT` | No | `7860` in `backend/Dockerfile` | integer/string | Port used by the legacy API container command. |
| `HF_HOME` | No | `/app/.cache/huggingface` in `backend/Dockerfile` | filesystem path | Hugging Face cache location in the legacy container. |

The CI evaluation workflow additionally sets `HF_HOME` to the runner temporary directory and `TOKENIZERS_PARALLELISM=false`. The frontend CI build supplies `NEXT_PUBLIC_GRADIO_SPACE` and `NEXT_PUBLIC_RESEARCH_API_URL`. No runtime database URL, webhook secret, or backend authentication token is defined in the tracked application code.

## Ports and networking

| Port | Service/use | Evidence and notes |
|---:|---|---|
| 3000 | Next.js development/production default and document API default CORS origin | `npm run dev`/`npm run start` use Next.js defaults unless overridden by the CLI. |
| 8000 | Local document API quick start | The repository README examples bind `uvicorn backend.research_api:app` to this port; it is not hard-coded in application code. |
| 7860 | Legacy API container | `backend/Dockerfile` sets `PORT=7860`, exposes it, and passes it to Uvicorn. Override `PORT` to change it. |

The optional document API permits configured origins but does not choose its listen port; Uvicorn does. The legacy Dockerfile does not define a host-side port mapping; users must publish one with `docker run -p HOST_PORT:7860`. No SQL/NoSQL database or other fixed application port is defined. The configured Hugging Face Space is remote and its network port is managed by the hosted service.

## API contracts

Both Python services are separate FastAPI applications with autogenerated OpenAPI documentation at `/docs` when served. JSON body routes use `application/json`; file upload routes use `multipart/form-data`. No application-level authentication is implemented in these files.

### Legacy archive API (`backend/main.py`)

All response shapes below are the explicit Python return values. Error responses use FastAPI's `detail` error format; `/ask` converts Groq call errors to HTTP 502.

| Method and path | Inputs | Success response / behavior |
|---|---|---|
| `GET /` | None | `{"message": "...", "docs": "/docs", "health": "/health"}` |
| `GET /health` | None | `{"status": "ok", "papers_indexed": integer}` |
| `POST /search` | JSON `{"query": string, "top_k": integer=5}` | `{"results": [{"score": number, "title": string, "abstract": string, "summary": string, "keywords": [{"keyword": string, "entity_type": string, "confidence": number}]}]}`. `top_k` passes into FAISS search. |
| `POST /ask` | JSON `{"question": string, "top_k": integer=5}` | `{"question": string, "answer": string, "sources": paper[]}`. Retrieves indexed abstracts and calls Groq model `openai/gpt-oss-120b`; failure returns 502. |
| `GET /topics` | None | `{"topics": topic_info_records[]}` from BERTopic. |
| `GET /topics/{topic_id}/papers` | Integer path `topic_id`; integer query `n=10` | `{"papers": [{"title": string, "abstract": string}]}` with `head(n)` applied. |
| `POST /upload-pdf` | Multipart file field `file` (PDF) and integer query `top_k=5` | `{"filename": string, "similar_papers": [{"title": string, "score": number}]}`. Rejects non-`.pdf` names with 400; rejects textless PDFs with 422. |

This service loads models and corpus state at startup. When the four expected artifacts are not all found in `DATA_DIR`, it loads the `CShorten/ML-ArXiv-Papers` dataset and builds embeddings/index/topic model in memory. The Groq client is initialized at startup, so its API key must be available for this service to start. `/search` additionally summarizes abstracts and tags keywords. `/ask` sends retrieved paper excerpts to the configured external Groq service.

### Optional document API (`backend/research_api.py`)

| Method and path | Inputs | Success response / behavior |
|---|---|---|
| `GET /health` | None | `{"status": "ok", "service": "research-document-api", "paper_index_loaded": false}` |
| `GET /api/models` | None | `{"models": [...]}` from `available_models()`. |
| `POST /api/papers/analyze` | Multipart field `file`, PDF filename required | Analysis object from `analyze_paper`, with `filename` and `research_gaps` added. Upload > configured byte limit returns 413; invalid/unreadable/textless PDFs and excessive pages return 422; missing optional processing dependency returns 503. |
| `POST /api/evidence/analyze` | Multipart field `file`, PDF filename required | Claim-verification object: `document_id`, `total_claims`, `claim_limit`, `claim_limit_reached`, `verification_summary`, `claims`, and `method_note`; applies the same upload, page, and PDF validation as paper analysis. |
| `POST /api/papers/summarize` | JSON `{"text": string (1..200000), "method": "extractive" \| "transformer-extractive" \| "abstractive" = "extractive", "model_name": string\|null, "max_sentences": integer 1..30 = 5, "max_new_tokens": integer 16..512 = 160}` | Summary object from `generate_summary`, including model, elapsed time, chunk count, and configuration. Validation/processing `ValueError` returns 422; unavailable backend returns 503. |
| `POST /api/papers/ask` | JSON `{"question": string (3..2000), "pages": object[] (1..1000), "top_k": integer 1..10 = 5}` | Extractive answer, evidence sources, and grounding flag from `answer_from_document`. |
| `POST /api/research/gaps` | JSON `{"analysis": object}` | `{"author_stated_gaps": [...], "ai_suggested_opportunities": [...]}`. |
| `POST /api/evaluation/run` | JSON `{"predictions": string[] (1..500), "references": string[] (1..500), "model_name": string, "dataset": string, "split": string, "seed": integer=42, "hardware": string="not recorded", "configuration": object={}, "elapsed_seconds": number>=0, "include_bertscore": boolean=false}` | Experiment record with package versions, runtime, and metrics. Different prediction/reference counts return 422. |

The document API CORS configuration allows only `GET` and `POST`, the `Content-Type` header, and the configured origins; credentials are disabled. There are no query parameters or custom auth headers in its route definitions. Uploads are read up to `MAX_PDF_UPLOAD_BYTES + 1` bytes and are not saved to disk by this service.

#### Claim-to-evidence verification

The existing `POST /api/papers/analyze` response includes the same object under `claim_verification`; `POST /api/evidence/analyze` returns it directly. Both parse the uploaded PDF once per request and operate only on selectable text. The standalone response has a per-analysis `document_id`, `total_claims`, the fixed `claim_limit` (40), `claim_limit_reached` flag, a count for each status, `claims`, and a method note. Each claim includes its exact source text, type, importance, source section/page when available, status, explanation, relevance score (`confidence`), an explicit note that this score is not a probability, and up to three ranked evidence passages with source section/page and relevance score.

The extractor recognizes rule-cued experimental results, methodology assertions, hypotheses, conclusions, and limitations. It skips recognized references and numbered reference entries, figure/table captions, duplicate sentences, and sentences with too little content; it returns at most 40 claims and sets `claim_limit_reached` when that cap is reached, so the list may be incomplete. Detection is heuristic, not a complete claim inventory. Evidence consists of other extracted source sentences from the same PDF; the exact sentence that supplied a claim is excluded as evidence. Passage ranking combines IDF-weighted query-term coverage (75%) and cosine-like lexical similarity (25%), requires at least two shared terms and a minimum score of 0.12, and returns at most three passages.

Labels are deliberately conservative: a direct textual polarity conflict or an unqualified conflicting value for the same metric can be labeled `contradicted` only with at least 50% normalized-term overlap and three shared terms. `supported` requires a direct reporting cue, at least 65% term coverage, and matching claim numbers; partial support requires a direct cue and at least 25% coverage. All other cases, including no retrieved passage, are `insufficient_evidence`. A missing passage is never treated as evidence of falsity. These lexical rules do not establish entailment, experimental validity, or scientific truth; reviewers must inspect source passages and the original PDF.

The `/analyze` frontend displays status counts, filters, source traceability, ranked passages, explanations, and links to the local PDF at source pages. It calls the existing `/api/papers/analyze` endpoint; the dedicated endpoint is available to other clients. No new environment variables, packages, or persistent storage are introduced.

#### Claim verification evaluation

Evaluation is offline and requires human-reviewed labels. The JSONL row shape is defined by `clone/configs/claim-evaluation.schema.json`; the accompanying `.template.jsonl` is a single instructional example, not ground truth. Each annotation uses a stable document identifier, exact reviewed claim, expected status, optional evidence passage and page, and reviewer notes. Use the `document_id` from the API response when preparing labels.

```powershell
.\.venv\Scripts\python.exe clone\scripts\evaluate_claims.py --predictions predictions.json --annotations annotations.jsonl
```

`predictions.json` may be a direct `/api/evidence/analyze` response (or an array of such responses), or a `/api/papers/analyze` response whose `claim_verification` member is used. The report includes exact-normalized extraction precision/recall/F1, per-status precision/recall/F1 and macro-F1, exact-passage Recall@1/3/5 and MRR, and top-ranked page-reference accuracy. Missed annotated claims count as classification false negatives. Claims are matched by normalized exact text; evidence targets are matched by exact normalized passage and annotated page. The metrics are only meaningful when annotations are independently reviewed, and no benchmark labels or scores are checked in.

### Hosted Gradio calls from the UI

`lib/api.ts` uses `@gradio/client` and dispatches to the existing hosted Space. The repository does not include that Space's server-side implementation or an authoritative Gradio schema. The client calls `/search` with `{query, count}`, `/ask` with `{question, count}`, `/topics` with `{}`, `/papers_by_topic` with `{topic_id, count}`, and `/match_pdf` with `{file_path: handle_file(file), count}`. It validates and maps returned Gradio table rows. These are Space RPC endpoint names, not HTTP routes implemented by this repository.

## End-to-end flows

1. **Archive search:** user submits a non-empty query on `/` → `api.search(query, 5)` → `@gradio/client` connects to configured Space and calls `/search` → response rows are validated/mapped to paper title, score, and abstract → `PaperCard` displays results. The local UI client currently sets `summary` and `keywords` to empty values.
2. **Archive Q&A:** user submits a question on `/ask` → Gradio `/ask` receives question and count 5 → response answer and paper rows are mapped → answer is rendered as Markdown with cited source list. The Gradio service's server-side retrieval and generation are external to this repository.
3. **Topic browse:** page mount calls Gradio `/topics` → maps table rows to topic IDs/counts/names and filters topic `-1` → selecting a topic calls `/papers_by_topic` with count 10 → titles/abstracts are displayed.
4. **Archive PDF matching:** UI/client rejects non-PDF filenames or files >20 MiB → Gradio client uploads via `handle_file` and calls `/match_pdf` → returned title/score rows are mapped and shown.
5. **Document analysis and claim review:** `/analyze` client validates PDF extension and 20 MiB client limit → multipart POST to `/api/papers/analyze` → service enforces configured byte/page limits, extracts selectable text and page text, detects sections/evidence, runs the lexical default summary and claim-to-evidence verification → client displays summaries, gap hypotheses, claim-status counts/filters, source references, and ranked evidence. The service does not OCR scanned PDFs; claim labels are heuristic and capped at 40 candidates.
6. **Ask this document:** user enters a question → UI sends question and extracted page array to `/api/papers/ask` → token overlap ranks sentences, bounded `top_k` evidence is selected, and answer cites page numbers; no generative model is called.
7. **CLI summarization:** `clone/scripts/summarize.py` reads UTF-8 text → `generate_summary` uses lexical baseline by default or loads optional Hugging Face transformer on demand → prints JSON and optionally writes it to the requested output path.
8. **Evaluation/training:** evaluation CLI loads a bounded dataset slice, summarizes each sample, calculates ROUGE and optional metrics, exports JSON/CSV. Training CLI loads a dataset slice, creates ROUGE-L oracle sentence labels, splits by article deterministically, trains a sentence classifier, and writes a checkpoint plus metadata. These operations can download large datasets and weights.
9. **Legacy service startup:** `backend/main.py` loads the sentence-transformer model, then reads precomputed artifacts or downloads/builds an index and BERTopic model, loads summarization/keyword/classification models, initializes Groq, and publishes state to endpoints. This is separate from the optional document API and is not the backend used by the current frontend archive calls.
10. **Claim evaluation:** reviewer obtains an API prediction response and records one reviewed JSONL annotation per claim → `clone/scripts/evaluate_claims.py` validates labels and matches by document ID plus normalized exact claim text → prints extraction/classification, evidence ranking, and page-reference metrics to stdout. It does not create or modify labels, call an external model, or treat the example template as a dataset.

## Source reference: functions, parameters, returns, and side effects

The following is limited to repository-authored source, not generated Next.js declarations, dependency code, notebooks' embedded cell contents, or upstream side-effect scripts.

### Python service and toolkit

| File / symbol | Contract and notable behavior |
|---|---|
| `backend/logging_config.py`: `JsonFormatter.format(record)` | Returns JSON with UTC timestamp, level, logger, message, optional event/context, and formatted traceback. `configure_logging()` accepts `LOG_LEVEL` and rejects unknown levels. Logs go to configured handlers (normally stderr); no request payloads are added. |
| `backend/main.py`: `QueryRequest`, `AskRequest` | Pydantic request bodies: `query` or `question` plus `top_k=5`. No explicit range constraint is declared. |
| `backend/main.py`: `_load_pipeline()` / `load_pipeline()` | Startup implementation and logged wrapper; loads corpus/model/index state into global `STATE`, uses `DATA_DIR`, and re-raises startup errors after logging their traceback. Model downloads and a full fallback corpus build are side effects. |
| `backend/main.py`: `root()`, `health()` | Return service metadata and index count respectively. |
| `backend/main.py`: `get_entity_type(keyword, confidence_threshold=0.25)` | Uses a fixed dictionary first, otherwise zero-shot classification; returns `(label, confidence)` and yields `"Unclassified"` below threshold. |
| `backend/main.py`: `search_paper(query, top_k=5)` | Encodes normalized query, searches FAISS, and returns score/title/abstract records; depends on initialized `STATE`. |
| `backend/main.py`: `log_request(request, call_next)`, `load_pipeline()`, `shutdown_pipeline()` | Middleware records safe request metadata/duration; startup logs configuration and wraps `_load_pipeline()` to log/re-raise failures; shutdown emits a lifecycle event. |
| `backend/main.py`: `search(req)`, `ask(req)`, `get_topics()`, `papers_by_topic(topic_id, n=10)`, `upload_pdf(file, top_k=5)` | Endpoint contracts are listed above. Search mutates retrieved records by adding generated summary/keywords. Ask calls Groq and returns HTTP 502 on service exceptions. Topic papers uses DataFrame filtering. PDF upload uses a temporary file and removes it in `finally`. |
| `backend/research_api.py`: `SummarizeRequest`, `AskRequest`, `GapRequest`, `EvaluationRequest` | Pydantic request types and bounds are listed in the document API contracts. |
| `backend/research_api.py`: `log_request(request, call_next)`, `log_startup()`, `log_shutdown()` | Middleware logs status/timing without body data; lifecycle handlers log startup configuration and shutdown. |
| `backend/research_api.py`: `health()`, `models()`, `analyze_pdf(file)`, `summarize_paper(request)`, `ask_paper(request)`, `research_gaps(request)`, `run_evaluation(request)` | Routes described above; document PDF analysis reads in memory. Known `ValueError`/`RuntimeError` handling logs traces and maps to HTTP errors on analyze/summarize/evaluation. |
| `backend/research_api.py`: `_load_pdf_upload(file)`, `analyze_claim_evidence(file)` | Shared in-memory PDF validation/extraction and standalone claim-verification route; file extension, byte size, page count, parser errors, and missing optional parser are handled consistently with paper analysis. |
| `clone/src/claim_verification.py`: `extract_claims(pages, max_claims=40)` | Extracts deduplicated, rule-cued assertion sentences with best-effort section/page provenance; filters references/captions and returns at most the requested cap. |
| `clone/src/claim_verification.py`: `retrieve_evidence(claim, pages, top_k=3)` | Ranks distinct same-document sentences with IDF-weighted lexical overlap and stable page/source metadata; scores indicate relevance, not truth probability. |
| `clone/src/claim_verification.py`: `verify_claim(claim, evidence)` | Applies direct-cue and conservative textual conflict rules; returns one of four statuses, an explanation, evidence IDs, lexical score, and non-probability note. |
| `clone/src/claim_verification.py`: `analyze_claims(pages, document_id=None)` | Runs bounded extraction, shared passage indexing, retrieval and classification once per document; returns document ID, status summary, claims and method note. |
| `clone/src/claim_evaluation.py`: `normalize_claim_text(text)`, `evaluate_claim_predictions(documents, annotations)` | Exact normalized matching and offline metrics for extraction, four-way classification, evidence Recall@K/MRR and page reference accuracy. Requires non-empty, unique, manually reviewed annotations; missed extraction counts against classification recall. |
| `clone/scripts/evaluate_claims.py`: `main() -> int` | Reads one or more API prediction JSON objects and human-labeled JSONL annotations, validates/evaluates them, and prints a JSON report; invalid files/labels exit through argparse error handling. |
| `clone/src/text.py`: `clean_text(value) -> str` | Removes NUL/soft hyphens, normalizes spaces/newlines. `split_sentences(text) -> list[str]` protects selected abbreviations and drops fragments shorter than 20 chars. `tokens(text) -> list[str]` returns lowercased non-stopword terms. `lexical_sentence_scores(sentences) -> list[float]` scores normalized term salience. `select_summary_sentences(text, max_sentences=5) -> list[str]` bounds selection and restores source order. |
| `clone/src/summarization.py`: `SummaryConfig` | Frozen dataclass selecting method/model/checkpoint, token and sentence bounds, device, and seed. |
| `clone/src/summarization.py`: `_load_encoder`, `_load_seq2seq`, `_load_trained_ranker` | Cached, lazy model/tokenizer loaders. Missing optional dependencies or incompatible checkpoint/device configurations raise explicit errors. |
| `clone/src/summarization.py`: `_resolve_device`, `_transformer_extractive`, `_token_chunks`, `_abstractive` | Resolve CPU/CUDA, score sentences using encoder embeddings or trained logits, split text without silent truncation, then generate and optionally reduce chunk summaries. |
| `clone/src/summarization.py`: `generate_summary(text, config=None) -> dict` | Rejects empty content, returns short text unchanged, supports three methods, and reports summary/model/elapsed/chunks/config. `available_models() -> list[dict]` returns the currently supported UI choices. |
| `clone/src/pdf_analysis.py`: `_infer_title`, `_heading_key` | Infer a title from metadata or early text lines; map recognized headings through aliases. |
| `clone/src/pdf_analysis.py`: `extract_pdf_bytes(content) -> dict` | Rejects empty, encrypted, malformed, or textless PDFs; lazily requires `pypdf`; returns title/authors/page count/page text/full text. It does not OCR. |
| `clone/src/pdf_analysis.py`: `detect_sections(pages) -> dict`, `_evidence(pages, patterns, limit=8) -> list` | Heuristically group recognized section text and return matching sentences with page numbers. |
| `clone/src/pdf_analysis.py`: `analyze_paper(document) -> dict` | Builds summary, evidence, keyword/model/dataset mentions, section results, and caveats. Regex-based detection is best effort and should be checked against the source PDF. |
| `clone/src/pdf_analysis.py`: `identify_research_gaps(analysis) -> dict` | Separates directly evidenced author limitations/future work from low-confidence follow-up hypotheses. |
| `clone/src/qa.py`: `answer_from_document(question, pages, top_k=5) -> dict` | Ranks sentence/page candidates by normalized token overlap, caps results at 10, and returns an explicit unsupported answer when no evidence clears the threshold. |
| `clone/src/evaluation.py`: `calculate_metrics(predictions, references, include_bertscore=False) -> dict` | Requires equal non-empty lists; computes ROUGE-1/2/L, optional METEOR and opt-in BERTScore. Missing optional metric resources are represented as unavailable. |
| `clone/src/evaluation.py`: `build_experiment_record(...) -> dict` | Records time, model/dataset/split/seed/hardware/config/versions, latency, metrics, and executed status. |
| `clone/src/evaluation.py`: `_package_versions() -> dict`; `export_results(record, output_dir) -> tuple[Path, Path]` | Queries installed versions and writes timestamped JSON and CSV files, creating the output directory as needed. |
| `clone/src/training.py`: `ExtractiveSentenceClassifier.build(model_name)` | Lazily constructs an AutoModel plus binary sentence classifier; errors if hidden size cannot be determined. |
| `clone/src/training.py`: `_SentenceDataset(articles)` | Flattens article-level sentence/label arrays; `__len__` returns sentence count and `__getitem__` locates the article/local offset. |
| `clone/src/training.py`: `train_extractive(...) -> dict` | Loads bounded CNN/DailyMail or Gigaword data, creates ROUGE-L top-three sentence labels, seeded article split, trains a BCE classifier, writes checkpoint and JSON metadata, and returns metadata. Requires model/data packages and sufficient examples. |
| `clone/scripts/summarize.py`: `main() -> int` | Parses input path/method/model/checkpoint/sentence limit/output; requires existing UTF-8 input, prints JSON, optionally writes JSON. |
| `clone/scripts/evaluate.py`: `main() -> int` | Parses dataset/model/split/sample/seed/checkpoint/metric/output options; restricts samples to 1..100; loads HF dataset and exports record files. |
| `clone/scripts/train.py`: `main() -> int` | Parses training options, restricts examples to 10..100000, epochs to 1..20 and batch size to 1..128, then invokes training. |
| `backend/precompute.py` | Module-level script downloads the archive dataset, writes embeddings, FAISS index, BERTopic model, and Parquet data under `data/`; it has no `main()` guard and executes when run/imported. Logs dataset, embedding, index, topic-model, and output-file milestones. |
| `clone/BART_CNN.py`, `BART_GIGA.py`, `BERT_CNN.py`, `BERT_GIGA.py`, `FLAN_T5_CNN.py`, `FLAN_T5_GIGA.py`, `GPT2_Giga.py`, `Roberta_CNN.py`, `Roberta_Giga.py` | Preserved upstream research experiment scripts. Refer to `clone/README.md` and `clone/UPSTREAM.md`; several have historical hard-coded/blank local paths or module-level training side effects and are not the supported CLI. |
| `clone/tests/test_core.py` | Synthetic-data unit cases for sentence utilities/summaries, section/title analysis, sentence dataset indexing, gap separation, and page-cited evidence retrieval. |
| `clone/tests/test_claim_verification.py` | Deterministic checks for claim extraction/provenance, ranking, all conservative status boundaries, no-evidence behavior, and exact-match human-annotation metrics. |
| `clone/tests/test_claim_api.py` | FastAPI upload contract cases for both analysis routes, invalid/malformed/blank PDFs, missing file, and configured upload size rejection. |

### TypeScript/React source

| File / symbol | Contract and behavior |
|---|---|
| `lib/api.ts`: `connect()` | Lazily creates/reuses Gradio client promise; clears it on connection failure. |
| `lib/api.ts`: `predict(endpoint, inputs)` | Calls remote Space RPC and requires array response data; converts failures to `Error`. |
| `lib/api.ts`: `rows(value)`, `numeric(value)`, `limit(n, max=10)` | Validate Gradio table shape, finite numbers, and bounded integer counts. |
| `lib/api.ts`: `api.search`, `api.ask`, `api.topics`, `api.papersByTopic`, `api.uploadPdf` | Each maps the corresponding Space RPC/table response into frontend types; PDF matching rejects invalid extension or size >20 MiB. |
| `lib/research-api.ts`: `request<T>(path, init)` | Requires configured API URL; fetches JSON, maps network/status errors to user-facing exceptions, and returns typed payload. |
| `lib/research-api.ts`: `researchApi.analyzePdf(file)`, `researchApi.analyzeEvidence(file)` | Validate PDF extension/20 MiB and post multipart files to paper analysis or standalone claim analysis; return their typed response shapes. The `/analyze` page uses `analyzePdf`. |
| `lib/research-api.ts`: `researchApi.ask(question, pages)` | Posts JSON with `top_k: 5`; returns answer, source passages, and grounded flag. |
| `lib/client-logging.ts`: `logClientEvent(level, module, event, context)` | Writes timestamped JSON INFO/ERROR records to the browser console. Only endpoint/path, status, duration, and generic failure reason are logged, never request bodies or response content. |
| `app/page.tsx`: `SearchPage()`, inner `runSearch(q)` | React state and handler for archive semantic search; displays suggestions, loading/errors, and `PaperCard`s. |
| `app/ask/page.tsx`: `AskPage()`, inner `handleAsk()` | Question state/submit handler and Markdown answer/source display. |
| `app/topics/page.tsx`: `TopicsPage()`, inner `openTopic(topicId)` | Loads topics on mount, filters out `-1`, and fetches papers for a selected topic. |
| `app/upload/page.tsx`: `UploadPage()`, inner `handleFile(file)`, `handleUpload()` | File/drop validation and archive PDF matching UI. |
| `app/analyze/page.tsx`: `AnalyzePage()`, inner `analyze()`, `ask()` | Calls document API for PDF analysis and document evidence Q&A; renders claim status summary/filter/cards, explanations, and page-linked evidence along with the existing analysis state. |
| `app/layout.tsx`: `RootLayout({children})` | Exports page metadata and wraps pages with fonts, sidebar, and Vercel Analytics. |
| `components/Sidebar.tsx`: `Sidebar()`, `Wordmark()` | Responsive route navigation, mobile menu and body-scroll handling. |
| `components/PaperCard.tsx`: `PaperCard({paper, index})` | Renders score/title/abstract and any keyword tags. |
| `components/EntityTag.tsx`: `EntityTag({keyword, entityType})` | Maps known entity names to style classes; unknown values use Unclassified style. |

### Preserved experiment declarations

These are notebook-cell declarations, not import-safe application APIs. Most have no return annotations and can trigger model/data loading or training when the notebook cells are run; outputs depend on cell order and external data/checkpoint availability.

| File(s) | Declared helpers/classes |
|---|---|
| `NLP_Project_organized.ipynb` | `search_paper(query, top_k=5)`, `summarize_abstract(abstract, max_length=120, min_length=40)`, `extract_keywords(text, top_n=5)`, `get_entity_type(keyword, confidence_threshold=0.25)`, `search_and_summarize(query, top_k=5)`, `retrieve_context(query, top_k=5)`, `ask_research_assistant(question, top_k=5, max_tokens=800)`, `display_answer(result)`, `papers_by_topic(topic_id, n=5)`, `extract_text_from_pdf(pdf_path)`, `find_similar_papers_from_pdf(pdf_path, top_k=5)`. |
| `BART_Eval_CNN.ipynb`, `BART_Eval_GIGA.ipynb` | `split_into_sentences(text)`, `tokenize_sentences(sentences, tokenizer)`, `BartForExtractiveSummarization(pretrained_model="facebook/bart-base")` with `forward(input_ids, attention_mask)`, and `evaluate_model(model_path, ...)`; the Gigaword notebook also defines `load_and_split_gigaword()`. |
| `Bert_Eval_CNN.ipynb`, `Bert_Eval_GIGA.ipynb` | `split_into_sentences(text)`, `tokenize_sentences(sentences, tokenizer)`, `BertForExtractiveSummarization(pretrained_model="bert-base-uncased")` with `forward(input_ids, attention_mask)`, and `evaluate_model(model_path, ...)`. |
| `Roberta_Eval_CNN.ipynb`, `Roberta_Eval_GIGA.ipynb` | `split_into_sentences(text)`, `tokenize_sentences(sentences, tokenizer)`, `RobertaForExtractiveSummarization(pretrained_model="roberta-base")` with `forward(input_ids, attention_mask)`, and `evaluate_model(model_path, ...)`. |
| `FLAN_T5_SMALL_CNN_EVAL.ipynb`, `FLAN_T5_SMALL_GIGA_Eval (1).ipynb` | `split_into_sentences(text)`, `tokenize_sentences(sentences, tokenizer)`, `T5ForExtractiveSummarization(pretrained_model="google/flan-t5-small")` with `forward(input_ids, attention_mask)`, and `evaluate_model(model_path, pretrained_model=..., max_samples=10000)`. |
| Both `BERT_BART_ROBERTA_FLAN_T5_GPT2_QUALITATIVE_*.ipynb` notebooks | `split_into_sentences(text)`, `tokenize_sentences(sentences, tokenizer)`, architecture classes `BertForExtractiveSummarization`, `RobertaForExtractiveSummarization`, `BartForExtractiveSummarization`, `FlanT5ForExtractiveSummarization`, `GPT2ForExtractiveSummarization` (each exposes `__init__(pretrained_model=...)` and `forward(input_ids, attention_mask)`), and `generate_summary(model, tokenizer, sentences, device)`. |
| `GPT-2_CNN.ipynb`, `GPT-2giga.ipynb` | `split_into_sentences(text)`, `label_sentences(sentences, reference, top_k=3)`, `process_article(i)`, `GPT2ExtractiveSummarizer` (`forward(input_ids, attention_mask)`), `ExtractiveDataset` (`__len__`, `__getitem__(idx)`), `evaluate_rougel(model, val_data, tokenizer, device, max_samples=2000)`, and `evaluate_on_test(model, dataset, tokenizer, device, max_samples=10000)`. Some declarations are repeated across cells. |
| Upstream `clone/*_CNN.py`, `*_GIGA.py`, `GPT2_Giga.py` | Architecture-specific extractive model class (`forward(input_ids, attention_mask)`), `SummarizationDataset`/`ExtractiveDataset` accessors, sentence splitting/tokenization/labeling, validation ROUGE, and model evaluation helpers. Names differ by model; exact signatures are in the preserved source files, and these scripts are not used by the application API. |

## Setup and operations

Commands below are from the repository root. The optional document API requires Python dependencies; the browser app requires Node.js/npm.

### Install and local development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r clone\requirements.txt
python -m pip install -r backend\research-requirements.txt
npm ci
Copy-Item .env.local.example .env.local
```

Set `NEXT_PUBLIC_RESEARCH_API_URL=http://localhost:8000` in local `.env.local` to enable the document analysis page. The committed example already contains this illustrative URL. Start the document API and frontend in separate terminals:

```powershell
python -m uvicorn backend.research_api:app --host 127.0.0.1 --port 8000
npm run dev
```

Visit `http://localhost:3000`. The archive Search/Ask/Topics/Upload screens still call the configured remote Gradio Space. Transformer-backed methods load/download models only when selected.

### Production-style frontend and optional API

```powershell
npm run build
npm run start
```

For a separate API deployment, install `backend/research-requirements.txt` and run Uvicorn with a production ASGI server configuration, for example:

```powershell
python -m uvicorn backend.research_api:app --host 0.0.0.0 --port 8000
```

Set `RESEARCH_API_ALLOWED_ORIGINS` to the exact deployed frontend origin. No reverse proxy, TLS termination, authentication, or process manager is configured in this repository; supply those at the deployment boundary.

### Legacy indexed-paper API and Docker

The root legacy dependency list is `backend/requirements.txt`. The legacy app expects either the four precomputed files/model in `DATA_DIR` or enough network/disk/memory to build from the public dataset and download models. `backend/precompute.py` writes an output `data/` directory from the repository root; the Dockerfile expects deployment artifacts under `backend/data/`.

```powershell
python -m pip install -r backend\requirements.txt
$env:DATA_DIR = "backend\data"
$env:GROQ_API_KEY = "<set outside source control>"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Docker build context is the `backend` folder because its Dockerfile copies its current context:

```powershell
docker build -t ai-research-legacy-api backend
docker run --rm -p 7860:7860 -e GROQ_API_KEY=<secret> ai-research-legacy-api
```

Precomputed model/index artifacts must be placed into `backend/data/` before building the image. Docker exposes 7860 by default. The legacy container sets Hugging Face cache to `/app/.cache/huggingface`.

### Toolkit commands

```powershell
python clone\scripts\summarize.py paper.txt --method extractive
python clone\scripts\summarize.py paper.txt --method transformer-extractive
python clone\scripts\summarize.py paper.txt --method abstractive --model sshleifer/distilbart-cnn-12-6
python clone\scripts\evaluate.py --dataset cnn_dailymail --model extractive --split test --samples 20
python clone\scripts\train.py --dataset cnn_dailymail --examples 500 --epochs 1
```

Model-backed evaluation/training downloads model/dataset artifacts; use bounded samples before attempting large runs. Output defaults are `clone/results/` for evaluation and `clone/checkpoints/experiment/` for training and are ignored by Git.

### Tests and checks

```powershell
python -m compileall -q clone backend\research_api.py backend\main.py
python -m unittest discover -s clone\tests -v
npm run build
npm run lint
```

CI additionally checks all `clone/` notebooks for valid nbformat-4 JSON, imports the optional document API, validates `clone/configs/default.json`, checks study docs/dependencies, and builds the frontend on Node 20. The manual evaluation workflow accepts bounded samples 10/20/50/100, datasets `cnn_dailymail`/`gigaword`, models `extractive`/`transformer-extractive`/`distilbart`/`bart-large`/`flan-t5-small`, and `validation`/`test` splits; it uploads `clone/results/` as a 30-day artifact. Neither workflow deploys the application or trains a model.

### Logging and troubleshooting

Both FastAPI apps configure root logging through `backend/logging_config.py`. JSON log records contain UTC timestamps, level, module/logger, message, optional event/context, and traceback when an exception is logged. Logs go to the process's configured stream handler (normally stderr); no application log file is created. Set `LOG_LEVEL` to one of `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. Request middleware logs method, route path, status code and elapsed milliseconds; it deliberately does not log request bodies, query strings, uploaded filenames, or response bodies.

Key events include `application_starting`/`application_started`, `model_loading`, `artifacts_loading`/`artifacts_missing`, `pipeline_ready`, `dataset_loading`, `embeddings_encoding`, `index_building`, `topic_model_training`, `precomputation_completed`, `request_completed`, `request_failed`, and `application_stopped`. A `startup_failed` or `external_service_failed` entry includes a traceback. Do not enable application-level request-body logging; text, PDFs, and API credentials must remain out of logs.

| Symptom | Check |
|---|---|
| Browser analysis says API is not configured | Set `NEXT_PUBLIC_RESEARCH_API_URL` in `.env.local`; restart Next.js after changing it. |
| Browser cannot reach document API | Check Uvicorn is running at the configured base URL and `RESEARCH_API_ALLOWED_ORIGINS` contains the frontend origin. |
| PDF upload returns 413 | File exceeds `MAX_PDF_UPLOAD_BYTES` (default 20 MiB); frontend also applies a 20 MiB guard. |
| PDF analysis returns 422 for no text | The PDF may be scanned; OCR is not implemented. |
| Legacy API startup is slow/fails | Check all four precomputed artifacts in `DATA_DIR`, model download access, writable HF cache, and available memory. Without the artifacts, startup builds the dataset index. |
| Legacy `/ask` fails | Provide `GROQ_API_KEY` through deployment secrets and check connectivity to Groq. |
| Transformer summary reports missing dependencies | Install `clone/requirements.txt`; optional models download lazily and need network/cache space. |
| Legacy Docker cannot find artifacts | Ensure build context is `backend` and artifacts are at `backend/data/` before `docker build`. |

## Security and operational boundaries

- `.env`, `.env.*`, API credential/certificate extensions, local data, logs, dependencies, model/cache files, and build outputs are ignored; `.env.example` and `.env.local.example` remain trackable.
- Ignore patterns do not retroactively untrack files. The root virtual environment was already tracked; this change removes it from Git's index while keeping the local directory in place.
- CORS is not authentication. The legacy API's `ALLOWED_ORIGINS` defaults to `*`; the document API has an explicit localhost default. Configure production origins and an external authentication/network boundary as appropriate.
- Uploaded documents, query text, model outputs, and API credentials are not included in application request logs. Avoid adding request-body logging.
- Historical upstream scripts/notebooks may perform training or I/O at import/run time and may have local path assumptions; use the supported CLI for fresh reproducible runs.

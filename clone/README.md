# Transformer Summarization Study + Research-Paper Toolkit

This directory preserves the upstream BERT, RoBERTa, BART, FLAN-T5 and GPT-2 study scripts, notebooks, report and MIT license. A clean, configurable toolkit is added under \`src/\`; use it for supported reproducible runs rather than executing legacy notebooks blindly.

## Available functionality

- CPU extractive baseline; no model download.
- Lazy transformer extractive summarization using sentence embeddings.
- Lazy abstractive summarization using DistilBART, BART-CNN or FLAN-T5, with tokenizer-aware chunking and reduction.
- PDF text extraction, best-effort section detection, per-section summaries and page-linked evidence.
- Author-stated limitations/future work kept separate from low-confidence AI-generated research opportunities.
- Evidence-based Q&A that returns supporting passages and page numbers, or clearly says no evidence was found.
- ROUGE-1/2/L, optional METEOR and opt-in BERTScore; JSON/CSV outputs include experiment metadata.
- Seeded sentence-ranker fine-tuning with train/validation separation at the article level.

## Install

From the repository root:

\`\`\`bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r clone/requirements.txt
\`\`\`

For the optional FastAPI service, also install \`backend/research-requirements.txt\`.

## Summarize text

\`\`\`bash
python clone/scripts/summarize.py paper.txt --method extractive --max-sentences 5
python clone/scripts/summarize.py paper.txt --method transformer-extractive
python clone/scripts/summarize.py paper.txt --method abstractive --model sshleifer/distilbart-cnn-12-6
\`\`\`

Transformer models are downloaded only when explicitly selected and cached by Hugging Face. CPU is supported; CUDA is used when available.

## Analyze PDFs and start the API

\`\`\`bash
uvicorn backend.research_api:app --host 0.0.0.0 --port 8000
\`\`\`

Open \`http://localhost:8000/docs\`. The API is isolated from the existing 15,000-paper archive and never rebuilds or writes to it. Scanned PDFs without selectable text are rejected; OCR is not bundled.

Set \`NEXT_PUBLIC_RESEARCH_API_URL=http://localhost:8000\` in \`.env.local\`, start Next.js with \`npm ci && npm run dev\`, then open \`/analyze\`. Existing search, Ask, Topics and PDF matching continue to use the hosted Gradio Space.

## Fine-tune a sentence classifier

\`\`\`bash
python clone/scripts/train.py --dataset cnn_dailymail --model bert-base-uncased --examples 500 --epochs 1
\`\`\`

This creates ROUGE-L oracle sentence labels, uses a deterministic article-level train/validation split, and saves a checkpoint plus metadata. Start with a small sample; full datasets and pretrained weights require substantial disk, memory and compute. Training is not part of default CI.

## Evaluate

\`\`\`bash
python clone/scripts/evaluate.py --dataset cnn_dailymail --model extractive --split test --samples 20
python clone/scripts/evaluate.py --dataset cnn_dailymail --model transformer-extractive --split test --samples 20
python clone/scripts/evaluate.py --dataset gigaword --model distilbart --split test --samples 20
\`\`\`

Outputs are saved under \`clone/results/\` as JSON and CSV. The runner records the model, dataset/config/split, sample count, seed, environment, hardware and latency. BERTScore is opt-in because it downloads an additional model. A metric that could not be calculated is recorded as unavailable, not fabricated.

## Tests

\`\`\`bash
python -m unittest discover -s clone/tests -v
python -m compileall -q clone/src clone/scripts backend/research_api.py
\`\`\`

Tests use synthetic samples and do not download models or datasets.

## Legacy upstream experiments and attribution

Files such as \`BERT_CNN.py\`, \`BART_CNN.py\`, \`Roberta_Giga.py\` and their notebooks are retained. Several inherit intentionally blank local cache/checkpoint/preprocessed paths and begin training during module execution; they are historical upstream source and are **not safe to execute unchanged**. The new CLI replaces the main setup assumptions for a fresh sentence-ranker experiment. It does not claim to reproduce every upstream experiment architecture/result.

Metrics in the inherited README and report are upstream-reported until independently reproduced. Do not represent them as results from this repository. See \`UPSTREAM.md\` for provenance and limitations.

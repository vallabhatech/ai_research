# Upstream project and integration notes

This directory contains the transformer extractive-summarization study adapted from:

- **Upstream repository:** https://github.com/Shuvam-Chowdhury/transformer-extractive-summarization-study
- **Upstream author:** Shuvam Chowdhury
- **License:** MIT (see LICENSE)

The upstream study evaluates BERT, RoBERTa, BART, FLAN-T5, and GPT-2 on CNN/DailyMail and Gigaword, with training scripts, evaluation notebooks, and reported ROUGE, METEOR, and BERTScore metrics.

## Important reproducibility notes

- The upstream scripts contain intentionally blank local paths for tokenizer assets, serialized preprocessing files, caches, and model outputs. Configure those paths and prepare the expected data before running training.
- Training downloads or loads large datasets and pretrained model weights. It is intentionally not launched by the default GitHub Actions workflow.
- The workflow at the repository root performs lightweight static validation only: Python syntax compilation, notebook JSON validation, and required-file checks. A green CI run does not mean model training completed or reported metrics were independently reproduced.
- Treat metrics in the upstream README/report as upstream-reported results until this repository reproduces them with recorded dataset versions, splits, seeds, hardware, and evaluation settings.
- Keep generated checkpoints, caches, and datasets out of Git; the local .gitignore is configured for these artifacts.

## Running experiments

Use a suitable GPU runtime (for example, Colab) after fixing the blank paths and reviewing each script's data assumptions. Record the exact command, environment, dataset split, random seed, and output metrics for every experiment.

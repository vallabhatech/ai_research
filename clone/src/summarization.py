"""Lazy, CPU-friendly summarization backends.

The default extractive method has no model-download requirement. Transformer
backends load only when explicitly selected and are cached for the process.
"""

from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Literal

from .text import clean_text, select_summary_sentences, split_sentences


@dataclass(frozen=True)
class SummaryConfig:
    method: Literal["extractive", "transformer-extractive", "abstractive"] = "extractive"
    model_name: str | None = None
    checkpoint_path: str | None = None
    max_sentences: int = 5
    max_input_tokens: int = 900
    max_new_tokens: int = 160
    min_new_tokens: int = 30
    device: str = "auto"
    seed: int = 42


@lru_cache(maxsize=3)
def _load_encoder(model_name: str, device_name: str):
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
    except ImportError as exc:  # pragma: no cover - depends on optional installation
        raise RuntimeError("Install clone/requirements.txt to use transformer summarization.") from exc
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name)
    device = _resolve_device(device_name, torch)
    model.to(device)
    model.eval()
    return tokenizer, model, device


@lru_cache(maxsize=2)
def _load_seq2seq(model_name: str, device_name: str):
    try:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    except ImportError as exc:  # pragma: no cover - depends on optional installation
        raise RuntimeError("Install clone/requirements.txt to use abstractive summarization.") from exc
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
    device = _resolve_device(device_name, torch)
    model.to(device)
    model.eval()
    return tokenizer, model, device


def _resolve_device(requested: str, torch_module):
    if requested == "auto":
        return torch_module.device("cuda" if torch_module.cuda.is_available() else "cpu")
    if requested.startswith("cuda") and not torch_module.cuda.is_available():
        raise RuntimeError("CUDA was requested, but no CUDA device is available.")
    return torch_module.device(requested)


@lru_cache(maxsize=2)
def _load_trained_ranker(model_name: str, device_name: str, checkpoint_path: str):
    try:
        import torch
        from transformers import AutoTokenizer
        from .training import ExtractiveSentenceClassifier
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Install clone/requirements.txt to load a trained ranker.") from exc
    checkpoint = torch.load(checkpoint_path, map_location="cpu")
    if checkpoint.get("model_name") != model_name:
        raise ValueError("Checkpoint model_name does not match the selected encoder model.")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
    model = ExtractiveSentenceClassifier.build(model_name)
    model.load_state_dict(checkpoint["state_dict"])
    device = _resolve_device(device_name, torch)
    model.to(device)
    model.eval()
    return tokenizer, model, device


def _transformer_extractive(text: str, config: SummaryConfig) -> tuple[str, str]:
    try:
        import torch
        import torch.nn.functional as F
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Install PyTorch to use transformer-extractive summarization.") from exc
    model_name = config.model_name or "sentence-transformers/all-MiniLM-L6-v2"
    if config.checkpoint_path:
        tokenizer, model, device = _load_trained_ranker(model_name, config.device, config.checkpoint_path)
    else:
        tokenizer, model, device = _load_encoder(model_name, config.device)
    sentences = split_sentences(text)
    if not sentences:
        return clean_text(text), model_name
    embeddings = []
    with torch.inference_mode():
        for start in range(0, len(sentences), 16):
            batch = tokenizer(sentences[start:start + 16], padding=True, truncation=True,
                              max_length=256, return_tensors="pt")
            batch = {key: value.to(device) for key, value in batch.items()}
            if config.checkpoint_path:
                logits = model(batch["input_ids"], batch["attention_mask"])
                embeddings.append(logits.detach().cpu())
            else:
                output = model(**batch).last_hidden_state
                mask = batch["attention_mask"].unsqueeze(-1).to(output.dtype)
                pooled = (output * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
                embeddings.append(F.normalize(pooled, p=2, dim=1).cpu())
    if config.checkpoint_path:
        scores = torch.cat(embeddings, dim=0).tolist()
    else:
        vectors = torch.cat(embeddings, dim=0)
        centroid = F.normalize(vectors.mean(dim=0, keepdim=True), p=2, dim=1)
        scores = (vectors @ centroid.T).squeeze(1).tolist()
    count = max(1, min(config.max_sentences, len(sentences)))
    chosen = sorted(sorted(range(len(sentences)), key=lambda idx: scores[idx], reverse=True)[:count])
    return " ".join(sentences[idx] for idx in chosen), model_name


def _token_chunks(text: str, tokenizer, max_tokens: int) -> list[str]:
    sentences = split_sentences(text) or [clean_text(text)]
    chunks: list[str] = []
    current: list[str] = []
    current_size = 0
    for sentence in sentences:
        ids = tokenizer.encode(sentence, add_special_tokens=False)
        if len(ids) > max_tokens:
            if current:
                chunks.append(" ".join(current))
                current, current_size = [], 0
            for offset in range(0, len(ids), max_tokens):
                chunks.append(tokenizer.decode(ids[offset:offset + max_tokens], skip_special_tokens=True))
            continue
        if current and current_size + len(ids) > max_tokens:
            chunks.append(" ".join(current))
            current, current_size = [], 0
        current.append(sentence)
        current_size += len(ids)
    if current:
        chunks.append(" ".join(current))
    return [chunk for chunk in chunks if chunk.strip()]


def _abstractive(text: str, config: SummaryConfig) -> tuple[str, str, int]:
    import torch
    model_name = config.model_name or "sshleifer/distilbart-cnn-12-6"
    tokenizer, model, device = _load_seq2seq(model_name, config.device)
    # Reserve room for special tokens; never silently truncate the document.
    token_limit = max(128, min(config.max_input_tokens, 1024))
    chunks = _token_chunks(text, tokenizer, token_limit - 16)

    def generate(parts: list[str]) -> list[str]:
        outputs = []
        for part in parts:
            encoded = tokenizer(part, return_tensors="pt", truncation=False)
            encoded = {key: value.to(device) for key, value in encoded.items()}
            with torch.inference_mode():
                generated = model.generate(
                    **encoded,
                    max_new_tokens=max(16, config.max_new_tokens),
                    min_new_tokens=min(config.min_new_tokens, max(0, config.max_new_tokens - 1)),
                    num_beams=4,
                    do_sample=False,
                )
            outputs.append(tokenizer.decode(generated[0], skip_special_tokens=True).strip())
        return outputs

    summaries = generate(chunks)
    # A second reduction pass handles documents producing many chunk summaries.
    if len(summaries) > 1:
        combined = " ".join(summaries)
        if len(tokenizer.encode(combined, add_special_tokens=False)) > token_limit - 16:
            summaries = generate(_token_chunks(combined, tokenizer, token_limit - 16))
    return " ".join(s for s in summaries if s), model_name, len(chunks)


def generate_summary(text: str, config: SummaryConfig | None = None) -> dict:
    """Generate a summary and return provenance plus measured latency."""
    config = config or SummaryConfig()
    source = clean_text(text)
    if not source:
        raise ValueError("Cannot summarize an empty document.")
    if len(source) < 40:
        return {"summary": source, "method": config.method, "model": "none",
                "elapsed_seconds": 0.0, "chunks": 1, "config": asdict(config)}
    started = time.perf_counter()
    chunks = 1
    if config.method == "extractive":
        result = " ".join(select_summary_sentences(source, config.max_sentences))
        model_name = "lexical-extractive-baseline"
    elif config.method == "transformer-extractive":
        result, model_name = _transformer_extractive(source, config)
    elif config.method == "abstractive":
        result, model_name, chunks = _abstractive(source, config)
    else:
        raise ValueError(f"Unsupported summarization method: {config.method}")
    if not result.strip():
        raise RuntimeError("The summarization backend returned an empty result.")
    return {"summary": result, "method": config.method, "model": model_name,
            "elapsed_seconds": round(time.perf_counter() - started, 4),
            "chunks": chunks, "config": asdict(config)}


def available_models() -> list[dict[str, str]]:
    return [
        {"id": "extractive", "label": "Extractive baseline (CPU, no model download)", "method": "extractive"},
        {"id": "sentence-transformers/all-MiniLM-L6-v2", "label": "MiniLM transformer extractive", "method": "transformer-extractive"},
        {"id": "sshleifer/distilbart-cnn-12-6", "label": "DistilBART abstractive", "method": "abstractive"},
        {"id": "facebook/bart-large-cnn", "label": "BART-Large-CNN abstractive", "method": "abstractive"},
        {"id": "google/flan-t5-small", "label": "FLAN-T5-Small abstractive", "method": "abstractive"},
    ]
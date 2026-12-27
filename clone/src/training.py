"""Configurable sentence-ranker fine-tuning for CNN/DailyMail or Gigaword."""
from __future__ import annotations

import json
import random
import time
from bisect import bisect_right
from pathlib import Path

from .text import split_sentences


class ExtractiveSentenceClassifier:
    """Import-safe factory: PyTorch is imported only when training starts."""

    @staticmethod
    def build(model_name: str):
        try:
            import torch.nn as nn
            from transformers import AutoModel
        except ImportError as exc:
            raise RuntimeError("Install clone/requirements.txt to train transformer models.") from exc

        class Classifier(nn.Module):
            def __init__(self):
                super().__init__()
                self.encoder = AutoModel.from_pretrained(model_name)
                hidden = getattr(self.encoder.config, "hidden_size", None) or getattr(self.encoder.config, "d_model", None)
                if hidden is None:
                    raise ValueError(f"Cannot determine encoder hidden size for {model_name}")
                self.classifier = nn.Linear(hidden, 1)

            def forward(self, input_ids, attention_mask):
                encoded = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
                return self.classifier(encoded.last_hidden_state[:, 0, :]).squeeze(-1)

        return Classifier()


class _SentenceDataset:
    """Flatten article-level sentence labels lazily without duplicate strings."""

    def __init__(self, articles):
        self.articles = articles
        self.ends = []
        total = 0
        for sentences, _ in articles:
            total += len(sentences)
            self.ends.append(total)
        self.length = total

    def __len__(self):
        return self.length

    def __getitem__(self, index):
        article_index = bisect_right(self.ends, index)
        start = self.ends[article_index - 1] if article_index else 0
        sentences, labels = self.articles[article_index]
        local_index = index - start
        return sentences[local_index], labels[local_index]


def train_extractive(*, dataset_name: str, model_name: str, split: str,
                     max_examples: int, epochs: int, batch_size: int,
                     learning_rate: float, seed: int, output_dir: str,
                     max_sentences_per_article: int = 40) -> dict:
    """Train using ROUGE-L oracle labels and a seeded article-level split."""
    try:
        import torch
        from torch.utils.data import DataLoader
        from transformers import AutoTokenizer
        from datasets import load_dataset
        from rouge_score import rouge_scorer
    except ImportError as exc:
        raise RuntimeError("Install clone/requirements.txt to train transformer models.") from exc

    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    if dataset_name == "cnn_dailymail":
        data = load_dataset("cnn_dailymail", "3.0.0", split=f"{split}[:{max_examples}]")
        source_key, target_key = "article", "highlights"
    elif dataset_name == "gigaword":
        data = load_dataset("gigaword", split=f"{split}[:{max_examples}]")
        source_key, target_key = "document", "summary"
    else:
        raise ValueError("dataset_name must be cnn_dailymail or gigaword")

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
    scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)
    article_examples = []
    for example in data:
        sentences = split_sentences(example[source_key])[:max_sentences_per_article]
        if not sentences:
            continue
        scores = [scorer.score(example[target_key], sentence)["rougeL"].fmeasure for sentence in sentences]
        selected = set(sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:min(3, len(scores))])
        article_examples.append((sentences, [1.0 if i in selected else 0.0 for i in range(len(sentences))]))

    if len(article_examples) < 2:
        raise ValueError("The selected dataset slice did not yield enough extractable articles.")
    indices = list(range(len(article_examples)))
    random.Random(seed).shuffle(indices)
    val_count = max(1, int(0.1 * len(indices)))
    val_articles = [article_examples[i] for i in indices[:val_count]]
    train_articles = [article_examples[i] for i in indices[val_count:]]
    train_ds, val_ds = _SentenceDataset(train_articles), _SentenceDataset(val_articles)
    if not len(train_ds) or not len(val_ds):
        raise ValueError("Not enough sentence examples after the article-level split.")

    def collate(batch):
        sentences, labels = zip(*batch)
        encoded = tokenizer(list(sentences), padding=True, truncation=True,
                            max_length=128, return_tensors="pt")
        return encoded["input_ids"], encoded["attention_mask"], torch.tensor(labels, dtype=torch.float32)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, collate_fn=collate)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, collate_fn=collate)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ExtractiveSentenceClassifier.build(model_name).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    criterion = torch.nn.BCEWithLogitsLoss()
    history = []
    started = time.perf_counter()

    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        for input_ids, mask, target in train_loader:
            input_ids, mask, target = input_ids.to(device), mask.to(device), target.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(input_ids, mask), target)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_loss += float(loss.item())
        model.eval()
        val_loss = 0.0
        with torch.inference_mode():
            for input_ids, mask, target in val_loader:
                val_loss += float(criterion(model(input_ids.to(device), mask.to(device)), target.to(device)).item())
        metrics = {"epoch": epoch + 1, "train_bce_loss": train_loss / len(train_loader),
                   "validation_bce_loss": val_loss / len(val_loader)}
        history.append(metrics)
        print(f"Epoch {epoch + 1}/{epochs}: {metrics}")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    checkpoint = destination / "extractive-ranker.pt"
    torch.save({"model_name": model_name, "state_dict": model.state_dict(), "seed": seed,
                "dataset": dataset_name, "split": split,
                "labeling": "top-3 ROUGE-L sentence oracle"}, checkpoint)
    metadata = {
        "model_name": model_name, "dataset": dataset_name, "split": split,
        "article_count": len(article_examples), "train_article_count": len(train_articles),
        "validation_article_count": len(val_articles), "train_sentence_count": len(train_ds),
        "validation_sentence_count": len(val_ds), "seed": seed, "epochs": epochs,
        "batch_size": batch_size, "learning_rate": learning_rate, "device": str(device),
        "elapsed_seconds": round(time.perf_counter() - started, 3), "history": history,
        "checkpoint": str(checkpoint),
        "note": "BCE losses are training diagnostics, not ROUGE evaluation scores."
    }
    (destination / "training-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata

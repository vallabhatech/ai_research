"""Deterministic, rule-based reproducibility and methodology audit."""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable
from uuid import uuid4

from clone.src.pdf_analysis import detect_sections

SCORE_NOTE = (
    "Heuristic completeness score based on text extracted from the uploaded PDF; "
    "does not guarantee functional reproducibility, code availability, or experimental validity."
)

DIMENSIONS = (
    ("code_availability", "Code Availability", 15),
    ("dataset_availability", "Dataset & Splits", 15),
    ("model_architecture", "Model Architecture", 12),
    ("hyperparameters", "Hyperparameters", 15),
    ("evaluation_metrics", "Evaluation Metrics & Stats", 12),
    ("baselines_and_comparisons", "Baselines & Ablations", 10),
    ("compute_and_environment", "Compute & Environment", 11),
    ("randomness_and_controls", "Randomness & Controls", 10),
)

_DATASETS = (
    "ImageNet", "CIFAR-10", "CIFAR-100", "MNIST", "COCO", "SQuAD", "GLUE",
    "SuperGLUE", "WikiText", "CelebA", "FaceForensics++", "DFDC", "MIMIC",
    "PubMed", "CNN/DailyMail", "Gigaword", "WMT", "LibriSpeech", "Coco",
)
_METRICS = (
    "AUC-ROC", "AUROC", "Accuracy", "Precision", "Recall", "F1", "BLEU",
    "ROUGE", "METEOR", "Perplexity", "RMSE", "MAE", "MSE", "R-squared",
    "R2", "Top-1", "Top-5", "EER", "Cohen's kappa", "mAP", "IoU", "AUC",
)
_FRAMEWORKS = (
    "PyTorch", "TensorFlow", "Keras", "JAX", "Flax", "scikit-learn",
    "Hugging Face Transformers", "Diffusers", "Lightning", "OpenCV",
    "LangChain", "Gradio", "FastAPI", "NumPy", "Pandas", "SciPy", "CUDA",
    "cuDNN", "Python",
)
_URL_RE = re.compile(
    r"https?://(?:github\.com|gitlab\.com|bitbucket\.org|huggingface\.co|"
    r"zenodo\.org|figshare\.com|osf\.io|kaggle\.com/datasets)/[^\s<>\"]+",
    re.I,
)

_HYPERPARAMETER_PATTERNS = {
    "learning_rate": re.compile(r"\b(?:learning[_ -]?rate|lr)\s*(?:=|:|is)?\s*(?:about\s*)?(?:5\s*[x×]\s*10\s*[\^\-=]?\s*-?\d+|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)", re.I),
    "batch_size": re.compile(r"\b(?:batch(?:[_ -]?size)?|batch)\s*(?:=|:|is)?\s*(?:of\s*)?\d+", re.I),
    "epochs": re.compile(r"\b(?:epochs?|steps?|iterations?)\s*(?:=|:|is)?\s*(?:for\s*)?\d+", re.I),
    "optimizer": re.compile(r"\b(?:AdamW|Adam|SGD|RMSprop|Adagrad|Lion)\b", re.I),
    "dropout": re.compile(r"\b(?:dropout(?:[_ -]?rate)?|drop)\s*(?:=|:|is)?\s*(?:of\s*)?(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+))?", re.I),
    "weight_decay": re.compile(r"\b(?:weight[_ -]?decay)\s*(?:=|:|is)?\s*(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)?", re.I),
    "scheduler": re.compile(r"\b(?:cosine(?: decay)?|linear warmup|step decay|ReduceLROnPlateau|warmup(?:[_ -]?steps?|[_ -]?ratio)?|lr scheduler)\b", re.I),
    "warmup_steps": re.compile(r"\b(?:warmup[_ -]?steps?|warmup[_ -]?ratio)\s*(?:=|:|is)?\s*(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)?", re.I),
    "temperature": re.compile(r"\b(?:temperature|top[_ -]?p|top[_ -]?k)\s*(?:=|:|is)?\s*(?:[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)?", re.I),
}

_SECTION_LABELS = {
    "abstract": "Abstract", "introduction": "Introduction",
    "methodology": "Methodology", "results": "Results",
    "discussion": "Discussion", "conclusion": "Conclusion",
    "limitations": "Limitations", "future_work": "Future Work",
    "references": "References",
}


def _clean_snippet(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _location(pages: list[dict], needle: str) -> tuple[int | None, str | None, str]:
    sections = detect_sections(pages)
    normalized = needle.casefold()
    for page in pages:
        text = page.get("text", "")
        match = re.search(re.escape(normalized), text, re.I)
        if match:
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 100)
            snippet = _clean_snippet(text[start:end])
            page_number = page.get("page")
            page_number = page_number if isinstance(page_number, int) and not isinstance(page_number, bool) else None
            section = None
            for key, value in sections.items():
                if page_number in value.get("pages", []):
                    section = _SECTION_LABELS.get(key, key.replace("_", " ").title())
                    break
            return page_number, section, snippet
    return None, None, _clean_snippet(needle)


def _artifact(value: str, pages: list[dict], context: str | None = None) -> dict:
    page, section, snippet = _location(pages, context or value)
    return {"value": value, "page": page, "section": section, "snippet": snippet}


def _dedupe(items: Iterable[dict]) -> list[dict]:
    seen = set()
    result = []
    for item in items:
        key = item["value"].casefold()
        if not key:
            continue
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def extract_artifacts(pages: list[dict]) -> dict:
    full_text = "\n".join(str(p.get("text", "")) for p in pages)
    datasets, metrics, hyperparameters, hardware, frameworks, repositories, seeds = [], [], [], [], [], [], []

    for name in _DATASETS:
        if re.search(r"\b" + re.escape(name).replace(r"\ ", r"\s+") + r"\b", full_text, re.I):
            datasets.append(_artifact(name, pages))
    for name in sorted(set(_METRICS), key=len, reverse=True):
        pattern = re.escape(name).replace(r"\-", r"[\-\u2013]")
        match = re.search(r"\b" + pattern + r"\b", full_text, re.I)
        if match:
            metrics.append(_artifact(name, pages, match.group(0)))
    for key, pattern in _HYPERPARAMETER_PATTERNS.items():
        for match in pattern.finditer(full_text):
            context = _clean_snippet(match.group(0))
            hyperparameters.append(_artifact(f"{key}: {context}", pages, context))
    for pattern in (
        re.compile(r"\b(?:NVIDIA\s+(?:A100|H100|V100|T4|RTX|GTX|L4|L40|Titan)[A-Za-z0-9\s-]*|AMD\s+(?:MI\d+)[A-Za-z0-9\s-]*|TPU\s*v?[245]|Apple\s+M[1-4])\b", re.I),
        re.compile(r"\b\d+\s*[xX]\s*(?:NVIDIA\s+)?(?:RTX|A100|H100|V100|T4|L4|L40)\b", re.I),
        re.compile(r"\b(?:\d+(?:\.\d+)?\s*(?:GB|TB)\s*(?:VRAM|GPU memory)|\d+\s+CPU(?:\s+cores?)?|\d+(?:\.\d+)?\s*(?:GPU[- ])?hours?)\b", re.I),
    ):
        for match in pattern.finditer(full_text):
            hardware.append(_artifact(_clean_snippet(match.group(0)), pages, match.group(0)))
    for name in _FRAMEWORKS:
        match = re.search(r"\b" + re.escape(name).replace(r"\ ", r"\s+") + r"(?:\s*\d+(?:\.\d+)*)?\b", full_text, re.I)
        if match:
            frameworks.append(_artifact(_clean_snippet(match.group(0)), pages, match.group(0)))
    for match in _URL_RE.finditer(full_text):
        url = match.group(0).rstrip(".,);]}")
        if re.match(r"https?://", url, re.I):
            repositories.append(_artifact(url, pages, url))
    for match in re.finditer(
        r"\b(?:random\s+seed(?:s)?|seed(?:s)?\s*(?:=|:)?\s*\d+(?:\s*,\s*\d+)*|"
        r"averaged?\s+(?:over\s+)?\d+\s+(?:runs?|seeds?|trials?)|"
        r"\d+\s+(?:independent\s+)?(?:runs?|seeds?|trials?))\b",
        full_text,
        re.I,
    ):
        seeds.append(_artifact(_clean_snippet(match.group(0)), pages, match.group(0)))

    return {
        "datasets": _dedupe(datasets),
        "metrics": _dedupe(metrics),
        "hyperparameters": _dedupe(hyperparameters),
        "hardware": _dedupe(hardware),
        "frameworks": _dedupe(frameworks),
        "repositories": _dedupe(repositories),
        "seeds_and_runs": _dedupe(seeds),
    }


def _evidence(pages: list[dict], pattern: re.Pattern | str, limit: int = 3) -> list[dict]:
    compiled = re.compile(pattern, re.I) if isinstance(pattern, str) else pattern
    sections = detect_sections(pages)
    found = []
    for page in pages:
        text = page.get("text", "")
        page_number = page.get("page")
        page_number = page_number if isinstance(page_number, int) and not isinstance(page_number, bool) else None
        section = None
        for key, value in sections.items():
            if page_number in value.get("pages", []):
                section = _SECTION_LABELS.get(key, key.replace("_", " ").title())
                break
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = _clean_snippet(sentence)
            if len(sentence) < 12:
                continue
            if compiled.search(sentence):
                found.append({"text": sentence, "page": page_number, "section": section})
                if len(found) >= limit:
                    return found
    return found


def _find_status(full_text: str, present: bool, partial: bool = False) -> str:
    if present:
        return "present"
    if partial:
        return "partial"
    return "missing"


def audit_reproducibility(pages: list[dict]) -> tuple[list[dict], dict]:
    full_text = "\n".join(str(p.get("text", "")) for p in pages)
    artifacts = extract_artifacts(pages)
    dimensions = []

    code_url = bool(artifacts["repositories"])
    code_partial = bool(re.search(r"\b(?:code will be released|available upon request|code(?: is)? (?:available|provided)|source code)\b", full_text, re.I))
    status = _find_status(full_text, code_url, code_partial)
    dimensions.append(_dimension("code_availability", "Code Availability", 15, status,
        "Public repository or artifact link detected." if status == "present" else
        "Code is mentioned, but public release details are incomplete." if status == "partial" else
        "No public code repository or open-source release link was detected.",
        _evidence(pages, r"(?:github\.com|gitlab\.com|zenodo|code will be released|available upon request|source code)", 3),
        ["a public repository URL"] if status != "present" else []))

    dataset_partial = bool(re.search(r"\b(?:dataset|corpus|benchmark)\b", full_text, re.I)) and bool(artifacts["datasets"])
    split_text = bool(re.search(r"\b(?:train(?:ing)?/??val(?:idation)?/??test|train|validation|test|k-fold|samples?|instances?)\b", full_text, re.I))
    dataset_present = bool(artifacts["datasets"]) and split_text
    status = _find_status(full_text, dataset_present, dataset_partial)
    dimensions.append(_dimension("dataset_availability", "Dataset & Splits", 15, status,
        "Named dataset and split or size information detected." if status == "present" else
        "Named dataset detected, but split, size, or access details are incomplete." if status == "partial" else
        "No named dataset or explicit dataset availability details were detected.",
        _evidence(pages, r"(?:dataset|corpus|benchmark|train|validation|test|split|samples)", 3),
        ["split information", "dataset size"] if status != "present" else []))

    architecture_names = bool(re.search(r"\b(?:BERT|RoBERTa|BART|T5|GPT-2|GPT-3|Transformer|ResNet|LSTM|CNN|ViT|Diffusion)\b", full_text, re.I))
    structural = bool(re.search(r"\b(?:\d+\s*(?:layers?|blocks?|heads?|parameters?)|hidden[_ -]?dim(?:ension)?|embedding[_ -]?dim(?:ension)?|model size)\b", full_text, re.I))
    status = _find_status(full_text, architecture_names and structural, architecture_names)
    dimensions.append(_dimension("model_architecture", "Model Architecture", 12, status,
        "Architecture name and structural configuration detected." if status == "present" else
        "Architecture name is mentioned without enough structural configuration." if status == "partial" else
        "No specific model architecture was detected.",
        _evidence(pages, r"(?:BERT|RoBERTa|BART|T5|GPT|Transformer|ResNet|LSTM|CNN|ViT|layers?|hidden dim|parameters)", 3),
        ["backbone name", "layer/head/parameter details"] if status != "present" else []))

    hp_count = len(set(item["value"].split(": ", 1)[0] for item in artifacts["hyperparameters"]))
    status = "present" if hp_count >= 3 else "partial" if hp_count in (1, 2) else "missing"
    dimensions.append(_dimension("hyperparameters", "Hyperparameters", 15, status,
        f"{hp_count} concrete hyperparameter keys detected." if status == "present" else
        f"Only {hp_count} hyperparameter key(s) detected." if status == "partial" else
        "No concrete hyperparameter values were detected.",
        _evidence(pages, r"(?:learning rate|batch size|epochs?|optimizer|dropout|weight decay|scheduler|warmup|temperature)", 3),
        ["learning rate", "batch size", "optimizer", "epochs"] if status != "present" else []))

    metric_present = bool(artifacts["metrics"])
    variance = bool(re.search(r"(?:±|standard deviation|std(?:\.)?|confidence interval|95%\s*CI|p\s*[<=>]|t-test|bootstrap)", full_text, re.I))
    status = _find_status(full_text, metric_present and variance, metric_present)
    dimensions.append(_dimension("evaluation_metrics", "Evaluation Metrics & Stats", 12, status,
        "Named metrics and variance or significance information detected." if status == "present" else
        "Named metrics detected, but variance or significance reporting is missing." if status == "partial" else
        "No named evaluation metrics were detected.",
        _evidence(pages, r"(?:accuracy|precision|recall|f1|bleu|rouge|auc|rmse|mae|mAP|IoU|standard deviation|±|p-value|confidence interval)", 3),
        ["variance or standard deviation", "confidence intervals or significance tests"] if status != "present" else []))

    baseline = bool(re.search(r"\b(?:baseline|baselines|state-of-the-art|SOTA|compared?\s+(?:with|to)|versus|ablation)\b", full_text, re.I))
    named_comparison = baseline and bool(re.search(r"\b(?:BERT|RoBERTa|BART|T5|GPT|ResNet|LSTM|CNN|Transformer)\b", full_text, re.I))
    status = "present" if named_comparison or re.search(r"\bablation(?: study)?\b", full_text, re.I) else "partial" if baseline else "missing"
    dimensions.append(_dimension("baselines_and_comparisons", "Baselines & Ablations", 10, status,
        "Named baseline/SOTA comparison or ablation study detected." if status == "present" else
        "Baseline or ablation is mentioned vaguely without a clear comparison." if status == "partial" else
        "No baseline comparison or ablation study was detected.",
        _evidence(pages, r"(?:baseline|SOTA|state-of-the-art|compared|versus|ablation)", 3),
        ["named baseline or SOTA method", "ablation study"] if status != "present" else []))

    hardware = bool(artifacts["hardware"])
    software_or_time = bool(artifacts["frameworks"]) or bool(re.search(r"\b(?:training\s+time|GPU[- ]?hours?|hours?\s+of training)\b", full_text, re.I))
    status = "present" if hardware and software_or_time else "partial" if hardware or software_or_time else "missing"
    dimensions.append(_dimension("compute_and_environment", "Compute & Environment", 11, status,
        "Hardware and software/framework or training-time details detected." if status == "present" else
        "Only hardware or only software/training-time details were detected." if status == "partial" else
        "No hardware or software environment details were detected.",
        _evidence(pages, r"(?:GPU|TPU|CPU|A100|H100|V100|RTX|PyTorch|TensorFlow|JAX|CUDA|GPU hours|training time)", 3),
        ["GPU/TPU/CPU model and count", "framework/version or training time"] if status != "present" else []))

    randomness = bool(re.search(r"\b(?:random\s+seed(?:s)?|seed\s*(?:=|:)?\s*\d+|averaged?\s+over\s+\d+\s+(?:runs?|seeds?|trials?)|\d+\s+(?:independent\s+)?(?:runs?|seeds?|trials?))\b", full_text, re.I))
    controls = bool(re.search(r"\b(?:preprocessing|pre-processing|normalization|normalized|limitations?|limitation)\b", full_text, re.I))
    status = "present" if randomness and controls else "partial" if randomness or controls else "missing"
    dimensions.append(_dimension("randomness_and_controls", "Randomness & Controls", 10, status,
        "Random seeds/multi-run reporting plus preprocessing or limitations detected." if status == "present" else
        "Only seeds/multi-run reporting or only preprocessing/limitations were detected." if status == "partial" else
        "No random-seed, multi-run, preprocessing, normalization, or limitation controls were detected.",
        _evidence(pages, r"(?:random seed|seed|runs?|trials?|preprocessing|normalization|limitations?)", 3),
        ["random seeds or number of runs", "preprocessing/normalization details"] if status != "present" else []))

    counts = Counter(d["status"] for d in dimensions)
    return dimensions, {"present": counts["present"], "partial": counts["partial"], "missing": counts["missing"]}


def _dimension(dimension: str, label: str, weight: int, status: str, summary: str,
               evidence: list[dict], missing_items: list[str]) -> dict:
    return {
        "dimension": dimension,
        "label": label,
        "weight": weight,
        "status": status,
        "contribution_points": round(weight * {"present": 1.0, "partial": 0.5, "missing": 0.0}[status], 1),
        "summary": summary,
        "evidence": evidence,
        "missing_items": missing_items,
    }


def calculate_reproducibility_score(dimensions: list[dict]) -> float:
    factors = {"present": 1.0, "partial": 0.5, "missing": 0.0}
    return round(sum(item["weight"] * factors[item["status"]] for item in dimensions), 1)


def readiness_band(score: float) -> str:
    if score >= 75:
        return "high_readiness"
    if score >= 45:
        return "moderate_readiness"
    return "low_readiness"


def missing_details_checklist(dimensions: list[dict]) -> list[str]:
    labels = {
        "code_availability": "Code availability",
        "dataset_availability": "Dataset & splits",
        "model_architecture": "Model architecture",
        "hyperparameters": "Hyperparameters",
        "evaluation_metrics": "Evaluation metrics & statistics",
        "baselines_and_comparisons": "Baselines & ablations",
        "compute_and_environment": "Compute & environment",
        "randomness_and_controls": "Randomness & controls",
    }
    priority = [0, 3, 6, 7, 1, 4, 5, 2]
    by_name = {d["dimension"]: d for d in dimensions}
    ordered_names = [DIMENSIONS[i][0] for i in priority]
    checklist = []
    for name in ordered_names:
        dimension = by_name[name]
        if dimension["status"] == "present":
            continue
        if dimension["missing_items"]:
            checklist.append(f"{labels[name]}: Missing or incomplete details: {', '.join(dimension['missing_items'])}.")
        else:
            checklist.append(f"{labels[name]}: Improve the reporting of this dimension.")
    return checklist


def analyze_reproducibility(document: dict) -> dict:
    pages = document.get("pages", [])
    dimensions, summary_counts = audit_reproducibility(pages)
    score = calculate_reproducibility_score(dimensions)
    return {
        "document_id": str(uuid4()),
        "filename": document.get("filename", "paper.pdf"),
        "page_count": document.get("page_count", len(pages)),
        "reproducibility_score": score,
        "readiness_band": readiness_band(score),
        "score_note": SCORE_NOTE,
        "summary_counts": summary_counts,
        "dimensions": dimensions,
        "artifacts": extract_artifacts(pages),
        "missing_details_checklist": missing_details_checklist(dimensions),
    }


# Compatibility aliases for direct unit testing.
calculate_score = calculate_reproducibility_score
build_report = analyze_reproducibility

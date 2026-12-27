"""Optional research-document API. It does not load or rebuild the 15k-paper index."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

if __package__:
    from .logging_config import configure_logging
else:
    from logging_config import configure_logging

configure_logging()
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from clone.src.evaluation import build_experiment_record  # noqa: E402
from clone.src.claim_verification import analyze_claims  # noqa: E402
from backend.reproducibility_engine import analyze_reproducibility  # noqa: E402
from backend.research_gap_engine import analyze_research_gaps  # noqa: E402
from backend.comparison_engine import compare_documents  # noqa: E402
from backend.keywords_citations import extract_metadata  # noqa: E402
from clone.src.pdf_analysis import analyze_paper, extract_pdf_bytes, identify_research_gaps  # noqa: E402
from clone.src.qa import answer_from_document  # noqa: E402
from clone.src.summarization import SummaryConfig, available_models, generate_summary  # noqa: E402

app = FastAPI(title="AI Research Document API", version="1.0.0",
              description="PDF analysis, evidence-grounded Q&A, summarization, research gaps and evaluation.")
origins = [item.strip() for item in os.environ.get("RESEARCH_API_ALLOWED_ORIGINS", "http://localhost:3000").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_PDF_UPLOAD_BYTES", str(20 * 1024 * 1024)))
MAX_PDF_PAGES = int(os.environ.get("MAX_PDF_PAGES", "300"))


@app.middleware("http")
async def log_request(request, call_next):
    started = time.perf_counter()
    context = {"method": request.method, "path": request.url.path}
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled request failure", extra={"event": "request_failed", "context": context})
        raise

    context["status_code"] = response.status_code
    context["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
    if response.status_code >= 500:
        logger.error("Request completed", extra={"event": "request_completed", "context": context})
    elif response.status_code >= 400:
        logger.warning("Request completed", extra={"event": "request_completed", "context": context})
    else:
        logger.info("Request completed", extra={"event": "request_completed", "context": context})
    return response


@app.on_event("startup")
async def log_startup():
    logger.info(
        "Research document API started",
        extra={"event": "application_started", "context": {
            "allowed_origin_count": len(origins),
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "max_pdf_pages": MAX_PDF_PAGES,
        }},
    )


@app.on_event("shutdown")
async def log_shutdown():
    logger.info("Research document API stopped", extra={"event": "application_stopped"})


class SummarizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    method: Literal["extractive", "transformer-extractive", "abstractive"] = "extractive"
    model_name: str | None = None
    max_sentences: int = Field(default=5, ge=1, le=30)
    max_new_tokens: int = Field(default=160, ge=16, le=512)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    pages: list[dict] = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class GapRequest(BaseModel):
    analysis: dict


class EvaluationRequest(BaseModel):
    predictions: list[str] = Field(min_length=1, max_length=500)
    references: list[str] = Field(min_length=1, max_length=500)
    model_name: str
    dataset: str
    split: str
    seed: int = 42
    hardware: str = "not recorded"
    configuration: dict = Field(default_factory=dict)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
    include_bertscore: bool = False


@app.get("/health")
def health():
    return {"status": "ok", "service": "research-document-api", "paper_index_loaded": False}


@app.get("/api/models")
def models():
    return {"models": available_models()}


async def _load_pdf_upload(file: UploadFile) -> tuple[dict, str]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded PDF is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"PDF exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    try:
        document = extract_pdf_bytes(content)
        if document["page_count"] > MAX_PDF_PAGES:
            raise ValueError(f"PDF has {document['page_count']} pages; the configured limit is {MAX_PDF_PAGES}.")
        return document, Path(file.filename).name
    except ValueError as exc:
        logger.exception("PDF upload rejected", extra={"event": "pdf_upload_rejected"})
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.exception("PDF processing unavailable", extra={"event": "pdf_processing_unavailable"})
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/papers/analyze")
async def analyze_pdf(file: UploadFile = File(...)):
    document, filename = await _load_pdf_upload(file)
    try:
        analysis = analyze_paper(document)
        analysis["filename"] = filename
        analysis["research_gaps"] = identify_research_gaps(analysis)
        analysis["claim_verification"] = analyze_claims(document["pages"])
        return analysis
    except ValueError as exc:
        logger.exception("PDF analysis rejected", extra={"event": "pdf_analysis_rejected"})
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.exception("PDF analysis unavailable", extra={"event": "pdf_analysis_unavailable"})
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/evidence/analyze")
async def analyze_claim_evidence(file: UploadFile = File(...)):
    document, _ = await _load_pdf_upload(file)
    return analyze_claims(document["pages"])


@app.post("/api/reproducibility/analyze")
async def analyze_reproducibility_endpoint(file: UploadFile = File(...)):
    document, filename = await _load_pdf_upload(file)
    document["filename"] = filename
    return analyze_reproducibility(document)


@app.post("/api/gaps/analyze")
async def analyze_research_gaps_endpoint(
    file: UploadFile = File(...),
    evidence_report: str | None = Form(default=None),
    reproducibility_report: str | None = Form(default=None),
):
    document, filename = await _load_pdf_upload(file)
    document["filename"] = filename
    optional_reports = []
    for name, value in (
        ("evidence_report", evidence_report),
        ("reproducibility_report", reproducibility_report),
    ):
        if value is None:
            optional_reports.append(None)
            continue
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail=f"{name} must be valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(status_code=422, detail=f"{name} must be a JSON object.")
        optional_reports.append(parsed)
    return analyze_research_gaps(document, *optional_reports)


@app.post("/api/metadata/extract")
async def extract_document_metadata(file: UploadFile = File(...)):
    document, filename = await _load_pdf_upload(file)
    document["filename"] = filename
    document["document_id"] = uuid4().hex
    return extract_metadata(document)


@app.post("/api/compare/analyze")
async def compare_uploaded_documents(files: list[UploadFile] = File(...)):
    if not 2 <= len(files) <= 4:
        raise HTTPException(status_code=400, detail="Upload between 2 and 4 PDF files to compare.")
    documents = []
    for file in files:
        document, filename = await _load_pdf_upload(file)
        document["filename"] = filename
        documents.append(document)
    try:
        return compare_documents(documents)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/papers/summarize")
def summarize_paper(request: SummarizeRequest):
    try:
        config = SummaryConfig(method=request.method, model_name=request.model_name,
                               max_sentences=request.max_sentences, max_new_tokens=request.max_new_tokens)
        return generate_summary(request.text, config)
    except ValueError as exc:
        logger.exception("Summarization request rejected", extra={"event": "summarization_rejected"})
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.exception("Summarization backend unavailable", extra={"event": "summarization_unavailable"})
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/papers/ask")
def ask_paper(request: AskRequest):
    return answer_from_document(request.question, request.pages, request.top_k)


@app.post("/api/research/gaps")
def research_gaps(request: GapRequest):
    return identify_research_gaps(request.analysis)


@app.post("/api/evaluation/run")
def run_evaluation(request: EvaluationRequest):
    if len(request.predictions) != len(request.references):
        raise HTTPException(status_code=422, detail="predictions and references must have the same length")
    try:
        return build_experiment_record(request.predictions, request.references,
            model_name=request.model_name, dataset=request.dataset, split=request.split,
            seed=request.seed, hardware=request.hardware, config=request.configuration,
            elapsed_seconds=request.elapsed_seconds, include_bertscore=request.include_bertscore)
    except RuntimeError as exc:
        logger.exception("Evaluation backend unavailable", extra={"event": "evaluation_unavailable"})
        raise HTTPException(status_code=503, detail=str(exc)) from exc

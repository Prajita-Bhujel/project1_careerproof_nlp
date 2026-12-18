"""HTTP API and static frontend hosting.

Privacy: uploaded files are read into memory and never written to disk.
Guest CVs and reports are discarded when the request ends (only a one-way
fingerprint of the guest's CV is kept, to enforce the one-CV guest limit).
Registered users' CVs and reports are saved to MongoDB under their account.
Logs record only sizes, types, counts and timings, never document text.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

from dataclasses import dataclass

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartParser

from .. import __version__
from .. import blob
from ..auth import AuthConfigError
from ..config import Settings, get_settings
from ..db import DatabaseUnavailable, Store
from ..llm.providers import LLMProvider, build_provider, provider_status
from ..llm.refine import make_refiner
from ..models import AnalysisReport, JobPreview
from ..pipeline.documents import DocumentError, extract_document, extract_text_input
from ..pipeline.normalization import get_lexicon
from ..pipeline.orchestrator import STAGES, AnalysisInput, StageEvent, run_analysis, validate_cv, validate_job_description
from ..pipeline.requirements import detect_title_and_company, extract_requirements
from .accounts import Accounts, ApiProblem, Viewer

log = logging.getLogger("careerproof")
SAMPLES = Path(__file__).resolve().parent.parent / "samples"


class PreviewRequest(BaseModel):
    text: str = Field(default="", max_length=20_000)


class UploadTokenRequest(BaseModel):
    filename: str = Field(default="", max_length=255)
    size: int = Field(default=0, ge=0)


class BodySizeLimit:
    """Reject request bodies over the limit before they are fully read."""

    def __init__(self, app, limit: int):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.limit:
            await _send_json(send, 413, {"error": {"code": "file_too_large", "message": _too_large_message(self.limit)}})
            return
        received = 0
        too_large = False

        async def limited_receive():
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    too_large = True
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await _send_json(send, 413, {"error": {"code": "file_too_large", "message": _too_large_message(self.limit)}})


class _BodyTooLarge(Exception):
    pass


def _too_large_message(limit: int) -> str:
    return f"The upload is too large. CV files up to {max(1, (limit - 512 * 1024) // (1024 * 1024))} MB are supported."


async def _send_json(send, status: int, payload: dict) -> None:
    body = json.dumps(payload).encode()
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def _error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers={"Cache-Control": "no-store"})


@dataclass
class Prepared:
    """A validated analysis request, plus what the access rules need to see."""

    inp: AnalysisInput
    raw: Optional[bytes] = None  # the uploaded file, kept only to save it for registered users
    saved_cv_id: Optional[str] = None


def create_app(settings: Optional[Settings] = None, provider: Optional[LLMProvider] = None, store: Optional[Store] = None) -> FastAPI:
    settings = settings or get_settings()
    store = store or Store(settings)
    accounts = Accounts(settings, store)
    # Keep uploads in memory: never spool a CV to a temporary file on disk.
    MultiPartParser.spool_max_size = settings.max_upload_bytes + 1024 * 1024
    llm = provider if provider is not None else build_provider(settings)
    refiner = make_refiner(llm) if llm is not None else None
    get_lexicon()  # load and validate the skill lexicon at startup

    app = FastAPI(
        title="CareerProof NP API",
        version=__version__,
        description="Evidence-aware job readiness, skill-gap analysis and CV optimisation.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(BodySizeLimit, limit=settings.max_upload_bytes + 512 * 1024)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"],
            allow_credentials=True,
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(DocumentError)
    async def document_error(_: Request, exc: DocumentError):
        return _error(exc.code, exc.message, exc.status)

    @app.exception_handler(ApiProblem)
    async def api_problem(_: Request, exc: ApiProblem):
        return _error(exc.code, exc.message, exc.status)

    @app.exception_handler(blob.BlobProblem)
    async def blob_problem(_: Request, exc: blob.BlobProblem):
        return _error(exc.code, exc.message, exc.status)

    @app.exception_handler(DatabaseUnavailable)
    async def database_unavailable(_: Request, exc: DatabaseUnavailable):
        return _error("database_unavailable", exc.message, 503)

    @app.exception_handler(AuthConfigError)
    async def auth_config_error(_: Request, exc: AuthConfigError):
        log.error("Server misconfigured: %s", exc)
        return _error("server_not_configured", "Accounts are not configured on this server yet. Please try again later.", 503)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()})
        return _error("invalid_request", "The request is missing or has invalid fields: " + ", ".join(f for f in fields if f) + ".", 422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404 and request.url.path == "/" and not (settings.frontend_dist / "index.html").is_file():
            return _error("frontend_not_built", "The frontend has not been built. Run 'npm run build' in frontend/, or use the Vite dev server on port 5173.", 404)
        return _error("not_found" if exc.status_code == 404 else "http_error", str(exc.detail), exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception):
        log.error("Unexpected error: %s", type(exc).__name__)
        return _error("internal_error", "Something went wrong while analysing your documents. Please try again.", 500)

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "version": __version__,
            "engine": {"baseline": True, "llm": provider_status(settings) if provider is None else {"configured": True, "provider": llm.name, "model": llm.model}},
            "limits": {
                "max_upload_mb": settings.max_file_bytes // (1024 * 1024),
                "direct_upload_mb": settings.max_upload_bytes // (1024 * 1024),
                "large_uploads": "vercel-blob" if settings.blob_token else "off",
                "max_pdf_pages": settings.max_pdf_pages,
                "max_job_description_chars": settings.max_jd_chars,
                "accepted_types": [".pdf", ".docx", ".txt"],
            },
            "stages": [{"key": k, "label": label} for k, label in STAGES],
            "database": {"mode": store.mode},
            "privacy": "Guest CVs and reports are processed in memory and not stored. Registered users' CVs and reports are saved to their account. Logs contain no document text.",
        }

    @app.post("/api/job/preview", response_model=JobPreview)
    def job_preview(body: PreviewRequest):
        text = body.text.strip()
        if len(text.split()) < 5:
            return JobPreview()
        title, company = detect_title_and_company(text)
        requirements, _ = extract_requirements(text, get_lexicon())
        return JobPreview(title=title, company=company, requirement_count=len(requirements), requirement_names=[r.name for r in requirements[:12]])

    @app.get("/api/demo")
    def demo():
        return {
            "cv_text": (SAMPLES / "demo_cv.txt").read_text(encoding="utf-8"),
            "job_description": (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8"),
            "cv_filename": "Demo CV - Aarati Shrestha (fictional sample)",
            "note": "Fictional sample data, analysed by the same pipeline as real uploads.",
        }

    @app.post("/api/uploads/token")
    def upload_token(body: UploadTokenRequest):
        """Say how to send a CV file: directly, or through Vercel Blob for large files."""
        ext = blob.extension(body.filename)
        if ext not in blob.CONTENT_TYPES:
            raise DocumentError("unsupported_file", "Upload a PDF, DOCX or TXT file.", 415)
        if body.size == 0:
            raise DocumentError("empty_file", "The uploaded file is empty.", 422)
        if body.size > settings.max_file_bytes:
            raise DocumentError("file_too_large", f"The upload is too large. CV files up to {settings.max_file_bytes // (1024 * 1024)} MB are supported.", 413)
        if body.size <= settings.max_upload_bytes:
            return {"mode": "direct"}
        if not settings.blob_token:
            raise DocumentError("file_too_large", f"The upload is too large. CV files up to {settings.max_upload_bytes // (1024 * 1024)} MB are supported.", 413)
        pathname = blob.safe_pathname(body.filename)
        token = blob.make_client_token(
            settings.blob_token, pathname=pathname, max_bytes=settings.max_file_bytes, content_types=[blob.CONTENT_TYPES[ext]],
        )
        log.info("upload token issued size=%d type=%s", body.size, ext)
        return {"mode": "blob", "token": token, "pathname": pathname, "access": settings.blob_access, "content_type": blob.CONTENT_TYPES[ext]}

    async def read_blob_upload(url: str) -> tuple[bytes, str]:
        """Download a large CV from this project's Blob store, then delete it there."""
        if not settings.blob_token:
            raise DocumentError("invalid_upload", "Large file uploads are not available on this server.", 422)
        try:
            data = await run_in_threadpool(blob.fetch, url, settings.blob_token, settings.max_file_bytes)
        finally:
            await run_in_threadpool(blob.delete, url, settings.blob_token)
        name = url.rsplit("/", 1)[-1].split("?", 1)[0]
        return data, name

    async def prepare(viewer: Viewer, cv_file: Optional[UploadFile], cv_text: Optional[str], job_description: Optional[str],
                      job_title: Optional[str], company: Optional[str], demo_flag: Optional[str], cv_id: Optional[str],
                      cv_blob_url: Optional[str] = None) -> Prepared:
        is_demo = (demo_flag or "").lower() in ("1", "true", "yes")
        started = time.perf_counter()
        raw: Optional[bytes] = None
        saved_cv_id: Optional[str] = None
        if is_demo:
            if cv_file is not None or (cv_text and cv_text.strip()) or cv_id or cv_blob_url:
                raise DocumentError(
                    "invalid_demo_request",
                    "Sample analysis must use the trusted sample data and cannot include a personal CV.",
                    422,
                )
            doc = extract_text_input((SAMPLES / "demo_cv.txt").read_text(encoding="utf-8"), "text", "Demo CV - Aarati Shrestha (fictional sample)")
            jd = job_description or (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8")
        else:
            jd = job_description or ""
            if cv_id:
                saved = await run_in_threadpool(accounts.load_saved_cv, viewer, cv_id)
                saved_cv_id = str(saved["_id"])
                if saved.get("file") is not None:
                    doc = await run_in_threadpool(extract_document, bytes(saved["file"]), saved.get("filename"), settings.max_pdf_pages)
                else:
                    doc = extract_text_input(saved.get("text") or "", "text", None)
            elif cv_blob_url:
                data, name = await read_blob_upload(cv_blob_url)
                if not data:
                    raise DocumentError("empty_file", "The uploaded file is empty.", 422)
                doc = await run_in_threadpool(extract_document, data, _safe_name(name), settings.max_pdf_pages)
                if viewer.user:
                    raw = data  # saved to the user's account below
                del data
            elif cv_file is not None and cv_file.filename:
                try:
                    data = await cv_file.read(settings.max_upload_bytes + 1)
                finally:
                    await cv_file.close()
                if len(data) > settings.max_upload_bytes:
                    raise DocumentError("file_too_large", _too_large_message(settings.max_upload_bytes + 512 * 1024), 413)
                if not data:
                    raise DocumentError("empty_file", "The uploaded file is empty.", 422)
                doc = await run_in_threadpool(extract_document, data, _safe_name(cv_file.filename), settings.max_pdf_pages)
                if viewer.user:
                    raw = data  # saved to the user's account below
                del data
            elif cv_text and cv_text.strip():
                if len(cv_text) > settings.max_cv_chars:
                    raise DocumentError("cv_too_long", f"The CV text is too long. Paste up to {settings.max_cv_chars:,} characters.", 413)
                doc = extract_text_input(cv_text, "text", None)
            else:
                raise DocumentError("cv_required", "Upload your CV (PDF or DOCX) or paste its text.", 422)
        validate_cv(doc, settings)
        jd = validate_job_description(jd, settings)
        log.info("analysis input ready type=%s pages=%s chars=%d demo=%s in %.0f ms", doc.file_type, doc.pages, len(doc.text), is_demo, (time.perf_counter() - started) * 1000)
        inp = AnalysisInput(document=doc, job_description=jd, job_title=job_title, company=company, is_demo=is_demo)
        return Prepared(inp=inp, raw=raw, saved_cv_id=saved_cv_id)

    async def admit(request: Request, viewer: Viewer, prepared: Prepared) -> Optional[str]:
        """Guest one-CV rule / registered CV saving. Demo runs are exempt and never saved."""
        if prepared.inp.is_demo:
            return None
        doc = prepared.inp.document
        return await run_in_threadpool(
            lambda: accounts.admit_cv(
                viewer, request, text=doc.text, filename=doc.filename, file_type=doc.file_type, pages=doc.pages,
                words=len(doc.text.split()), raw=prepared.raw, saved_cv_id=prepared.saved_cv_id,
            )
        )

    @app.post("/api/analyze", response_model=AnalysisReport)
    async def analyze(
        request: Request,
        cv_file: Optional[UploadFile] = File(None),
        cv_text: Optional[str] = Form(None),
        job_description: Optional[str] = Form(None),
        job_title: Optional[str] = Form(None),
        company: Optional[str] = Form(None),
        demo: Optional[str] = Form(None),
        cv_id: Optional[str] = Form(None),
        cv_blob_url: Optional[str] = Form(None, max_length=1024),
    ):
        viewer = await run_in_threadpool(accounts.viewer, request)
        prepared = await prepare(viewer, cv_file, cv_text, job_description, job_title, company, demo, cv_id, cv_blob_url)
        saved_cv = await admit(request, viewer, prepared)
        inp = prepared.inp
        started = time.perf_counter()

        def run() -> AnalysisReport:
            report = None
            for item in run_analysis(inp, settings, refiner):
                if isinstance(item, AnalysisReport):
                    report = item
            assert report is not None
            return report

        report = await run_in_threadpool(run)
        _log_report(report, started)
        if not inp.is_demo and not viewer.user:
            committed = await run_in_threadpool(accounts.commit_guest_cv, viewer, request, inp.document.text)
            if not committed:
                raise ApiProblem(
                    "guest_limit_reached",
                    "Guests can analyse one CV. Create a free account or log in to analyse a different CV.",
                    403,
                )
        payload = report.model_dump(mode="json")
        analysis_id = await run_in_threadpool(accounts.save_report, viewer, saved_cv, payload)
        response = JSONResponse(payload)
        if analysis_id:
            response.headers["X-Analysis-Id"] = analysis_id
            response.headers["X-Cv-Id"] = saved_cv
        accounts.apply_cookies(response, viewer)
        return response

    @app.post("/api/analyze/stream")
    async def analyze_stream(
        request: Request,
        cv_file: Optional[UploadFile] = File(None),
        cv_text: Optional[str] = Form(None),
        job_description: Optional[str] = Form(None),
        job_title: Optional[str] = Form(None),
        company: Optional[str] = Form(None),
        demo: Optional[str] = Form(None),
        cv_id: Optional[str] = Form(None),
        cv_blob_url: Optional[str] = Form(None, max_length=1024),
    ):
        viewer = await run_in_threadpool(accounts.viewer, request)
        prepared = await prepare(viewer, cv_file, cv_text, job_description, job_title, company, demo, cv_id, cv_blob_url)
        saved_cv = await admit(request, viewer, prepared)
        inp = prepared.inp
        started = time.perf_counter()

        def events():
            try:
                for item in run_analysis(inp, settings, refiner):
                    if isinstance(item, StageEvent):
                        yield json.dumps({"type": "stage", "key": item.key, "label": item.label, "index": item.index, "total": item.total}) + "\n"
                    else:
                        _log_report(item, started)
                        payload = item.model_dump(mode="json")
                        if not inp.is_demo and not viewer.user:
                            committed = accounts.commit_guest_cv(viewer, request, inp.document.text)
                            if not committed:
                                yield json.dumps({
                                    "type": "error",
                                    "code": "guest_limit_reached",
                                    "message": "Guests can analyse one CV. Create a free account or log in to analyse a different CV.",
                                }) + "\n"
                                return
                        saved = None
                        try:
                            analysis_id = accounts.save_report(viewer, saved_cv, payload)
                            if analysis_id:
                                saved = {"analysis_id": analysis_id, "cv_id": saved_cv}
                        except Exception as exc:  # the report is still delivered
                            log.error("Saving the report failed: %s", type(exc).__name__)
                            saved = {"error": "The report could not be saved to your account."}
                        yield json.dumps({"type": "result", "report": payload, "saved": saved}) + "\n"
            except DocumentError as exc:
                yield json.dumps({"type": "error", "code": exc.code, "message": exc.message}) + "\n"
            except Exception as exc:  # never leak internals or document text
                log.error("Analysis failed: %s", type(exc).__name__)
                yield json.dumps({"type": "error", "code": "internal_error", "message": "Something went wrong while analysing your documents. Please try again."}) + "\n"

        response = StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        accounts.apply_cookies(response, viewer)
        return response

    accounts.register_routes(app)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"], include_in_schema=False)
    async def api_not_found(rest: str):
        # Unknown API paths are a JSON 404, never the frontend's index.html.
        return _error("not_found", "Not Found", 404)

    # ------------------------------------------------------------------
    # Frontend (production build)
    # ------------------------------------------------------------------
    # API routes always win. Page navigations such as /report fall back to
    # index.html so the single-page app can route them. On Vercel the build
    # exists when the app is inspected at build time, so these files are
    # promoted to the CDN; the copy kept in the function is a fallback.
    if settings.frontend_dist.is_dir():
        app.frontend("/", directory=settings.frontend_dist, fallback="index.html")

    return app


def _safe_name(name: str | None) -> str | None:
    if not name:
        return None
    base = Path(name).name
    return base[:120]


def _log_report(report: AnalysisReport, started: float) -> None:
    c = report.summary.counts
    log.info(
        "analysis done requirements=%d strong=%d partial=%d claimed=%d missing=%d engine=%s in %.0f ms",
        report.summary.total_requirements, c.strongly_supported, c.partially_supported, c.claimed_only, c.missing,
        report.engine.mode, (time.perf_counter() - started) * 1000,
    )

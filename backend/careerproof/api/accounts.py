"""Accounts, saved CVs and saved reports, plus the guest one-CV rule.

Access rules (all enforced here, on the server):

* Guests (no session cookie) may analyse exactly one CV. The CV's fingerprint
  is bound to a signed guest cookie on first use; a different CV is refused
  with ``guest_limit_reached``. Re-running the same CV against other job
  descriptions is allowed. Guest CVs and reports are never stored.
* Registered users may upload multiple CVs (up to ``max_cvs_per_user``). Each
  uploaded CV and each report is saved to their account, and every lookup is
  filtered by their user id.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import auth
from ..config import Settings
from ..db import DatabaseUnavailable, DuplicateEmail, Store

log = logging.getLogger("careerproof.accounts")

GUEST_CV_LIMIT = 1
_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "text": "text/plain; charset=utf-8",
}


class ApiProblem(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class RegisterBody(BaseModel):
    name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=320)
    password: str = Field(default="", max_length=512)


class LoginBody(BaseModel):
    email: str = Field(default="", max_length=320)
    password: str = Field(default="", max_length=512)


class JobUpdateBody(BaseModel):
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)


@dataclass
class Viewer:
    """Who is making a request: a signed-in user, or a guest (maybe new)."""

    user: Optional[dict] = None
    guest_id: Optional[str] = None
    new_guest: bool = False

    @property
    def user_id(self) -> Optional[str]:
        return str(self.user["_id"]) if self.user else None


def cv_fingerprint(text: str) -> str:
    """Same CV, same fingerprint, whether uploaded as PDF, DOCX or pasted text."""
    normalised = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def public_user(user: dict) -> dict:
    return {"id": str(user["_id"]), "name": user.get("name") or "", "email": user["email"], "created_at": _iso(user.get("created_at"))}


def public_cv(cv: dict) -> dict:
    return {
        "id": str(cv["_id"]),
        "filename": cv.get("filename") or ("Pasted CV text" if cv.get("file_type") == "text" else "CV"),
        "file_type": cv.get("file_type"),
        "pages": cv.get("pages"),
        "size_bytes": cv.get("size_bytes"),
        "words": cv.get("words"),
        "created_at": _iso(cv.get("created_at")),
        "last_analysed_at": _iso(cv.get("last_analysed_at")),
        "analysis_count": cv.get("analysis_count", 0),
        "latest_readiness": cv.get("latest_readiness"),
    }


def public_analysis(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "cv_id": doc.get("cv_id"),
        "job_title": doc.get("job_title"),
        "company": doc.get("company"),
        "readiness": doc.get("readiness"),
        "counts": doc.get("counts"),
        "total_requirements": doc.get("total_requirements"),
        "created_at": _iso(doc.get("created_at")),
    }


def client_ip(request: Request) -> Optional[str]:
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


class Accounts:
    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store

    # ------------------------------------------------------------------
    # Identity
    # ------------------------------------------------------------------

    def viewer(self, request: Request) -> Viewer:
        """Resolve the session cookie (database lookup) or the guest cookie."""
        payload = auth.unsign(request.cookies.get(auth.SESSION_COOKIE), self.settings)
        if payload and payload.get("uid"):
            user = self.store.get_user(str(payload["uid"]))
            if user:
                return Viewer(user=user)
        guest = auth.unsign(request.cookies.get(auth.GUEST_COOKIE), self.settings)
        if guest and guest.get("gid"):
            return Viewer(guest_id=str(guest["gid"]))
        return Viewer(guest_id=auth.new_guest_id(), new_guest=True)

    def require_user(self, request: Request) -> Viewer:
        v = self.viewer(request)
        if not v.user:
            raise ApiProblem("login_required", "Log in to use saved CVs and reports.", 401)
        return v

    def apply_cookies(self, response: Response, viewer: Viewer) -> None:
        if viewer.new_guest and viewer.guest_id:
            try:
                token = auth.guest_token(viewer.guest_id, self.settings)
            except auth.AuthConfigError:
                # Only requests that never touch accounts (the sample) get this far without a secret:
                # real CVs are refused earlier, in admit_cv.
                return
            response.set_cookie(auth.GUEST_COOKIE, token, **auth.cookie_args(self.settings, auth.GUEST_COOKIE_DAYS))

    # ------------------------------------------------------------------
    # Analysis access control (called by /api/analyze*)
    # ------------------------------------------------------------------

    def load_saved_cv(self, viewer: Viewer, cv_id: str) -> dict:
        if not viewer.user:
            raise ApiProblem("login_required", "Log in to analyse a saved CV.", 401)
        cv = self.store.get_cv(viewer.user_id, cv_id, with_content=True)
        if not cv:
            raise ApiProblem("cv_not_found", "That CV was not found in your account.", 404)
        return cv

    def admit_cv(self, viewer: Viewer, request: Request, *, text: str, filename: Optional[str], file_type: str,
                 pages: Optional[int], words: int, raw: Optional[bytes], saved_cv_id: Optional[str]) -> Optional[str]:
        """Apply the guest / registered rules to a CV about to be analysed.

        Returns the saved CV id for registered users (None for guests).
        """
        fingerprint = cv_fingerprint(text)
        if viewer.user:
            if saved_cv_id:
                return saved_cv_id
            existing = self.store.find_cv_by_hash(viewer.user_id, fingerprint)
            if existing:
                return str(existing["_id"])
            if self.store.count_cvs(viewer.user_id) >= self.settings.max_cvs_per_user:
                raise ApiProblem(
                    "cv_limit_reached",
                    f"Your account already has {self.settings.max_cvs_per_user} CVs. Delete one you no longer need, then upload again.",
                    409,
                )
            if not filename:
                # Pasted CVs have no file name: label them by their first line (usually the candidate's name).
                first = next((line.strip() for line in text.splitlines() if line.strip()), "")
                filename = f"Pasted CV: {first[:48]}" if first else "Pasted CV text"
            cv = self.store.add_cv(
                viewer.user_id, filename=filename, file_type=file_type, pages=pages, words=words,
                text_hash=fingerprint, file=raw, text=None if raw is not None else text,
            )
            return str(cv["_id"])

        auth.secret_key(self.settings)  # without it the guest cookie cannot be signed, so the limit could not be enforced
        ip_hash = auth.ip_fingerprint(client_ip(request), self.settings) if self.settings.guest_ip_limit else None
        if not self.store.check_guest_cv(viewer.guest_id, fingerprint, ip_hash):
            raise ApiProblem(
                "guest_limit_reached",
                "Guests can analyse one CV. You can keep analysing the CV you already used against other jobs, or create a free account to upload more CVs.",
                403,
            )
        return None

    def commit_guest_cv(self, viewer: Viewer, request: Request, text: str) -> bool:
        """Atomically consume the guest's allowance only after a report succeeds."""
        if viewer.user:
            return True
        auth.secret_key(self.settings)
        ip_hash = auth.ip_fingerprint(client_ip(request), self.settings) if self.settings.guest_ip_limit else None
        return self.store.claim_guest_cv(viewer.guest_id, cv_fingerprint(text), ip_hash)

    def save_report(self, viewer: Viewer, cv_id: Optional[str], report: dict) -> Optional[str]:
        if not viewer.user or not cv_id:
            return None
        return str(self.store.add_analysis(viewer.user_id, cv_id, report)["_id"])

    # ------------------------------------------------------------------
    # Routes
    # ------------------------------------------------------------------

    def register_routes(self, app: FastAPI) -> None:
        settings = self.settings
        store = self.store

        def session_response(user: dict, status: int = 200) -> JSONResponse:
            response = JSONResponse({"user": public_user(user)}, status_code=status)
            response.set_cookie(auth.SESSION_COOKIE, auth.session_token(str(user["_id"]), settings), **auth.cookie_args(settings, settings.session_days))
            return response

        @app.get("/api/auth/session")
        def session(request: Request):
            try:
                store.db  # connects (and creates indexes) on first use; raises if unavailable
                v = self.viewer(request)
                guest_used = False
                if not v.user and not v.new_guest:
                    g = store.get_guest(v.guest_id)
                    guest_used = bool(g and g.get("cv_hash"))
                return {
                    "user": public_user(v.user) if v.user else None,
                    "guest": None if v.user else {"cv_limit": GUEST_CV_LIMIT, "cv_used": guest_used},
                    "limits": {"max_cvs_per_user": settings.max_cvs_per_user},
                    "database": {"available": True, "mode": store.mode},
                }
            except (DatabaseUnavailable, auth.AuthConfigError) as exc:
                message = exc.message if isinstance(exc, DatabaseUnavailable) else str(exc)
                return {"user": None, "guest": {"cv_limit": GUEST_CV_LIMIT, "cv_used": False}, "limits": {"max_cvs_per_user": settings.max_cvs_per_user},
                        "database": {"available": False, "mode": store.mode, "message": message}}

        @app.post("/api/auth/register")
        async def register(body: RegisterBody):
            email = auth.normalise_email(body.email)
            problem = auth.validate_registration(body.name, email, body.password)
            if problem:
                raise ApiProblem("invalid_registration", problem, 422)
            password_hash = await run_in_threadpool(auth.hash_password, body.password)
            try:
                user = await run_in_threadpool(store.create_user, email, body.name.strip(), password_hash)
            except DuplicateEmail:
                raise ApiProblem("email_taken", "An account with this email already exists. Log in instead.", 409)
            log.info("account created")
            return session_response(user, 201)

        @app.post("/api/auth/login")
        async def login(body: LoginBody):
            email = auth.normalise_email(body.email)
            user = await run_in_threadpool(store.find_user_by_email, email) if email else None
            if not user:
                await run_in_threadpool(auth.burn_time, body.password)
                raise ApiProblem("invalid_credentials", "The email or password is incorrect.", 401)
            if not await run_in_threadpool(auth.verify_password, body.password, user.get("password_hash", "")):
                raise ApiProblem("invalid_credentials", "The email or password is incorrect.", 401)
            return session_response(user)

        @app.post("/api/auth/logout")
        def logout():
            response = JSONResponse({"ok": True})
            response.delete_cookie(auth.SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
            return response

        # --- Saved CVs ------------------------------------------------------

        @app.get("/api/cvs")
        def list_cvs(request: Request):
            v = self.require_user(request)
            return {"cvs": [public_cv(c) for c in store.list_cvs(v.user_id)], "limit": settings.max_cvs_per_user}

        @app.get("/api/cvs/{cv_id}")
        def get_cv(cv_id: str, request: Request):
            v = self.require_user(request)
            cv = store.get_cv(v.user_id, cv_id)
            if not cv:
                raise ApiProblem("cv_not_found", "That CV was not found in your account.", 404)
            return {"cv": public_cv(cv), "analyses": [public_analysis(a) for a in store.list_analyses(v.user_id, cv_id=cv_id)]}

        @app.get("/api/cvs/{cv_id}/file")
        def download_cv(cv_id: str, request: Request):
            v = self.require_user(request)
            cv = store.get_cv(v.user_id, cv_id, with_content=True)
            if not cv:
                raise ApiProblem("cv_not_found", "That CV was not found in your account.", 404)
            if cv.get("file") is not None:
                data = bytes(cv["file"])
                name = cv.get("filename") or f"cv.{cv.get('file_type', 'pdf')}"
            else:
                data = (cv.get("text") or "").encode("utf-8")
                name = "cv.txt"
            safe = re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:120] or "cv"
            return Response(
                data,
                media_type=_MIME.get(cv.get("file_type") or "", "application/octet-stream"),
                headers={"Content-Disposition": f'attachment; filename="{safe}"', "Cache-Control": "no-store"},
            )

        @app.delete("/api/cvs/{cv_id}")
        def delete_cv(cv_id: str, request: Request):
            v = self.require_user(request)
            if not store.delete_cv(v.user_id, cv_id):
                raise ApiProblem("cv_not_found", "That CV was not found in your account.", 404)
            return {"ok": True}

        # --- Saved reports --------------------------------------------------

        @app.get("/api/analyses")
        def list_analyses(request: Request, cv_id: Optional[str] = None):
            v = self.require_user(request)
            return {"analyses": [public_analysis(a) for a in store.list_analyses(v.user_id, cv_id=cv_id)]}

        @app.get("/api/analyses/{analysis_id}")
        def get_analysis(analysis_id: str, request: Request):
            v = self.require_user(request)
            doc = store.get_analysis(v.user_id, analysis_id)
            if not doc:
                raise ApiProblem("report_not_found", "That report was not found in your account.", 404)
            return {"analysis": public_analysis(doc), "report": doc["report"]}

        @app.patch("/api/analyses/{analysis_id}/job")
        def update_job(analysis_id: str, body: JobUpdateBody, request: Request):
            v = self.require_user(request)
            if not store.update_analysis_job(v.user_id, analysis_id, body.title.strip() or None, body.company.strip() or None):
                raise ApiProblem("report_not_found", "That report was not found in your account.", 404)
            return {"ok": True}

        @app.delete("/api/analyses/{analysis_id}")
        def delete_analysis(analysis_id: str, request: Request):
            v = self.require_user(request)
            if not store.delete_analysis(v.user_id, analysis_id):
                raise ApiProblem("report_not_found", "That report was not found in your account.", 404)
            return {"ok": True}

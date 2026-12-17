"""MongoDB storage for accounts, saved CVs, saved reports and guest usage.

Every read and write of private data is scoped by ``user_id``: a record is
only ever looked up together with the id of the signed-in user, so one user
can never load, download or delete another user's CV or report.

Guests are stored separately and minimally: a random guest id and a SHA-256
fingerprint of the one CV they used. Guest CV text and reports are never
stored on the server.

Collections
    users     {_id, email (unique), name, password_hash, created_at}
    cvs       {_id, user_id, filename, file_type, pages, size_bytes, words,
               text_hash, file (bytes, uploads only), text (pasted CVs only),
               created_at, last_analysed_at, analysis_count, latest_readiness}
    analyses  {_id, user_id, cv_id, job_title, company, readiness, counts,
               total_requirements, report, created_at}
    guests    {_id (guest id), cv_hash, ip_hash, created_at, last_used_at,
               analysis_count}
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from .config import Settings

log = logging.getLogger("careerproof.db")

_clients: dict[str, Any] = {}
_lock = threading.Lock()


class DatabaseUnavailable(Exception):
    """The database is not configured or cannot be reached."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class DuplicateEmail(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _oid(value: str):
    """Parse a public id; return None for anything that is not a valid ObjectId."""
    from bson import ObjectId
    from bson.errors import InvalidId

    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        return None


def _client(settings: Settings):
    """One client per process (and per URI), reused across serverless invocations."""
    if not settings.mongodb_uri and settings.require_db:
        raise DatabaseUnavailable("The database is not configured. Set MONGODB_URI in the server environment.")
    key = settings.mongodb_uri or "mongomock://"
    with _lock:
        client = _clients.get(key)
        if client is not None:
            return client
        if settings.mongodb_uri:
            from pymongo import MongoClient

            client = MongoClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=6000,
                connectTimeoutMS=6000,
                maxPoolSize=10,
                appname="careerproof-np",
                tz_aware=True,
            )
        else:
            try:
                import mongomock
            except ImportError as exc:  # pragma: no cover - dev dependency missing
                raise DatabaseUnavailable("MONGODB_URI is not set and the in-memory development database (mongomock) is not installed.") from exc
            log.warning("MONGODB_URI is not set: using an in-memory development database. Data is lost when the server stops.")
            client = mongomock.MongoClient(tz_aware=True)
        _clients[key] = client
        return client


class Store:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._db = None
        self._indexed = False

    @property
    def mode(self) -> str:
        if self.settings.mongodb_uri:
            return "mongodb"
        return "unconfigured" if self.settings.require_db else "in-memory (development)"

    @property
    def db(self):
        if self._db is None:
            self._db = _client(self.settings)[self.settings.mongodb_db]
        if not self._indexed:
            self._ensure_indexes(self._db)
            self._indexed = True
        return self._db

    @staticmethod
    def _ensure_indexes(db) -> None:
        from pymongo import ASCENDING, DESCENDING
        from pymongo.errors import PyMongoError

        try:
            db.users.create_index([("email", ASCENDING)], unique=True, name="email_unique")
            db.cvs.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], name="cvs_by_user")
            db.cvs.create_index([("user_id", ASCENDING), ("text_hash", ASCENDING)], name="cvs_by_hash")
            db.analyses.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], name="analyses_by_user")
            db.analyses.create_index([("user_id", ASCENDING), ("cv_id", ASCENDING)], name="analyses_by_cv")
            db.guests.create_index([("ip_hash", ASCENDING)], name="guests_by_ip", sparse=True)
        except PyMongoError as exc:
            log.error("Could not reach the database: %s", type(exc).__name__)
            raise DatabaseUnavailable("The database could not be reached. Please try again shortly.") from exc

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------

    def create_user(self, email: str, name: str, password_hash: str) -> dict:
        from pymongo.errors import DuplicateKeyError

        doc = {"email": email, "name": name, "password_hash": password_hash, "created_at": _now()}
        try:
            result = self.db.users.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateEmail() from exc
        doc["_id"] = result.inserted_id
        return doc

    def find_user_by_email(self, email: str) -> Optional[dict]:
        return self.db.users.find_one({"email": email})

    def get_user(self, user_id: str) -> Optional[dict]:
        oid = _oid(user_id)
        return self.db.users.find_one({"_id": oid}) if oid else None

    # ------------------------------------------------------------------
    # CVs (registered users only)
    # ------------------------------------------------------------------

    def count_cvs(self, user_id: str) -> int:
        return self.db.cvs.count_documents({"user_id": user_id})

    def find_cv_by_hash(self, user_id: str, text_hash: str) -> Optional[dict]:
        return self.db.cvs.find_one({"user_id": user_id, "text_hash": text_hash}, {"file": 0, "text": 0})

    def add_cv(self, user_id: str, *, filename: Optional[str], file_type: str, pages: Optional[int], words: int,
               text_hash: str, file: Optional[bytes], text: Optional[str]) -> dict:
        doc = {
            "user_id": user_id,
            "filename": filename,
            "file_type": file_type,
            "pages": pages,
            "size_bytes": len(file) if file is not None else len((text or "").encode("utf-8")),
            "words": words,
            "text_hash": text_hash,
            "file": file,
            "text": text,
            "created_at": _now(),
            "last_analysed_at": None,
            "analysis_count": 0,
            "latest_readiness": None,
        }
        doc["_id"] = self.db.cvs.insert_one(doc).inserted_id
        return doc

    def list_cvs(self, user_id: str) -> list[dict]:
        return list(self.db.cvs.find({"user_id": user_id}, {"file": 0, "text": 0}).sort("created_at", -1))

    def get_cv(self, user_id: str, cv_id: str, with_content: bool = False) -> Optional[dict]:
        oid = _oid(cv_id)
        if oid is None:
            return None
        projection = None if with_content else {"file": 0, "text": 0}
        return self.db.cvs.find_one({"_id": oid, "user_id": user_id}, projection)

    def delete_cv(self, user_id: str, cv_id: str) -> bool:
        oid = _oid(cv_id)
        if oid is None:
            return False
        result = self.db.cvs.delete_one({"_id": oid, "user_id": user_id})
        if result.deleted_count:
            self.db.analyses.delete_many({"user_id": user_id, "cv_id": str(oid)})
            return True
        return False

    # ------------------------------------------------------------------
    # Saved reports (registered users only)
    # ------------------------------------------------------------------

    def add_analysis(self, user_id: str, cv_id: str, report: dict) -> dict:
        summary = report.get("summary", {})
        job = report.get("job", {})
        readiness = (summary.get("readiness") or {}).get("value")
        doc = {
            "user_id": user_id,
            "cv_id": cv_id,
            "job_title": job.get("title"),
            "company": job.get("company"),
            "readiness": readiness,
            "counts": summary.get("counts"),
            "total_requirements": summary.get("total_requirements"),
            "report": report,
            "created_at": _now(),
        }
        doc["_id"] = self.db.analyses.insert_one(doc).inserted_id
        cv_oid = _oid(cv_id)
        if cv_oid is not None:
            self.db.cvs.update_one(
                {"_id": cv_oid, "user_id": user_id},
                {"$set": {"last_analysed_at": doc["created_at"], "latest_readiness": readiness}, "$inc": {"analysis_count": 1}},
            )
        return doc

    def list_analyses(self, user_id: str, cv_id: Optional[str] = None, limit: int = 50) -> list[dict]:
        query: dict = {"user_id": user_id}
        if cv_id:
            query["cv_id"] = cv_id
        return list(self.db.analyses.find(query, {"report": 0}).sort("created_at", -1).limit(limit))

    def get_analysis(self, user_id: str, analysis_id: str) -> Optional[dict]:
        oid = _oid(analysis_id)
        return self.db.analyses.find_one({"_id": oid, "user_id": user_id}) if oid else None

    def update_analysis_job(self, user_id: str, analysis_id: str, title: Optional[str], company: Optional[str]) -> bool:
        oid = _oid(analysis_id)
        if oid is None:
            return False
        result = self.db.analyses.update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {
                "job_title": title, "company": company,
                "report.job.title": title, "report.job.company": company,
                "report.job.title_source": "user", "report.job.company_source": "user",
            }},
        )
        return result.matched_count > 0

    def delete_analysis(self, user_id: str, analysis_id: str) -> bool:
        oid = _oid(analysis_id)
        if oid is None:
            return False
        doc = self.db.analyses.find_one_and_delete({"_id": oid, "user_id": user_id}, {"cv_id": 1})
        if not doc:
            return False
        cv_oid = _oid(doc.get("cv_id"))
        if cv_oid is not None:
            self.db.cvs.update_one({"_id": cv_oid, "user_id": user_id, "analysis_count": {"$gt": 0}}, {"$inc": {"analysis_count": -1}})
        return True

    # ------------------------------------------------------------------
    # Guests
    # ------------------------------------------------------------------

    def get_guest(self, guest_id: str) -> Optional[dict]:
        return self.db.guests.find_one({"_id": guest_id})

    def check_guest_cv(self, guest_id: str, cv_hash: str, ip_hash: Optional[str]) -> bool:
        """Read-only check before analysis: permits the unused guest and the same CV again."""
        if ip_hash and self.settings.guest_ip_limit:
            other = self.db.guests.find_one(
                {"ip_hash": ip_hash, "_id": {"$ne": guest_id}, "cv_hash": {"$ne": cv_hash}}
            )
            if other:
                return False
        guest = self.db.guests.find_one({"_id": guest_id})
        return guest is None or guest.get("cv_hash") in (None, cv_hash)

    def claim_guest_cv(self, guest_id: str, cv_hash: str, ip_hash: Optional[str]) -> bool:
        """Bind a guest to one CV. Returns False when the guest already used a different CV.

        The first CV a guest submits is recorded atomically (upsert), so two
        parallel uploads cannot both become "the first one".
        """
        from pymongo import ReturnDocument

        if ip_hash and self.settings.guest_ip_limit:
            other = self.db.guests.find_one({"ip_hash": ip_hash, "_id": {"$ne": guest_id}, "cv_hash": {"$ne": cv_hash}})
            if other:
                return False
        now = _now()
        doc = self.db.guests.find_one_and_update(
            {"_id": guest_id},
            {"$setOnInsert": {"cv_hash": cv_hash, "ip_hash": ip_hash, "created_at": now}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if doc.get("cv_hash") != cv_hash:
            return False
        self.db.guests.update_one({"_id": guest_id}, {"$set": {"last_used_at": now}, "$inc": {"analysis_count": 1}})
        return True

"""Large CV uploads through Vercel Blob: upload tokens, URL checks, download and clean-up.

No network is used: the HTTP layer of careerproof.blob is replaced by a fake.
"""

import base64
import hashlib
import hmac
import io
import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careerproof import blob
from careerproof.api.app import create_app
from careerproof.config import Settings

from helpers import make_pdf

RW_TOKEN = "vercel_blob_rw_AbC123store_secretpart"
STORE_HOST = "abc123store.private.blob.vercel-storage.com"
MB = 1024 * 1024
SAMPLES = Path(__file__).resolve().parent.parent / "careerproof" / "samples"
JD = (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8")
CV_TEXT = (SAMPLES / "demo_cv.txt").read_text(encoding="utf-8")
CV_PDF = make_pdf([[line for line in CV_TEXT.splitlines() if line.strip()]])


def vercel_like_settings(**extra) -> Settings:
    """What the app sees on Vercel with a Blob store: 4 MB direct, 12 MB through Blob."""
    values = dict(
        llm_provider="", mongodb_db=f"test_{uuid.uuid4().hex}", auth_secret="test-secret",
        max_upload_bytes=4 * MB, max_file_bytes=12 * MB, blob_token=RW_TOKEN,
    )
    values.update(extra)
    return Settings(**values)


class FakeBlobHttp:
    """Stands in for urllib: serves stored blobs and records deletes."""

    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.deleted: list[str] = []
        self.fetched: list[str] = []

    def __call__(self, request, timeout):
        url = request.full_url
        assert request.get_header("Authorization") == f"Bearer {RW_TOKEN}"
        if url == f"{blob.API_URL}/delete":
            self.deleted.extend(json.loads(request.data)["urls"])
            return io.BytesIO(b"{}")
        self.fetched.append(url)
        if url not in self.files:
            import urllib.error

            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return io.BytesIO(self.files[url])


@pytest.fixture()
def fake_http(monkeypatch):
    fake = FakeBlobHttp({})
    monkeypatch.setattr(blob, "_open", fake)
    return fake


# --- Token format ---------------------------------------------------------------


def test_client_token_is_signed_with_the_read_write_token():
    token = blob.make_client_token(RW_TOKEN, pathname="cv-uploads/x/cv.pdf", max_bytes=12 * MB,
                                   content_types=["application/pdf"], valid_seconds=600, now_ms=1_000)
    prefix = "vercel_blob_client_AbC123store_"
    assert token.startswith(prefix)
    signature, payload = base64.b64decode(token[len(prefix):]).decode().split(".")
    expected = hmac.new(RW_TOKEN.encode(), payload.encode(), hashlib.sha256).hexdigest()
    assert hmac.compare_digest(signature, expected)
    options = json.loads(base64.b64decode(payload))
    assert options == {
        "pathname": "cv-uploads/x/cv.pdf", "maximumSizeInBytes": 12 * MB, "allowedContentTypes": ["application/pdf"],
        "addRandomSuffix": False, "allowOverwrite": False, "validUntil": 601_000,
    }


def test_paths_are_random_and_cleaned():
    a, b = blob.safe_pathname("../../My CV (final).pdf"), blob.safe_pathname("../../My CV (final).pdf")
    assert a != b
    assert a.startswith("cv-uploads/") and a.count("/") == 2
    name = a.rsplit("/", 1)[1]
    assert name.endswith(".pdf") and ".." not in a and " " not in a and "(" not in name


# --- URL checks (no fetching of arbitrary URLs) ---------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"https://{STORE_HOST}/cv-uploads/abc/cv.pdf",
        "https://abc123store.public.blob.vercel-storage.com/cv-uploads/abc/cv.pdf",
    ],
)
def test_own_store_urls_are_accepted(url):
    assert blob.check_url(url, RW_TOKEN).startswith("https://abc123store.")


@pytest.mark.parametrize(
    "url",
    [
        "http://abc123store.private.blob.vercel-storage.com/cv-uploads/abc/cv.pdf",
        "https://otherstore.private.blob.vercel-storage.com/cv-uploads/abc/cv.pdf",
        "https://abc123store.private.blob.vercel-storage.com/secrets/cv.pdf",
        "https://abc123store.private.blob.vercel-storage.com.evil.com/cv-uploads/abc/cv.pdf",
        "https://abc123store.private.blob.vercel-storage.com@evil.com/cv-uploads/abc/cv.pdf",
        "https://evil.com/cv-uploads/abc/cv.pdf",
        "https://169.254.169.254/cv-uploads/abc/cv.pdf",
        "file:///etc/passwd",
        "not a url",
    ],
)
def test_other_urls_are_refused(url):
    with pytest.raises(blob.BlobProblem) as err:
        blob.check_url(url, RW_TOKEN)
    assert err.value.code == "invalid_upload"


def test_fetch_caps_the_size(fake_http):
    url = f"https://{STORE_HOST}/cv-uploads/abc/big.pdf"
    fake_http.files[url] = b"0" * (2 * MB + 1)
    with pytest.raises(blob.BlobProblem) as err:
        blob.fetch(url, RW_TOKEN, max_bytes=2 * MB)
    assert err.value.code == "file_too_large"


# --- /api/uploads/token -----------------------------------------------------------


def test_small_files_are_sent_directly():
    c = TestClient(create_app(vercel_like_settings()))
    assert c.post("/api/uploads/token", json={"filename": "cv.pdf", "size": 3 * MB}).json() == {"mode": "direct"}


def test_large_files_get_a_blob_token():
    c = TestClient(create_app(vercel_like_settings()))
    body = c.post("/api/uploads/token", json={"filename": "My CV.docx", "size": 9 * MB}).json()
    assert body["mode"] == "blob" and body["access"] == "private"
    assert body["token"].startswith("vercel_blob_client_AbC123store_")
    assert body["pathname"].startswith("cv-uploads/") and body["pathname"].endswith(".docx")
    assert body["content_type"] == blob.CONTENT_TYPES[".docx"]


@pytest.mark.parametrize(
    "settings, payload, status, code",
    [
        (dict(), {"filename": "cv.pdf", "size": 13 * MB}, 413, "file_too_large"),
        (dict(), {"filename": "photo.png", "size": 1 * MB}, 415, "unsupported_file"),
        (dict(), {"filename": "cv.pdf", "size": 0}, 422, "empty_file"),
        (dict(blob_token=""), {"filename": "cv.pdf", "size": 9 * MB}, 413, "file_too_large"),
    ],
)
def test_token_requests_are_validated(settings, payload, status, code):
    c = TestClient(create_app(vercel_like_settings(**settings)))
    r = c.post("/api/uploads/token", json=payload)
    assert r.status_code == status and r.json()["error"]["code"] == code


# --- Analysing a CV uploaded to Blob ------------------------------------------------


def test_guest_blob_upload_is_analysed_then_deleted(fake_http):
    url = f"https://{STORE_HOST}/cv-uploads/abc/aarati.pdf"
    fake_http.files[url] = CV_PDF
    c = TestClient(create_app(vercel_like_settings()))
    r = c.post("/api/analyze", data={"cv_blob_url": url, "job_description": JD})
    assert r.status_code == 200, r.text
    assert r.json()["cv"]["file_type"] == "pdf" and r.json()["cv"]["filename"] == "aarati.pdf"
    assert fake_http.deleted == [url]
    # The guest limit still applies to CVs that arrive through Blob.
    other = f"https://{STORE_HOST}/cv-uploads/def/other.pdf"
    fake_http.files[other] = make_pdf([[line.replace("Aarati", "Bikash") for line in CV_TEXT.splitlines() if line.strip()]])
    r = c.post("/api/analyze", data={"cv_blob_url": other, "job_description": JD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_limit_reached"
    assert other in fake_http.deleted


def test_registered_blob_upload_is_saved_to_the_account(fake_http):
    url = f"https://{STORE_HOST}/cv-uploads/abc/aarati.pdf"
    fake_http.files[url] = CV_PDF
    c = TestClient(create_app(vercel_like_settings()))
    assert c.post("/api/auth/register", json={"name": "A", "email": "blob@example.com", "password": "long enough 1"}).status_code == 201
    r = c.post("/api/analyze/stream", data={"cv_blob_url": url, "job_description": JD})
    saved = json.loads(r.text.strip().splitlines()[-1])["saved"]
    assert c.get(f"/api/cvs/{saved['cv_id']}/file").content == CV_PDF
    assert fake_http.deleted == [url]


def test_foreign_blob_urls_are_never_fetched(fake_http):
    c = TestClient(create_app(vercel_like_settings()))
    r = c.post("/api/analyze", data={"cv_blob_url": "https://evil.com/cv-uploads/a/cv.pdf", "job_description": JD})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_upload"
    assert fake_http.fetched == []


def test_blob_urls_are_refused_without_a_blob_store(fake_http):
    c = TestClient(create_app(vercel_like_settings(blob_token="")))
    r = c.post("/api/analyze", data={"cv_blob_url": f"https://{STORE_HOST}/cv-uploads/a/cv.pdf", "job_description": JD})
    assert r.status_code == 422 and fake_http.fetched == []


def test_missing_blob_is_a_clear_error(fake_http):
    c = TestClient(create_app(vercel_like_settings()))
    r = c.post("/api/analyze", data={"cv_blob_url": f"https://{STORE_HOST}/cv-uploads/gone/cv.pdf", "job_description": JD})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_upload"


def test_sample_cannot_carry_a_blob_url(fake_http):
    c = TestClient(create_app(vercel_like_settings()))
    r = c.post("/api/analyze", data={"demo": "1", "cv_blob_url": f"https://{STORE_HOST}/cv-uploads/a/cv.pdf"})
    assert r.status_code == 422 and fake_http.fetched == []

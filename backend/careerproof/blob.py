"""Vercel Blob support for CV files larger than a Vercel Function request allows.

Vercel Functions reject request bodies over 4.5 MB, so larger CVs (up to the
configured maximum, 12 MB by default) take a different route:

1. The browser asks ``/api/uploads/token`` for a short-lived *client token*.
   The token only allows one upload, to one random path, of one of the CV file
   types, up to the size limit.
2. The browser uploads the file straight to Vercel Blob with that token.
3. The browser sends the blob URL (not the file) to ``/api/analyze``. The
   server checks that the URL belongs to this project's own Blob store,
   downloads it with a size cap, analyses it, and deletes the blob.

Only the standard library is used. The token format matches
``generateClientTokenFromReadWriteToken`` in the official ``@vercel/blob``
package: ``vercel_blob_client_<storeId>_<base64("<hmac hex>.<base64 json>")>``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

API_URL = "https://vercel.com/api/blob"
API_VERSION = "13"
TOKEN_LIFETIME_SECONDS = 10 * 60
CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}
_STORE_HOST = re.compile(r"^(?P<store>[a-z0-9]+)\.(?:public|private)\.blob\.vercel-storage\.com$")


class BlobProblem(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def store_id(read_write_token: str) -> str:
    """``vercel_blob_rw_<storeId>_<secret>`` -> ``storeId``."""
    parts = read_write_token.split("_")
    if len(parts) < 5 or not parts[3]:
        raise BlobProblem("blob_misconfigured", "File uploads are not configured correctly on this server.", 503)
    return parts[3]


def safe_pathname(filename: str) -> str:
    """A random, unguessable path that keeps only a cleaned-up file name."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]).strip(".-")[:80] or "cv"
    return f"cv-uploads/{secrets.token_urlsafe(16)}/{name}"


def extension(filename: str) -> str:
    match = re.search(r"\.[A-Za-z0-9]+$", filename or "")
    return match.group(0).lower() if match else ""


def make_client_token(read_write_token: str, *, pathname: str, max_bytes: int,
                      content_types: list[str], valid_seconds: int = TOKEN_LIFETIME_SECONDS,
                      now_ms: Optional[int] = None) -> str:
    sid = store_id(read_write_token)
    valid_until = (now_ms if now_ms is not None else int(time.time() * 1000)) + valid_seconds * 1000
    options = {
        "pathname": pathname,
        "maximumSizeInBytes": max_bytes,
        "allowedContentTypes": content_types,
        "addRandomSuffix": False,
        "allowOverwrite": False,
        "validUntil": valid_until,
    }
    payload = base64.b64encode(json.dumps(options, separators=(",", ":")).encode("utf-8")).decode("ascii")
    signature = hmac.new(read_write_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"vercel_blob_client_{sid}_" + base64.b64encode(f"{signature}.{payload}".encode("utf-8")).decode("ascii")


def check_url(url: str, read_write_token: str) -> str:
    """Accept only https URLs in this project's own Blob store, under cv-uploads/."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        parsed = None
    match = _STORE_HOST.match((parsed.hostname or "").lower()) if parsed else None
    if (
        not parsed
        or parsed.scheme != "https"
        or parsed.port not in (None, 443)
        or parsed.username or parsed.password
        or not match
        or match.group("store") != store_id(read_write_token).lower()
        or not parsed.path.startswith("/cv-uploads/")
    ):
        raise BlobProblem("invalid_upload", "The uploaded file could not be found. Please upload your CV again.", 422)
    return urllib.parse.urlunsplit(("https", parsed.hostname, parsed.path, "", ""))


def _open(request: urllib.request.Request, timeout: float):
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - URL checked by check_url / fixed API URL


def fetch(url: str, read_write_token: str, max_bytes: int, timeout: float = 30.0) -> bytes:
    clean = check_url(url, read_write_token)
    request = urllib.request.Request(clean, headers={"authorization": f"Bearer {read_write_token}"})
    try:
        with _open(request, timeout) as response:
            data = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise BlobProblem("invalid_upload", "The uploaded file could not be found. Please upload your CV again.", 422) from exc
        raise BlobProblem("upload_unavailable", "The uploaded file could not be read. Please try again.", 502) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BlobProblem("upload_unavailable", "The uploaded file could not be read. Please try again.", 502) from exc
    if len(data) > max_bytes:
        raise BlobProblem("file_too_large", f"The upload is too large. CV files up to {max_bytes // (1024 * 1024)} MB are supported.", 413)
    return data


def delete(url: str, read_write_token: str, timeout: float = 15.0) -> bool:
    """Best effort: the analysis result never depends on the delete succeeding."""
    try:
        clean = check_url(url, read_write_token)
        request = urllib.request.Request(
            f"{API_URL}/delete",
            data=json.dumps({"urls": [clean]}).encode("utf-8"),
            method="POST",
            headers={
                "authorization": f"Bearer {read_write_token}",
                "content-type": "application/json",
                "x-api-version": API_VERSION,
                "x-vercel-blob-store-id": store_id(read_write_token),
            },
        )
        with _open(request, timeout):
            return True
    except Exception:
        return False

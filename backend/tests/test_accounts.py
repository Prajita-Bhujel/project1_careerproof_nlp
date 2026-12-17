"""Accounts, guest one-CV limit, saved CVs/reports and per-user isolation.

Runs against the in-memory MongoDB (mongomock) used when MONGODB_URI is not set.
"""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careerproof.api.app import create_app
from careerproof.config import Settings

from helpers import make_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "careerproof" / "samples"
JD = (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8")
CV_TEXT = (SAMPLES / "demo_cv.txt").read_text(encoding="utf-8")
OTHER_CV = CV_TEXT.replace("Aarati Shrestha", "Bikash Tamang").replace("Smart Library", "Hostel Booking")


@pytest.fixture()
def app():
    return create_app(Settings(llm_provider="", mongodb_db=f"test_{uuid.uuid4().hex}", auth_secret="test-secret"))


def new_client(app) -> TestClient:
    return TestClient(app)


def register(client: TestClient, email: str = "aarati@example.com", password: str = "correct horse 1") -> dict:
    r = client.post("/api/auth/register", json={"name": "Aarati", "email": email, "password": password})
    assert r.status_code == 201, r.text
    return r.json()["user"]


def stream_result(r) -> dict:
    events = [json.loads(line) for line in r.text.strip().splitlines()]
    assert events[-1]["type"] == "result", events[-1]
    return events[-1]


# --- Guests ------------------------------------------------------------------


def test_guest_can_analyse_one_cv_and_rerun_it(app):
    c = new_client(app)
    assert c.get("/api/auth/session").json()["guest"] == {"cv_limit": 1, "cv_used": False}
    r = c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 200
    assert "cp_guest" in r.cookies
    assert c.get("/api/auth/session").json()["guest"]["cv_used"] is True
    # Same CV against another job: allowed. A PDF of the same text counts as the same CV.
    assert c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD + "\nNice to have: Docker."}).status_code == 200
    lines = [l for l in CV_TEXT.splitlines() if l.strip()]
    pdf = make_pdf([lines])
    assert c.post("/api/analyze", files={"cv_file": ("cv.pdf", pdf, "application/pdf")}, data={"job_description": JD}).status_code == 200


def test_guest_second_cv_is_refused_on_the_server(app):
    c = new_client(app)
    assert c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD}).status_code == 200
    r = c.post("/api/analyze", data={"cv_text": OTHER_CV, "job_description": JD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_limit_reached"
    r = c.post("/api/analyze/stream", data={"cv_text": OTHER_CV, "job_description": JD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_limit_reached"


def test_guest_cannot_use_saved_cv_endpoints(app):
    c = new_client(app)
    for path in ("/api/cvs", "/api/analyses"):
        r = c.get(path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "login_required"
    r = c.post("/api/analyze", data={"cv_id": "0" * 24, "job_description": JD})
    assert r.status_code == 401


def test_demo_does_not_use_the_guest_cv(app):
    c = new_client(app)
    assert c.post("/api/analyze", data={"demo": "1"}).status_code == 200
    assert c.post("/api/analyze", data={"cv_text": OTHER_CV, "job_description": JD}).status_code == 200


def test_demo_flag_cannot_be_used_to_bypass_the_limit_with_a_personal_cv(app):
    c = new_client(app)
    r = c.post("/api/analyze", data={"demo": "1", "cv_text": OTHER_CV, "job_description": JD})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_demo_request"
    assert c.get("/api/auth/session").json()["guest"]["cv_used"] is False


def test_invalid_personal_cv_does_not_consume_guest_allowance(app):
    c = new_client(app)
    r = c.post("/api/analyze", data={"cv_text": "Python Django", "job_description": JD})
    assert r.status_code == 422
    assert c.get("/api/auth/session").json()["guest"]["cv_used"] is False


def test_tampered_guest_cookie_gets_a_fresh_guest_not_a_bypass(app):
    c = new_client(app)
    c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    token = c.cookies.get("cp_guest")
    c.cookies.clear()
    c.cookies.set("cp_guest", token[:-2] + ("AA" if not token.endswith("AA") else "BB"))
    # A forged cookie is ignored (treated as a brand-new guest), never trusted.
    r = c.get("/api/auth/session").json()
    assert r["guest"]["cv_used"] is False


def test_guest_ip_limit_when_enabled():
    app = create_app(Settings(llm_provider="", mongodb_db=f"test_{uuid.uuid4().hex}", auth_secret="s", guest_ip_limit=True))
    a, b = TestClient(app), TestClient(app)
    headers = {"x-real-ip": "203.0.113.7"}
    assert a.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD}, headers=headers).status_code == 200
    r = b.post("/api/analyze", data={"cv_text": OTHER_CV, "job_description": JD}, headers=headers)
    assert r.status_code == 403


# --- Registered users ---------------------------------------------------------


def test_register_login_logout(app):
    c = new_client(app)
    user = register(c)
    assert user["email"] == "aarati@example.com"
    assert c.get("/api/auth/session").json()["user"]["email"] == "aarati@example.com"
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/session").json()["user"] is None
    r = c.post("/api/auth/login", json={"email": "AARATI@example.com ", "password": "wrong password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    r = c.post("/api/auth/login", json={"email": "AARATI@example.com ", "password": "correct horse 1"})
    assert r.status_code == 200 and "cp_session" in r.cookies


@pytest.mark.parametrize(
    "body, code",
    [
        ({"name": "", "email": "a@b.co", "password": "longenough"}, "invalid_registration"),
        ({"name": "A", "email": "not-an-email", "password": "longenough"}, "invalid_registration"),
        ({"name": "A", "email": "a@b.co", "password": "short"}, "invalid_registration"),
    ],
)
def test_registration_validation(app, body, code):
    r = new_client(app).post("/api/auth/register", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_duplicate_email_is_refused(app):
    register(new_client(app))
    r = new_client(app).post("/api/auth/register", json={"name": "X", "email": "Aarati@Example.com", "password": "another pass"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_registered_user_uploads_multiple_cvs_and_they_are_saved(app):
    c = new_client(app)
    register(c)
    r1 = c.post("/api/analyze/stream", data={"cv_text": CV_TEXT, "job_description": JD})
    saved1 = stream_result(r1)["saved"]
    lines = [l for l in OTHER_CV.splitlines() if l.strip()]
    r2 = c.post("/api/analyze/stream", files={"cv_file": ("bikash.pdf", make_pdf([lines]), "application/pdf")}, data={"job_description": JD})
    saved2 = stream_result(r2)["saved"]
    assert saved1["cv_id"] != saved2["cv_id"]

    cvs = c.get("/api/cvs").json()["cvs"]
    names = sorted(cv["filename"] for cv in cvs)
    assert names[0] == "Pasted CV: Aarati Shrestha" and names[1] == "bikash.pdf"
    assert all(cv["analysis_count"] == 1 and cv["latest_readiness"] is not None for cv in cvs)

    # The original file can be downloaded again.
    pdf = c.get(f"/api/cvs/{saved2['cv_id']}/file")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"

    # Re-analyse a saved CV against a job without re-uploading it.
    r3 = c.post("/api/analyze/stream", data={"cv_id": saved2["cv_id"], "job_description": JD})
    assert stream_result(r3)["saved"]["cv_id"] == saved2["cv_id"]
    assert len(c.get("/api/analyses", params={"cv_id": saved2["cv_id"]}).json()["analyses"]) == 2

    report = c.get(f"/api/analyses/{saved1['analysis_id']}").json()
    assert report["report"]["summary"]["total_requirements"] > 10

    # Uploading the same CV again does not create a duplicate record.
    c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert len(c.get("/api/cvs").json()["cvs"]) == 2


def test_cv_limit_per_account():
    app = create_app(Settings(llm_provider="", mongodb_db=f"test_{uuid.uuid4().hex}", auth_secret="s", max_cvs_per_user=1))
    c = TestClient(app)
    register(c)
    assert c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD}).status_code == 200
    r = c.post("/api/analyze", data={"cv_text": OTHER_CV, "job_description": JD})
    assert r.status_code == 409 and r.json()["error"]["code"] == "cv_limit_reached"


def test_users_cannot_access_each_others_records(app):
    owner, other = new_client(app), new_client(app)
    register(owner, "owner@example.com")
    register(other, "other@example.com")
    saved = stream_result(owner.post("/api/analyze/stream", data={"cv_text": CV_TEXT, "job_description": JD}))["saved"]
    cv_id, analysis_id = saved["cv_id"], saved["analysis_id"]

    assert other.get("/api/cvs").json()["cvs"] == []
    assert other.get("/api/analyses").json()["analyses"] == []
    assert other.get(f"/api/cvs/{cv_id}").status_code == 404
    assert other.get(f"/api/cvs/{cv_id}/file").status_code == 404
    assert other.get(f"/api/analyses/{analysis_id}").status_code == 404
    assert other.delete(f"/api/cvs/{cv_id}").status_code == 404
    assert other.delete(f"/api/analyses/{analysis_id}").status_code == 404
    assert other.patch(f"/api/analyses/{analysis_id}/job", json={"title": "x"}).status_code == 404
    r = other.post("/api/analyze", data={"cv_id": cv_id, "job_description": JD})
    assert r.status_code == 404 and r.json()["error"]["code"] == "cv_not_found"
    # The owner still has everything.
    assert owner.get(f"/api/analyses/{analysis_id}").status_code == 200


def test_delete_cv_removes_its_reports(app):
    c = new_client(app)
    register(c)
    saved = stream_result(c.post("/api/analyze/stream", data={"cv_text": CV_TEXT, "job_description": JD}))["saved"]
    assert c.patch(f"/api/analyses/{saved['analysis_id']}/job", json={"title": "Backend Intern", "company": "Acme"}).status_code == 200
    assert c.get("/api/analyses").json()["analyses"][0]["job_title"] == "Backend Intern"
    assert c.delete(f"/api/cvs/{saved['cv_id']}").status_code == 200
    assert c.get("/api/cvs").json()["cvs"] == []
    assert c.get("/api/analyses").json()["analyses"] == []


def test_forged_session_cookie_is_rejected(app):
    c = new_client(app)
    register(c)
    token = c.cookies.get("cp_session")
    body, _mac = token.rsplit(".", 1)
    c.cookies.clear()
    c.cookies.set("cp_session", body + ".invalidsignature")
    assert c.get("/api/auth/session").json()["user"] is None
    assert c.get("/api/cvs").status_code == 401


def test_deployment_without_database_fails_clearly():
    app = create_app(Settings(llm_provider="", require_db=True, mongodb_uri="", auth_secret="s"))
    c = TestClient(app)
    r = c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 503 and r.json()["error"]["code"] == "database_unavailable"
    assert c.get("/api/auth/session").json()["database"]["available"] is False
    # Health and the demo still work.
    assert c.get("/api/health").json()["status"] == "ok"
    assert c.post("/api/analyze", data={"demo": "1"}).status_code == 200


def test_password_is_hashed_not_stored(app):
    from careerproof.db import _clients

    c = new_client(app)
    register(c, password="plain text secret")
    db_name = [n for n in _clients["mongomock://"].list_database_names() if n.startswith("test_")]
    stored = [u for n in db_name for u in _clients["mongomock://"][n].users.find({"email": "aarati@example.com"})]
    assert stored and all("plain text secret" not in u["password_hash"] and u["password_hash"].startswith("pbkdf2_sha256$") for u in stored)


def test_deployment_without_secret_still_serves_the_sample_but_not_real_cvs():
    for settings in (
        Settings(llm_provider="", require_db=True, mongodb_uri="", auth_secret=""),
        Settings(llm_provider="", require_db=True, mongodb_uri="mongodb://127.0.0.1:1/", auth_secret=""),
    ):
        c = TestClient(create_app(settings))
        assert c.post("/api/analyze", data={"demo": "1"}).status_code == 200
        stream = c.post("/api/analyze/stream", data={"demo": "1"})
        assert stream.status_code == 200 and stream_result(stream)["report"]["cv"]["is_demo"] is True
    # A real CV is refused: without the secret the guest limit could not be enforced.
    c = TestClient(create_app(Settings(llm_provider="", require_db=True, mongodb_uri="", auth_secret="")))
    r = c.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 503 and r.json()["error"]["code"] in ("server_not_configured", "database_unavailable")


def test_database_without_secret_refuses_guest_cvs():
    from careerproof.db import Store

    working = create_app(Settings(llm_provider="", require_db=True, auth_secret=""),
                         store=Store(Settings(llm_provider="", mongodb_db=f"test_{uuid.uuid4().hex}")))
    r = TestClient(working).post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 503 and r.json()["error"]["code"] == "server_not_configured"

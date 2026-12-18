"""HTTP API: uploads, validation, streaming progress, privacy and error handling."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careerproof.api.app import create_app
from careerproof.config import Settings

from helpers import make_docx, make_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "careerproof" / "samples"
JD = (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8")
CV_TEXT = (SAMPLES / "demo_cv.txt").read_text(encoding="utf-8")
SECRET_PHRASE = "Smart Library Management System"


@pytest.fixture()
def client():
    return TestClient(create_app(Settings(llm_provider="")))


def test_health_reports_baseline_engine_without_credentials(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["engine"]["baseline"] is True
    assert body["engine"]["llm"]["configured"] is False


def test_analyze_pasted_text(client):
    r = client.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 200
    report = r.json()
    assert report["summary"]["total_requirements"] == len(report["requirements"]) > 10
    assert report["engine"]["mode"] == "baseline"
    assert report["job"]["title"] == "Junior Python Developer (Intern)"


def test_analyze_pdf_upload(client):
    lines = [l for l in CV_TEXT.splitlines() if l.strip()]
    pdf = make_pdf([lines[:30], lines[30:]])
    r = client.post("/api/analyze", files={"cv_file": ("aarati.pdf", pdf, "application/pdf")}, data={"job_description": JD})
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["cv"]["file_type"] == "pdf" and report["cv"]["pages"] == 2
    assert any(e["location"]["page"] for e in report["evidence"])


def test_analyze_docx_upload(client):
    blocks = [("para", "Aarati Shrestha"), ("heading", "Skills"), ("para", "Python, Django, MySQL, Git")]
    blocks += [("heading", "Projects"), ("para", "Smart Library Management System")]
    blocks += [("bullet", "Developed a web application using Django and MySQL to manage book issues, returns and fines for the campus library.")]
    blocks += [("heading", "Education"), ("para", "BSc CSIT, Tribhuvan University | 2021 - Present")]
    r = client.post(
        "/api/analyze",
        files={"cv_file": ("cv.docx", make_docx(blocks), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"job_description": JD},
    )
    assert r.status_code == 200, r.text
    assert r.json()["cv"]["file_type"] == "docx"


def test_user_supplied_title_and_company_win(client):
    r = client.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD, "job_title": "Backend Intern", "company": "Example Co"})
    job = r.json()["job"]
    assert (job["title"], job["title_source"], job["company"], job["company_source"]) == ("Backend Intern", "user", "Example Co", "user")


@pytest.mark.parametrize(
    "data, files, code, status",
    [
        ({"cv_text": CV_TEXT, "job_description": ""}, None, "job_description_required", 422),
        ({"cv_text": CV_TEXT, "job_description": "Python developer"}, None, "job_description_too_short", 422),
        ({"job_description": JD}, None, "cv_required", 422),
        ({"cv_text": "Python Django", "job_description": JD}, None, "cv_too_short", 422),
        ({"job_description": JD}, {"cv_file": ("empty.pdf", b"", "application/pdf")}, "empty_file", 422),
        ({"job_description": JD}, {"cv_file": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100, "image/png")}, "unsupported_file", 415),
        ({"job_description": JD}, {"cv_file": ("scan.pdf", make_pdf([[]], image_only=True), "application/pdf")}, "no_text_layer", 422),
        ({"cv_text": CV_TEXT, "job_description": "We are a friendly team in Lalitpur and we love what we do every day."}, None, "no_requirements_found", 422),
    ],
)
def test_invalid_inputs_get_clear_errors(client, data, files, code, status):
    r = client.post("/api/analyze", data=data, files=files)
    assert r.status_code == status, r.text
    assert r.json()["error"]["code"] == code
    assert r.json()["error"]["message"]


def test_large_file_is_rejected(client):
    big = b"%PDF-1.4\n" + b"0" * (13 * 1024 * 1024)
    r = client.post("/api/analyze", files={"cv_file": ("big.pdf", big, "application/pdf")}, data={"job_description": JD})
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "file_too_large"


def test_stream_reports_each_stage_before_the_result(client):
    r = client.post("/api/analyze/stream", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.status_code == 200
    events = [json.loads(line) for line in r.text.strip().splitlines()]
    stages = [e["key"] for e in events if e["type"] == "stage"]
    assert stages == ["reading_cv", "profile", "requirements", "evidence", "classification", "recommendations"]
    assert events[-1]["type"] == "result"


def test_stream_validation_errors_are_http_errors(client):
    r = client.post("/api/analyze/stream", data={"cv_text": CV_TEXT, "job_description": ""})
    assert r.status_code == 422


def test_job_preview_detects_title_and_company(client):
    body = client.post("/api/job/preview", json={"text": JD}).json()
    assert body["title"] == "Junior Python Developer (Intern)"
    assert body["company"] == "Himalayan Data Labs Pvt. Ltd."
    assert body["requirement_count"] > 10


def test_demo_is_labelled_and_uses_the_real_pipeline(client):
    r = client.post("/api/analyze", data={"demo": "1"})
    assert r.status_code == 200
    assert r.json()["cv"]["is_demo"] is True
    assert "fictional" in client.get("/api/demo").json()["note"].lower()


def test_logs_never_contain_document_text(client, caplog):
    caplog.set_level(logging.DEBUG)
    client.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    client.post("/api/analyze", data={"cv_text": "x", "job_description": JD})
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert SECRET_PHRASE not in logged
    assert "aarati" not in logged.lower()


def test_api_responses_are_not_cached(client):
    r = client.post("/api/analyze", data={"cv_text": CV_TEXT, "job_description": JD})
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"

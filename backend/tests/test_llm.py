"""Optional LLM layer: missing credentials, API failures and output validation."""

from pathlib import Path

from fastapi.testclient import TestClient

from careerproof.api.app import create_app
from careerproof.config import Settings
from careerproof.llm.providers import LLMError, build_provider, provider_status
from careerproof.llm.refine import make_refiner

from helpers import run

SAMPLES = Path(__file__).resolve().parent.parent / "careerproof" / "samples"
CV = (SAMPLES / "demo_cv.txt").read_text(encoding="utf-8")
JD = (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8") + "\n- Familiarity with Celery task queues is a plus.\n"


class FakeProvider:
    name = "fake"
    model = "fake-model"

    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.calls = 0

    def complete_json(self, system, user, schema):
        self.calls += 1
        assert "Job description" in user
        assert "Aarati" not in user  # the CV is never sent
        if self.error:
            raise LLMError(self.error)
        return self.payload


def test_missing_credentials_means_no_provider():
    assert build_provider(Settings(llm_provider="anthropic", anthropic_api_key="")) is None
    status = provider_status(Settings(llm_provider="anthropic", anthropic_api_key=""))
    assert status["configured"] is False and "ANTHROPIC_API_KEY" in status["reason"]
    assert build_provider(Settings(llm_provider="")) is None


def test_provider_failure_falls_back_to_baseline():
    refiner = make_refiner(FakeProvider(error="the provider could not be reached"))
    report = run(CV, JD, refiner)
    assert report.engine.mode == "baseline"
    assert any("skipped" in n for n in report.engine.notes)
    assert report.summary.total_requirements > 10


def test_valid_llm_requirements_are_added_and_fabricated_ones_dropped():
    payload = {
        "requirements": [
            {"name": "Celery", "category": "tool_technology", "priority": "preferred", "quote": "Familiarity with Celery task queues is a plus."},
            {"name": "Kafka", "category": "tool_technology", "priority": "required", "quote": "Strong Kafka streaming experience."},
            {"name": "Python", "category": "technical_skill", "priority": "required", "quote": "Strong programming skills in Python."},
        ]
    }
    provider = FakeProvider(payload)
    report = run(CV, JD, make_refiner(provider))
    assert provider.calls == 1
    assert report.engine.mode == "baseline+llm"
    names = {r.name: r for r in report.requirements}
    assert "Celery" in names and names["Celery"].extracted_by == "llm"
    assert "Kafka" not in names  # its quote is not in the job description
    assert sum(1 for r in report.requirements if r.name == "Python") == 1  # no duplicate
    assert any("discarded" in n for n in report.engine.notes)
    # IDs stay unique and sequential after merging.
    assert [r.id for r in report.requirements] == [f"R{i}" for i in range(1, len(report.requirements) + 1)]


def test_malformed_llm_output_is_ignored():
    report = run(CV, JD, make_refiner(FakeProvider({"unexpected": True})))
    assert report.engine.mode == "baseline"


def test_api_with_fake_provider_reports_llm_mode():
    payload = {"requirements": [{"name": "Celery", "category": "tool_technology", "priority": "preferred", "quote": "Familiarity with Celery task queues is a plus."}]}
    client = TestClient(create_app(Settings(), provider=FakeProvider(payload)))
    r = client.post("/api/analyze", data={"cv_text": CV, "job_description": JD})
    assert r.status_code == 200
    assert r.json()["engine"]["mode"] == "baseline+llm"
    assert client.get("/api/health").json()["engine"]["llm"]["configured"] is True

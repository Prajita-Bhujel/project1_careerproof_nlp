"""Vercel deployment: entry point, frontend fallback, limits and manifest consistency."""

import importlib.util
import json
import re
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from careerproof.api.app import create_app
from careerproof.config import Settings

REPO = Path(__file__).resolve().parents[2]
HTML = {"Accept": "text/html,application/xhtml+xml"}


def _dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>CareerProof NP</title>", encoding="utf-8")
    (dist / "assets" / "app-123.js").write_text("console.log(1)", encoding="utf-8")
    return dist


def test_root_entry_point_exposes_the_app():
    spec = importlib.util.spec_from_file_location("vercel_main", REPO / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    client = TestClient(module.app)
    assert client.get("/api/health").json()["status"] == "ok"


def test_frontend_routes_fall_back_to_index_but_api_does_not(tmp_path):
    client = TestClient(create_app(Settings(frontend_dist=_dist(tmp_path))))
    assert "CareerProof NP" in client.get("/", headers=HTML).text
    assert "CareerProof NP" in client.get("/report", headers=HTML).text  # client-side route
    assert client.get("/assets/app-123.js").text == "console.log(1)"
    assert client.get("/assets/missing.js").status_code == 404
    missing_api = client.get("/api/missing", headers=HTML)
    assert missing_api.status_code == 404 and missing_api.json()["error"]["code"] == "not_found"


def test_missing_frontend_build_gives_a_clear_message(tmp_path):
    client = TestClient(create_app(Settings(frontend_dist=tmp_path / "not-built")))
    r = client.get("/", headers=HTML)
    assert r.status_code == 404 and r.json()["error"]["code"] == "frontend_not_built"


def test_upload_limit_fits_vercel(monkeypatch):
    monkeypatch.delenv("CAREERPROOF_MAX_UPLOAD_MB", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    # Locally a 12 MB CV is sent directly.
    assert Settings().max_file_bytes == Settings().max_upload_bytes == 12 * 1024 * 1024
    monkeypatch.setenv("CAREERPROOF_MAX_UPLOAD_MB", "10")
    assert Settings().max_upload_bytes == 10 * 1024 * 1024
    monkeypatch.setenv("CAREERPROOF_MAX_UPLOAD_MB", "12")
    monkeypatch.setenv("VERCEL", "1")
    # On Vercel direct request bodies stop at 4 MB (Vercel rejects bodies over 4.5 MB);
    # larger files, up to 12 MB, go through Vercel Blob.
    assert Settings().max_upload_bytes == 4 * 1024 * 1024
    assert Settings().max_file_bytes == 12 * 1024 * 1024


def test_deployment_manifest_pins_match_local_requirements():
    pins = {}
    for line in (REPO / "backend" / "requirements.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==([\w.]+)", line.strip())
        if m:
            pins[m.group(1).lower()] = m.group(2)
    deployed = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    for dep in deployed:
        name, version = dep.split("==")
        assert pins.get(name.lower()) == version, dep
    assert "uvicorn" not in " ".join(deployed)  # Vercel runs the ASGI app itself


def test_vercel_config():
    config = json.loads((REPO / "vercel.json").read_text(encoding="utf-8"))
    assert config["framework"] == "fastapi"
    assert "main.py" in config["functions"]
    assert config["regions"] == ["bom1"]
    assert "npm run build --prefix frontend" in config["buildCommand"]
    sources = [h["source"] for h in config["headers"]]
    assert "/assets/(.*)" in sources

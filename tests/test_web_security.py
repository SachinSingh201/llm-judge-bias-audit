"""Security and web UI tests for Project 2 (EvalOps Studio)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.config import Settings
from src.web.app import create_app
from src.web.security import EvalDatabase


def _make_client(tmp_path: Path, rate_limit: int = 30) -> TestClient:
    cfg = Settings(
        db_path=tmp_path / "app.db",
        session_secret="test-secret-key-32-bytes-minimum!",
        demo_customer_password="cust-secret-pass",
        demo_admin_password="adm-secret-pass",
        rate_limit_per_minute=rate_limit,
        debug=False,
    )
    db = EvalDatabase(cfg.db_path)
    return TestClient(create_app(settings=cfg, db=db))


def test_security_headers_and_hidden_docs(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.get("/")
    assert res.status_code == 200
    assert "Content-Security-Policy" in res.headers
    assert res.headers["X-Frame-Options"] == "DENY"
    assert client.get("/docs").status_code == 404
    assert client.get("/.env").status_code == 404


def test_admin_route_protection_and_vote_flow(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    assert client.post("/api/admin/votes/clear").status_code == 401

    login_c = client.post("/api/auth/login", json={"email": "customer@zonmart.example", "password": "cust-secret-pass"})
    assert login_c.status_code == 200
    assert client.post("/api/admin/votes/clear").status_code == 403

    # Blind vote works for customer
    vote = client.post("/api/vote", json={"question_id": "q_01", "human_winner": "B"})
    assert vote.status_code == 200
    assert vote.json()["question_id"] == "q_01"

    login_a = client.post("/api/auth/login", json={"email": "admin@zonmart.example", "password": "adm-secret-pass"})
    assert login_a.status_code == 200
    assert client.post("/api/admin/votes/clear").status_code == 200


def test_rate_limit_and_routes(tmp_path: Path) -> None:
    client = _make_client(tmp_path, rate_limit=4)
    for _ in range(4):
        assert client.get("/api/health").status_code == 200
    assert client.get("/api/health").status_code == 429

    client2 = _make_client(tmp_path / "c2")
    for route in ("/", "/mlops", "/login", "/static/favicon.svg", "/static/styles.css", "/static/app.js"):
        assert client2.get(route).status_code == 200
    missing = client2.get("/does-not-exist")
    assert missing.status_code == 404
    assert "404" in missing.text

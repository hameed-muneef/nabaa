"""CORS: بلا هذه القائمة يرفض WebView الإرسال قبل أن يصل إلى الخدمة."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_preflight_from_capacitor_origin_is_allowed():
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/wells/contribute",
            headers={
                "Origin": "capacitor://localhost",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert response.status_code in (200, 204)
    assert response.headers["access-control-allow-origin"] == "capacitor://localhost"


def test_preflight_from_an_unknown_origin_is_refused():
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/wells/contribute",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
    assert "access-control-allow-origin" not in response.headers


def test_post_with_allowed_origin_carries_the_header(monkeypatch, tmp_path):
    monkeypatch.setenv("NABAA_STAGING_FILE", str(tmp_path / "staging.json"))
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/wells/contribute",
            headers={"Origin": "http://localhost:5173"},
            json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "dry"},
        )
    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"

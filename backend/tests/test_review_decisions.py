"""اختبارات قرار المراجعة: التصحيح يصل، والرفض حالة حقيقية، والجسم الغريب يُرفض."""

from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

TOKEN = "test-admin-token"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "package_dir", str(tmp_path / "packages"), raising=False)
    (tmp_path / "packages").mkdir()
    monkeypatch.setenv("NABAA_STAGING_FILE", str(tmp_path / "staging.json"))
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", TOKEN)
    with TestClient(app) as test_client:
        yield test_client


def contribute(client, **overrides):
    body = {
        "lat": 15.780210,
        "lon": 43.951730,
        "claimed_outcome": "dry",
        "depth_m": 900,
        "notes": "بئر جاف حتى 900 م",
    }
    body.update(overrides)
    response = client.post("/api/v1/wells/contribute", json=body)
    assert response.status_code == 201
    return response.json()["id"]


def staging(tmp_path):
    return json.loads((tmp_path / "staging.json").read_text(encoding="utf-8"))


def test_corrected_depth_is_what_the_server_keeps(client, tmp_path):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/verify",
        headers={"X-Admin-Token": TOKEN},
        json={
            "reviewer": "فاتح",
            "outcome": "dry",
            "verification": "witnessed",
            "corrections": [{"field": "depth_m", "from": "900", "to": "320"}],
        },
    )
    assert response.status_code == 200, response.text
    data = staging(tmp_path)
    assert data["wells"][0]["depth_m"] == 320
    assert data["wells"][0]["corrections"] == [
        {"field": "depth_m", "from": 900.0, "to": 320.0, "reviewer": "فاتح", "at": data["wells"][0]["corrections"][0]["at"]}
    ]
    contribution = data["contributions"][0]
    assert contribution["depth_m"] == 320
    assert contribution["status"] == "verified"


def test_corrected_outcome_becomes_the_well_outcome(client, tmp_path):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/verify",
        headers={"X-Admin-Token": TOKEN},
        json={
            "reviewer": "فاتح",
            "outcome": "dry",
            "verification": "documented",
            "corrections": [{"field": "outcome", "from": "dry", "to": "weak"}],
        },
    )
    assert response.status_code == 200, response.text
    assert staging(tmp_path)["wells"][0]["outcome"] == "weak"


def test_unparseable_correction_is_refused_and_changes_nothing(client, tmp_path):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/verify",
        headers={"X-Admin-Token": TOKEN},
        json={
            "reviewer": "فاتح",
            "outcome": "dry",
            "verification": "witnessed",
            "corrections": [{"field": "depth_m", "from": "900", "to": "عميق"}],
        },
    )
    assert response.status_code == 422
    data = staging(tmp_path)
    assert data["wells"] == []
    assert data["contributions"][0]["status"] == "pending"
    assert data["contributions"][0]["depth_m"] == 900


def test_unknown_correction_field_is_refused(client):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/verify",
        headers={"X-Admin-Token": TOKEN},
        json={
            "reviewer": "فاتح",
            "outcome": "dry",
            "verification": "witnessed",
            "corrections": [{"field": "yield_lps", "from": None, "to": "3"}],
        },
    )
    assert response.status_code == 422


def test_unknown_body_field_is_refused_not_ignored(client):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/verify",
        headers={"X-Admin-Token": TOKEN},
        json={"reviewer": "فاتح", "outcome": "dry", "verification": "witnessed", "depth": 320},
    )
    assert response.status_code == 422


def test_rejection_leaves_pending_and_is_not_approved(client, tmp_path):
    keep = contribute(client)
    drop = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{drop}/reject",
        headers={"X-Admin-Token": TOKEN},
        json={"reviewer": "فاتح", "note": "الموقع غير مؤكد", "corrections": []},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    pending = client.get("/api/v1/admin/wells/pending", headers={"X-Admin-Token": TOKEN}).json()
    assert [row["id"] for row in pending["pending"]] == [keep]
    approved = client.get("/api/v1/wells/approved").json()
    assert approved["count"] == 0
    data = staging(tmp_path)
    assert [row["status"] for row in data["contributions"]] == ["pending", "rejected"]


def test_rejection_carries_corrections_into_the_record(client, tmp_path):
    well_id = contribute(client)
    response = client.post(
        f"/api/v1/admin/wells/{well_id}/reject",
        headers={"X-Admin-Token": TOKEN},
        json={
            "reviewer": "فاتح",
            "note": "عمق غير مؤكد",
            "corrections": [{"field": "depth_m", "from": "900", "to": "300"}],
        },
    )
    assert response.status_code == 200, response.text
    contribution = staging(tmp_path)["contributions"][0]
    assert contribution["depth_m"] == 300
    assert contribution["corrections"][0]["from"] == 900.0


def test_rejection_requires_the_admin_token(client):
    well_id = contribute(client)
    assert client.post(f"/api/v1/admin/wells/{well_id}/reject", json={"reviewer": "فاتح"}).status_code == 403

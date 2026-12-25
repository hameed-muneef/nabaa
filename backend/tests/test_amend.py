"""تعديل سجل في الانتظار: محمي برمز إداري، ومحفوظ بمن عدّله، ولا يمسّ النتيجة أو الموقع."""

from __future__ import annotations

import json
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "package_dir", str(tmp_path), raising=False)
    monkeypatch.setenv("NABAA_STAGING_FILE", str(tmp_path / "staging.json"))
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", "admin-token")
    with TestClient(app) as test_client:
        yield test_client


def _create(client) -> int:
    return client.post(
        "/api/v1/wells/contribute",
        json={"lat": 15.924361, "lon": 44.007408, "claimed_outcome": "dry",
              "coordinate_type": "read_from_map", "source": "Fateh"},
    ).json()["id"]


def test_amend_fills_depth_and_year(client):
    contribution_id = _create(client)
    response = client.patch(
        f"/api/v1/admin/wells/{contribution_id}",
        headers={"X-Admin-Token": "admin-token"},
        json={"reviewer": "main", "depth_m": 300, "drilled_on": "2022",
              "note": "العمق تقريبي: «حوالي 300 م» بحسب المبلغ."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["depth_m"] == 300
    assert body["drilled_on"] == "2022"
    assert body["reviewer"] == "main"
    assert body["status"] == "pending"


def test_amend_requires_the_admin_token(client):
    contribution_id = _create(client)
    response = client.patch(
        f"/api/v1/admin/wells/{contribution_id}",
        json={"reviewer": "main", "depth_m": 300},
    )
    assert response.status_code == 403


def test_amend_cannot_change_outcome_or_location(client):
    contribution_id = _create(client)
    client.patch(
        f"/api/v1/admin/wells/{contribution_id}",
        headers={"X-Admin-Token": "admin-token"},
        json={"reviewer": "main", "depth_m": 300},
    )
    with open(os.environ["NABAA_STAGING_FILE"], encoding="utf-8") as handle:
        stored = json.load(handle)["contributions"][0]
    assert stored["claimed_outcome"] == "dry"
    assert stored["lat"] == 15.924361
    assert stored["status"] == "pending"


def test_salinity_note_without_a_number(client):
    """ملوحة موجودة والقيمة غير معروفة: نص فقط، والقيمة تبقى null."""
    contribution_id = _create(client)
    response = client.patch(
        f"/api/v1/admin/wells/{contribution_id}",
        headers={"X-Admin-Token": "admin-token"},
        json={"reviewer": "main",
              "salinity_note": "ملوحة موجودة، القيمة غير معروفة",
              "salinity_tds_ec": None},
    )
    assert response.status_code == 200
    row = response.json()
    assert row["salinity_note"] == "ملوحة موجودة، القيمة غير معروفة"
    assert row["salinity_tds_ec"] is None

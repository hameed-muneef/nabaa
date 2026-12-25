"""إسناد الإحداثيات: قراءة من خريطة ليست قياس GPS، والخدمة ترفض ما ليس معروفًا."""

from __future__ import annotations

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
    with TestClient(app) as test_client:
        yield test_client


def test_coordinate_type_is_stored_and_read_back(client):
    response = client.post(
        "/api/v1/wells/contribute",
        json={
            "lat": 15.924361,
            "lon": 44.007408,
            "claimed_outcome": "dry",
            "coordinate_type": "read_from_map",
            "elevation_m": 2621.76,
            "source": "Fateh",
        },
    )
    assert response.status_code == 201
    record = client.get("/api/v1/wells/contribute").json() if False else None  # noqa: F841
    import json

    with open(os.environ["NABAA_STAGING_FILE"], encoding="utf-8") as handle:
        stored = json.load(handle)["contributions"][0]
    assert stored["coordinate_type"] == "read_from_map"
    assert stored["elevation_m"] == 2621.76
    assert stored["source"] == "Fateh"
    assert stored["status"] == "pending"


def test_unknown_coordinate_type_is_refused(client):
    response = client.post(
        "/api/v1/wells/contribute",
        json={"lat": 15.9, "lon": 44.0, "claimed_outcome": "dry", "coordinate_type": "guessed"},
    )
    assert response.status_code == 422


def test_depth_and_year_may_be_null(client):
    response = client.post(
        "/api/v1/wells/contribute",
        json={"lat": 15.9, "lon": 44.0, "claimed_outcome": "dry", "depth_m": None, "drilled_on": None},
    )
    assert response.status_code == 201

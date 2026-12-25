"""اختبارات سطح الـAPI بلا قاعدة بيانات وبلا شبكة: الحزم تُقرأ من مجلد مؤقت."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

PACKAGE = {"payload": {"regionId": "ye-test-01"}, "checksum": "0" * 64}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    body = json.dumps(PACKAGE, ensure_ascii=False).encode("utf-8")
    (tmp_path / "ye-test-01.nabaa.json").write_bytes(body)
    index = {
        "schemaVersion": 1,
        "packages": [
            {
                "regionId": "ye-test-01",
                "regionNameAr": "منطقة اختبار",
                "file": "ye-test-01.nabaa.json",
                "bytes": len(body),
                "checksum": "0" * 64,
                "system": "volcanic-highlands",
                "packageVersion": "test",
                "builtAt": "2026-12-25T00:00:00Z",
                "sample": False,
                "layers": [
                    {"key": "potential", "labelAr": "أولوية", "kind": "potential",
                     "source": "fixture", "sourceDate": "2026-12-25", "gaps": None},
                    {"key": "terrain-hazard", "labelAr": "حجب", "kind": "mask",
                     "source": "fixture", "sourceDate": "2026-12-25", "gaps": None},
                ],
            }
        ],
    }
    (tmp_path / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(settings, "package_dir", str(tmp_path), raising=False)
    with TestClient(app) as test_client:
        yield test_client


def test_health_reports_ok_without_database(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["packages"] == 1
    assert body["database"]["configured"] is False


def test_list_packages_exposes_source_and_date_per_layer(client):
    body = client.get("/api/v1/packages").json()
    assert body["count"] == 1
    entry = body["packages"][0]
    assert entry["regionId"] == "ye-test-01"
    assert all(layer["source"] and layer["sourceDate"] for layer in entry["layers"])


def test_get_package_returns_metadata_with_layer_sources(client):
    response = client.get("/api/v1/packages/ye-test-01")
    assert response.status_code == 200
    body = response.json()
    assert body["regionId"] == "ye-test-01"
    assert body["file"] == "ye-test-01.nabaa.json"
    assert {layer["key"] for layer in body["layers"]} == {"potential", "terrain-hazard"}


def test_unknown_package_is_404(client):
    assert client.get("/api/v1/packages/nope").status_code == 404
    assert client.get("/api/v1/packages/nope/download").status_code == 404


def test_download_serves_bytes_with_etag(client):
    response = client.get("/api/v1/packages/ye-test-01/download")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["etag"].startswith('"')
    assert json.loads(response.content)["payload"]["regionId"] == "ye-test-01"


def test_download_refuses_oversized_package(client, monkeypatch):
    monkeypatch.setattr(settings, "max_package_bytes", 10, raising=False)
    assert client.get("/api/v1/packages/ye-test-01/download").status_code == 413

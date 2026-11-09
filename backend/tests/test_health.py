import unittest
try:
    from fastapi.testclient import TestClient
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False
    TestClient = None  # type: ignore


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_root_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "RawihGrading API"
    assert "version" in data
    assert "status" in data
    assert "database" in data
    assert "timestamp" in data


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_api_v1_health_check(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "RawihGrading API"
    assert data["version"] == "1.0.0"

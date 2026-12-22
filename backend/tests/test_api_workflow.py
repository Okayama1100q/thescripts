from fastapi.testclient import TestClient
from app.main import app


def test_health_and_demo_status():
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["service"] == "scripts-api"

    demo_res = client.get("/api/v1/demo/status")
    assert demo_res.status_code == 200
    assert "demo_mode_enabled" in demo_res.json()


def test_auth_required_on_protected_routes():
    client = TestClient(app)
    assert client.get("/api/v1/teacher/dashboard").status_code == 401
    assert client.get("/api/v1/student/dashboard").status_code == 401
    assert client.get("/api/v1/results/student/00000000-0000-0000-0000-000000000001").status_code == 401

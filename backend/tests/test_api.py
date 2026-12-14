from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_chat_does_not_claim_unconfigured_integration_is_ready():
    response = client.post("/api/v1/chat", json={"message": "check my calendar"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "not_configured"
    assert "not been connected and verified" in body["message"]


def test_integrations_never_report_fake_connections():
    response = client.get("/api/v1/integrations")
    assert response.status_code == 200
    data = {item["provider"]: item["status"] for item in response.json()}
    assert data["gmail"] == "not_configured"
    assert data["whatsapp_personal"] == "not_available"


def test_memory_can_be_deleted():
    created = client.post("/api/v1/memories", json={"content": "Temporary test memory"})
    assert created.status_code == 200
    memory_id = created.json()["id"]

    deleted = client.delete(f"/api/v1/memories/{memory_id}")
    assert deleted.status_code == 204
    assert client.delete(f"/api/v1/memories/{memory_id}").status_code == 404

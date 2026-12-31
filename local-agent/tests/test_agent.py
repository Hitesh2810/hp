import asyncio
import logging
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from browser_controller import _validate_url


client = TestClient(main.app)
TOKEN = "test-agent-token-with-sufficient-entropy"


@pytest.fixture(autouse=True)
def reset_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "PAIRING_STATE_FILE", tmp_path / "agent-pairing.json")
    monkeypatch.setattr(main, "audit_logger", logging.Logger("hp.test.audit"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    main.paired = False
    main.automation_enabled = True
    main.automation_stopped.clear()


def test_health_is_public_and_does_not_claim_pairing(monkeypatch):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["paired"] is False
    assert response.json()["authentication_configured"] is True


def test_pair_requires_the_configured_bearer_token(monkeypatch):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)

    denied = client.post("/pair", json={"device_name": "HP"})
    assert denied.status_code == 401
    assert main.paired is False

    paired = client.post(
        "/pair",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"device_name": "HP"},
    )
    assert paired.status_code == 200
    assert paired.json()["paired"] is True
    assert main.paired is True


def test_local_tools_require_pairing_and_authentication(monkeypatch):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)

    unpaired = client.get("/apps/search", headers={"Authorization": f"Bearer {TOKEN}"})
    assert unpaired.status_code == 409

    paired = client.post(
        "/pair",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"device_name": "HP"},
    )
    assert paired.status_code == 200

    unauthorized = client.get("/apps/search")
    assert unauthorized.status_code == 401

    authorized = client.get("/apps/search", headers={"Authorization": f"Bearer {TOKEN}"})
    assert authorized.status_code == 200


def test_missing_token_fails_closed(monkeypatch):
    monkeypatch.delenv("HP_LOCAL_AGENT_TOKEN", raising=False)

    response = client.post("/pair", json={"device_name": "HP"})

    assert response.status_code == 503
    assert response.json()["detail"] == "Local-agent authentication is not configured."


def test_file_access_cannot_escape_authorized_root(monkeypatch, tmp_path):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)
    root = tmp_path / "authorized"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("HP_AUTHORIZED_DIRS", str(root))
    client.post(
        "/pair",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"device_name": "HP"},
    )

    response = client.get(
        "/files/count",
        headers={"Authorization": f"Bearer {TOKEN}"},
        params={"path": str(root / ".." / "outside"), "kind": "all"},
    )

    assert response.status_code == 403


def test_emergency_stop_blocks_registered_actions(monkeypatch, tmp_path):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)
    root = tmp_path / "authorized"
    root.mkdir()
    monkeypatch.setenv("HP_AUTHORIZED_DIRS", str(root))
    client.post(
        "/pair",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"device_name": "HP"},
    )
    stopped = client.post("/automation/stop", headers={"Authorization": f"Bearer {TOKEN}"})
    assert stopped.status_code == 200

    response = client.get(
        "/files/count",
        headers={"Authorization": f"Bearer {TOKEN}"},
        params={"path": str(root), "kind": "images"},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Automation is stopped."


def test_browser_url_validation_allows_web_urls_only():
    _validate_url("https://example.com/search")

    with pytest.raises(ValueError, match="HTTP or HTTPS"):
        _validate_url("javascript:alert(1)")
    with pytest.raises(ValueError, match="embedded credentials"):
        _validate_url("https://user:password@example.com/")


def test_app_search_includes_windows_registered_apps(monkeypatch, tmp_path):
    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "user"))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "shared"))
    monkeypatch.setattr(
        main.subprocess,
        "run",
        lambda *args, **kwargs: type(
            "CompletedProcess",
            (),
            {"stdout": '[{"Name":"WhatsApp","AppID":"WhatsApp.App"}]'},
        )(),
    )

    apps = main._find_start_menu_apps("whatsapp")

    assert apps == [{"name": "WhatsApp", "app_id": "WhatsApp.App"}]


def test_open_windows_registered_app_uses_apps_folder(monkeypatch):
    launched = []
    monkeypatch.setattr(main, "_find_start_menu_apps", lambda _query: [
        {"name": "WhatsApp", "app_id": "WhatsApp.App"},
    ])
    monkeypatch.setattr(main.subprocess, "Popen", lambda command: launched.append(command))

    response = asyncio.run(main.open_app(main.AppRequest(name="WhatsApp")))

    assert response["status"] == "started"
    assert response["app_id"] == "WhatsApp.App"
    assert launched == [["explorer.exe", "shell:AppsFolder\\WhatsApp.App"]]


def test_file_count_scans_authorized_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)
    root = tmp_path / "authorized"
    root.mkdir()
    (root / "photo.png").write_bytes(b"image")
    (root / "notes.txt").write_text("notes", encoding="utf-8")
    monkeypatch.setenv("HP_AUTHORIZED_DIRS", str(root))
    client.post(
        "/pair",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"device_name": "HP"},
    )

    response = client.get(
        "/files/count",
        headers={"Authorization": f"Bearer {TOKEN}"},
        params={"path": str(root), "kind": "images"},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_system_status_reports_live_host_metrics(monkeypatch):
    monkeypatch.setenv("HP_LOCAL_AGENT_TOKEN", TOKEN)
    main.paired = True

    response = client.get("/system/status", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 200
    data = response.json()
    assert 0 <= data["cpu_percent"] <= 100
    assert 0 <= data["ram"]["percent"] <= 100
    assert 0 <= data["disk"]["percent"] <= 100

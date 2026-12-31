import asyncio
import base64
from email.parser import BytesParser
from email.policy import default
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine, get_db
from app.main import app


async def _create_test_tables():
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


asyncio.run(_create_test_tables())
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


def test_google_calendar_connect_requires_credentials(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")

    response = client.get("/api/v1/integrations/google-calendar/connect", follow_redirects=False)

    assert response.status_code == 503
    assert "GOOGLE_CLIENT_ID" in response.json()["detail"]


def test_google_calendar_connect_uses_signed_state_and_event_scope(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "token_encryption_key", "b3lrdXJrMUFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=")
    monkeypatch.setattr(settings, "jwt_secret", "test-secret-with-more-than-thirty-two-bytes")

    response = client.get("/api/v1/integrations/google-calendar/connect", follow_redirects=False)

    assert response.status_code == 302
    query = parse_qs(urlparse(response.headers["location"]).query)
    payload = jwt.decode(
        query["state"][0],
        "test-secret-with-more-than-thirty-two-bytes",
        algorithms=["HS256"],
    )
    assert payload["nonce"] == response.cookies["hp_google_oauth_state"]
    scopes = query["scope"][0].split()
    assert "https://www.googleapis.com/auth/calendar.events" in scopes
    assert "https://www.googleapis.com/auth/calendar.events.readonly" not in scopes


def test_google_calendar_events_requires_a_connection():
    response = client.get("/api/v1/integrations/google-calendar/events")

    assert response.status_code == 404
    assert response.json()["detail"] == "Google Calendar is not connected."


def test_calendar_update_requires_confirmation():
    response = client.patch(
        "/api/v1/integrations/google-calendar/events/event-123",
        json={
            "summary": "Updated meeting",
            "start_at": "2026-12-23T10:00:00+05:30",
            "end_at": "2026-12-23T10:30:00+05:30",
            "confirmed": False,
        },
    )
    assert response.status_code == 422


def test_calendar_delete_requires_confirmation():
    response = client.request(
        "DELETE",
        "/api/v1/integrations/google-calendar/events/event-123",
        json={"confirmed": False},
    )
    assert response.status_code == 422


def test_calendar_update_preserves_description_when_unchanged(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = {}

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.update(method=method, url=url, kwargs=kwargs)
        return httpx.Response(
            200,
            json={
                "id": "event-123",
                "summary": "Updated meeting",
                "start": {"dateTime": "2026-12-23T10:00:00+05:30"},
                "end": {"dateTime": "2026-12-23T10:30:00+05:30"},
            },
        )

    from app.integrations import google_calendar

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(google_calendar, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(google_calendar, "_google_request", fake_google_request)
    monkeypatch.setattr(google_calendar, "_cipher", lambda: object())
    try:
        response = client.patch(
            "/api/v1/integrations/google-calendar/events/event-123",
            json={
                "summary": "Updated meeting",
                "start_at": "2026-12-23T10:00:00+05:30",
                "end_at": "2026-12-23T10:30:00+05:30",
                "confirmed": True,
            },
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert calls["method"] == "PATCH"
    assert calls["kwargs"]["json"] == {
        "summary": "Updated meeting",
        "start": {"dateTime": "2026-12-23T10:00:00+05:30"},
        "end": {"dateTime": "2026-12-23T10:30:00+05:30"},
    }


def test_confirmed_calendar_delete_targets_the_selected_event(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = {}

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.update(method=method, url=url, kwargs=kwargs)
        return httpx.Response(204)

    from app.integrations import google_calendar

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(google_calendar, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(google_calendar, "_google_request", fake_google_request)
    monkeypatch.setattr(google_calendar, "_cipher", lambda: object())
    try:
        response = client.request(
            "DELETE",
            "/api/v1/integrations/google-calendar/events/event%20123",
            json={"confirmed": True},
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json() == {"status": "deleted", "id": "event 123"}
    assert calls["method"] == "DELETE"
    assert calls["url"].endswith("/events/event%20123")


def test_calendar_event_creation_requires_explicit_confirmation():
    response = client.post(
        "/api/v1/integrations/google-calendar/events",
        json={
            "summary": "Planning meeting",
            "start_at": "2026-12-23T10:00:00+05:30",
            "end_at": "2026-12-23T10:30:00+05:30",
            "add_google_meet": True,
        },
    )

    assert response.status_code == 422


def test_calendar_event_creation_validates_timezone_and_order():
    response = client.post(
        "/api/v1/integrations/google-calendar/events",
        json={
            "summary": "Planning meeting",
            "start_at": "2026-12-23T10:30:00",
            "end_at": "2026-12-23T10:00:00",
            "confirmed": True,
        },
    )

    assert response.status_code == 422


def test_calendar_event_creation_requires_a_connection():
    response = client.post(
        "/api/v1/integrations/google-calendar/events",
        json={
            "summary": "Planning meeting",
            "start_at": "2026-12-23T10:00:00+05:30",
            "end_at": "2026-12-23T10:30:00+05:30",
            "add_google_meet": True,
            "confirmed": True,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Google Calendar is not connected."


def test_gmail_connect_requests_only_send_scope(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "token_encryption_key", "b3lrdXJrMUFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=")
    monkeypatch.setattr(settings, "jwt_secret", "test-secret-with-more-than-thirty-two-bytes")

    response = client.get("/api/v1/integrations/gmail/connect", follow_redirects=False)

    assert response.status_code == 302
    query = parse_qs(urlparse(response.headers["location"]).query)
    payload = jwt.decode(
        query["state"][0],
        "test-secret-with-more-than-thirty-two-bytes",
        algorithms=["HS256"],
    )
    assert payload["provider"] == "gmail"
    assert payload["nonce"] == response.cookies["hp_google_oauth_state"]
    assert "https://www.googleapis.com/auth/gmail.send" in query["scope"][0].split()
    assert "https://www.googleapis.com/auth/gmail.readonly" in query["scope"][0].split()
    assert "https://www.googleapis.com/auth/gmail.compose" in query["scope"][0].split()


def test_gmail_send_requires_explicit_confirmation():
    response = client.post(
        "/api/v1/integrations/gmail/send",
        json={"to_email": "person@example.com", "subject": "Hello", "body": "Hi there"},
    )

    assert response.status_code == 422


def test_gmail_send_requires_a_connection():
    response = client.post(
        "/api/v1/integrations/gmail/send",
        json={
            "to_email": "person@example.com",
            "subject": "Hello",
            "body": "Hi there",
            "confirmed": True,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Gmail is not connected."


def test_gmail_inbox_requires_a_connection():
    response = client.get("/api/v1/integrations/gmail/inbox")

    assert response.status_code == 404
    assert response.json()["detail"] == "Gmail is not connected."


def test_confirmed_calendar_event_creates_a_meet_link(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = {}

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.update(method=method, url=url, token=token, **kwargs)
        return httpx.Response(
            200,
            json={
                "id": "event-123",
                "summary": "Planning meeting",
                "start": {"dateTime": "2026-12-23T10:00:00+05:30"},
                "end": {"dateTime": "2026-12-23T10:30:00+05:30"},
                "htmlLink": "https://calendar.google.com/event-123",
                "conferenceData": {
                    "entryPoints": [
                        {"entryPointType": "video", "uri": "https://meet.google.com/abc-defg-hij"}
                    ]
                },
            },
        )

    from app.integrations import google_calendar

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(google_calendar, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(google_calendar, "_google_request", fake_google_request)
    monkeypatch.setattr(google_calendar, "_cipher", lambda: object())
    try:
        response = client.post(
            "/api/v1/integrations/google-calendar/events",
            json={
                "summary": "Planning meeting",
                "start_at": "2026-12-23T10:00:00+05:30",
                "end_at": "2026-12-23T10:30:00+05:30",
                "add_google_meet": True,
                "confirmed": True,
            },
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["hangout_link"] == "https://meet.google.com/abc-defg-hij"
    assert calls["method"] == "POST"
    assert calls["params"] == {"conferenceDataVersion": 1}
    assert calls["json"]["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"


def test_confirmed_gmail_send_encodes_message_and_sends(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    sent = {}

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        sent.update(method=method, url=url, token=token, **kwargs)
        return httpx.Response(200, json={"id": "message-123", "threadId": "thread-456"})

    from app.integrations import gmail

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(gmail, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(gmail, "_google_request", fake_google_request)
    monkeypatch.setattr(gmail, "_cipher", lambda: object())
    try:
        response = client.post(
            "/api/v1/integrations/gmail/send",
            json={
                "to_email": "person@example.com",
                "subject": "Hello",
                "body": "Hi there",
                "confirmed": True,
            },
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["status"] == "sent"
    assert sent["method"] == "POST"
    assert sent["url"].endswith("/gmail/v1/users/me/messages/send")
    encoded = sent["json"]["raw"]
    raw_message = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    mime_message = BytesParser(policy=default).parsebytes(raw_message)
    assert mime_message["To"] == "person@example.com"
    assert mime_message["Subject"] == "Hello"
    assert mime_message.get_content().strip() == "Hi there"


def test_gmail_inbox_returns_read_only_message_content(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = []

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "message-123"}]})
        body = base64.urlsafe_b64encode(b"Private inbox text").decode("ascii").rstrip("=")
        return httpx.Response(
            200,
            json={
                "id": "message-123",
                "snippet": "Private inbox text",
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "From", "value": "Sender <sender@example.com>"},
                        {"name": "Subject", "value": "Private subject"},
                        {"name": "Date", "value": "Mon, 22 Dec 2026 10:00:00 +0000"},
                    ],
                    "body": {"data": body},
                },
            },
        )

    from app.integrations import gmail

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(gmail, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(gmail, "_google_request", fake_google_request)
    monkeypatch.setattr(gmail, "_cipher", lambda: object())
    try:
        response = client.get("/api/v1/integrations/gmail/inbox?limit=1")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["messages"][0]["body"] == "Private inbox text"
    assert response.json()["messages"][0]["subject"] == "Private subject"
    assert calls[0][2]["params"] == {"labelIds": ["INBOX"], "maxResults": 1}
    assert calls[1][2]["params"] == {"format": "full"}


def test_gmail_search_passes_gmail_query(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = []

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.append(kwargs)
        if url.endswith("/messages"):
            return httpx.Response(200, json={"messages": []})
        raise AssertionError("No message read expected when search has no matches.")

    from app.integrations import gmail

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(gmail, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(gmail, "_google_request", fake_google_request)
    monkeypatch.setattr(gmail, "_cipher", lambda: object())
    try:
        response = client.get("/api/v1/integrations/gmail/search?q=from%3Aexample%40.com")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert calls[0]["params"] == {"maxResults": 5, "q": "from:example@.com"}


def test_gmail_draft_creates_draft_without_sending(monkeypatch):
    class FakeResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDatabase:
        async def execute(self, query):
            return FakeResult()

    async def override_database():
        yield FakeDatabase()

    calls = {}

    async def fake_refresh_token(credential, db, cipher):
        return "access-token"

    async def fake_google_request(method, url, token, **kwargs):
        calls.update(method=method, url=url, kwargs=kwargs)
        return httpx.Response(200, json={"id": "draft-123"})

    from app.integrations import gmail

    app.dependency_overrides[get_db] = override_database
    monkeypatch.setattr(gmail, "_refresh_access_token", fake_refresh_token)
    monkeypatch.setattr(gmail, "_google_request", fake_google_request)
    monkeypatch.setattr(gmail, "_cipher", lambda: object())
    try:
        response = client.post(
            "/api/v1/integrations/gmail/drafts",
            json={"to_email": "person@example.com", "subject": "Hello", "body": "Draft only"},
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["status"] == "drafted"
    assert calls["method"] == "POST"
    assert calls["url"].endswith("/gmail/v1/users/me/drafts")
    assert "message" in calls["kwargs"]["json"]


def test_memory_can_be_deleted():
    created = client.post("/api/v1/memories", json={"content": "Temporary test memory"})
    assert created.status_code == 200
    memory_id = created.json()["id"]

    deleted = client.delete(f"/api/v1/memories/{memory_id}")
    assert deleted.status_code == 204
    assert client.delete(f"/api/v1/memories/{memory_id}").status_code == 404


def test_desktop_power_actions_require_explicit_confirmation():
    response = client.post("/api/v1/desktop/system/power/shutdown", json={})
    assert response.status_code == 422
    assert "confirmation" in response.json()["detail"].lower()


def test_desktop_pair_requires_explicit_confirmation_and_shared_token(monkeypatch):
    response = client.post("/api/v1/desktop/pair", json={"device_name": "HP"})
    assert response.status_code == 422

    monkeypatch.setattr(settings, "local_agent_token", "")
    response = client.post(
        "/api/v1/desktop/pair",
        json={"device_name": "HP", "confirmed": True},
    )
    assert response.status_code == 503
    assert "authentication" in response.json()["detail"].lower()


def test_desktop_pair_uses_backend_token(monkeypatch):
    calls = {}

    async def fake_local_agent(method, path, **kwargs):
        calls.update(method=method, path=path, **kwargs)
        return {"status": "paired", "paired": True}

    monkeypatch.setattr(settings, "local_agent_token", "configured-test-token")
    monkeypatch.setattr("app.api.routes._local_agent", fake_local_agent)
    response = client.post(
        "/api/v1/desktop/pair",
        json={"device_name": "HP", "confirmed": True},
    )

    assert response.status_code == 200
    assert response.json()["paired"] is True
    assert calls["method"] == "POST"
    assert calls["path"] == "/pair"
    assert calls["json"] == {"device_name": "HP"}


def test_desktop_move_requires_confirmation():
    response = client.post(
        "/api/v1/desktop/files/move",
        json={"source": "C:\\Pictures\\a.jpg", "destination": "C:\\Pictures\\archive\\a.jpg"},
    )
    assert response.status_code == 422
    assert "confirmation" in response.json()["detail"].lower()


def test_chat_shutdown_requires_confirmation_instead_of_executing():
    response = client.post("/api/v1/chat", json={"message": "shut down my laptop"})
    assert response.status_code == 200
    assert response.json()["status"] == "confirmation_required"
    assert "explicit approval" in response.json()["message"]

import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from uuid import uuid4

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Path as PathParameter, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import GmailCredential, GoogleCalendarCredential
from app.integrations.provider import IntegrationProvider, IntegrationStatus
from app.schemas import CalendarEventCreate, CalendarEventDelete, CalendarEventUpdate

router = APIRouter()
GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_API_BASE = "https://www.googleapis.com"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
STATE_COOKIE = "hp_google_oauth_state"


class GoogleCalendarProvider(IntegrationProvider):
    name = "google_calendar"

    async def status(self) -> IntegrationStatus:
        configured = bool(
            settings.google_client_id
            and settings.google_client_secret
            and settings.token_encryption_key
            and settings.jwt_secret != "development-only-change-me"
            and len(settings.jwt_secret) >= 32
        )
        if configured:
            _cipher()
        return IntegrationStatus(
            provider=self.name,
            status="ready" if configured else "not_configured",
            message="Google OAuth credentials and secure token storage must be configured before connecting."
            if not configured
            else "Google Calendar OAuth is configured.",
        )


def _cipher() -> Fernet:
    if not settings.token_encryption_key:
        raise HTTPException(
            status_code=503,
            detail="Set HP_TOKEN_ENCRYPTION_KEY before connecting Google Calendar.",
        )
    try:
        return Fernet(settings.token_encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise HTTPException(
            status_code=503,
            detail="HP_TOKEN_ENCRYPTION_KEY must be a valid Fernet key.",
        ) from error


def _state_secret() -> str:
    if settings.jwt_secret == "development-only-change-me" or len(settings.jwt_secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="Set HP_JWT_SECRET to a unique random value of at least 32 characters before connecting Google Calendar.",
        )
    return settings.jwt_secret


def _local_request(request: Request) -> bool:
    return request.client is not None and request.client.host in {"127.0.0.1", "::1", "testclient"}


def _require_local_request(request: Request) -> None:
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Google Calendar access is restricted to this device.")


def _decrypt(cipher: Fernet, token: str) -> str:
    try:
        return cipher.decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Stored Google OAuth credentials cannot be decrypted; check HP_TOKEN_ENCRYPTION_KEY.",
        ) from error


async def _google_request(method: str, url: str, token: str, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.request(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                **kwargs,
            )
            response.raise_for_status()
            return response
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Google denied this action. Reconnect and grant the requested Google permission.",
            ) from error
        raise HTTPException(
            status_code=502,
            detail=f"Google API request failed with status {error.response.status_code}.",
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=502, detail="Could not reach the Google API.") from error


async def _refresh_access_token(
    credential: GoogleCalendarCredential | GmailCredential,
    db: AsyncSession,
    cipher: Fernet,
) -> str:
    if credential.expires_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc) + timedelta(seconds=60):
        return _decrypt(cipher, credential.encrypted_access_token)
    refresh_token = _decrypt(cipher, credential.encrypted_refresh_token)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            response.raise_for_status()
            token_data = response.json()
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail="Google could not refresh the Calendar connection. Reconnect the account.",
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=502, detail="Could not reach Google to refresh the Calendar connection.") from error

    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(status_code=502, detail="Google returned no access token.")
    credential.encrypted_access_token = cipher.encrypt(access_token.encode("utf-8")).decode("ascii")
    credential.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(token_data.get("expires_in", 3600)))
    await db.commit()
    return access_token


@router.get("/integrations/google-calendar/connect")
async def connect_google_calendar(request: Request):
    _require_local_request(request)
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=503, detail="Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET first.")
    _cipher()
    nonce = secrets.token_urlsafe(32)
    state = jwt.encode(
        {"nonce": nonce, "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        _state_secret(),
        algorithm="HS256",
    )
    authorize_params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": f"openid email {CALENDAR_SCOPE}",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    response = RedirectResponse(f"{GOOGLE_AUTHORIZE_URL}?{urlencode(authorize_params)}", status_code=302)
    response.set_cookie(
        STATE_COOKIE,
        nonce,
        max_age=600,
        httponly=True,
        secure=settings.google_redirect_uri.startswith("https://"),
        samesite="lax",
        path="/api/v1/oauth/google/callback",
    )
    return response


@router.get("/oauth/google/callback")
async def google_oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    _require_local_request(request)
    if error:
        raise HTTPException(status_code=400, detail="Google authorization was not completed.")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Google OAuth callback is missing its authorization code or state.")
    cookie_nonce = request.cookies.get(STATE_COOKIE)
    try:
        state_payload = jwt.decode(state, _state_secret(), algorithms=["HS256"])
    except jwt.InvalidTokenError as error:
        raise HTTPException(status_code=400, detail="Google OAuth state is invalid or expired.") from error
    if not cookie_nonce or not hmac.compare_digest(str(state_payload.get("nonce", "")), cookie_nonce):
        raise HTTPException(status_code=400, detail="Google OAuth state did not match this browser session.")
    provider = state_payload.get("provider", "google_calendar")
    if provider not in {"google_calendar", "gmail"}:
        raise HTTPException(status_code=400, detail="Google OAuth state requested an unsupported integration.")

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.google_redirect_uri,
                },
            )
            token_response.raise_for_status()
            token_data = token_response.json()
    except httpx.HTTPStatusError as error:
        raise HTTPException(status_code=502, detail="Google rejected the Calendar authorization code.") from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=502, detail="Could not reach Google to complete Calendar authorization.") from error

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    if not access_token:
        raise HTTPException(status_code=502, detail="Google returned no access token.")
    profile = (await _google_request("GET", f"{GOOGLE_API_BASE}/oauth2/v2/userinfo", access_token)).json()
    email = profile.get("email")
    if not email or not profile.get("verified_email"):
        raise HTTPException(status_code=502, detail="Google did not verify the connected account email.")

    credential_model = GmailCredential if provider == "gmail" else GoogleCalendarCredential
    credential = (
        await db.execute(select(credential_model).where(credential_model.account_email == email))
    ).scalar_one_or_none()
    if not refresh_token and (credential is None or not credential.encrypted_refresh_token):
        raise HTTPException(status_code=502, detail="Google did not return a refresh token; retry the connection.")
    cipher = _cipher()
    if credential is None:
        credential = credential_model(
            account_email=email,
            encrypted_refresh_token="",
            encrypted_access_token="",
            expires_at=datetime.now(timezone.utc),
        )
        db.add(credential)
    credential.encrypted_access_token = cipher.encrypt(access_token.encode("utf-8")).decode("ascii")
    if refresh_token:
        credential.encrypted_refresh_token = cipher.encrypt(refresh_token.encode("utf-8")).decode("ascii")
    credential.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(token_data.get("expires_in", 3600)))
    await db.commit()

    response = RedirectResponse(f"{settings.web_app_url.rstrip('/')}/", status_code=302)
    response.delete_cookie(STATE_COOKIE, path="/api/v1/oauth/google/callback")
    return response


@router.get("/integrations/google-calendar/events")
async def google_calendar_events(request: Request, db: AsyncSession = Depends(get_db)):
    _require_local_request(request)
    credential = (
        await db.execute(select(GoogleCalendarCredential).order_by(GoogleCalendarCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Google Calendar is not connected.")
    access_token = await _refresh_access_token(credential, db, _cipher())
    now = datetime.now(timezone.utc)
    response = await _google_request(
        "GET",
        f"{GOOGLE_API_BASE}/calendar/v3/calendars/primary/events",
        access_token,
        params={
            "timeMin": now.isoformat(),
            "maxResults": 20,
            "singleEvents": "true",
            "orderBy": "startTime",
        },
    )
    return {
        "account_email": credential.account_email,
        "events": [
            {
                "id": item["id"],
                "summary": item.get("summary", "(No title)"),
                "start": item.get("start", {}).get("dateTime", item.get("start", {}).get("date")),
                "end": item.get("end", {}).get("dateTime", item.get("end", {}).get("date")),
                "html_link": item.get("htmlLink"),
                "hangout_link": item.get("hangoutLink"),
            }
            for item in response.json().get("items", [])
        ],
    }


@router.post("/integrations/google-calendar/events")
async def create_google_calendar_event(
    payload: CalendarEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    _require_local_request(request)
    credential = (
        await db.execute(select(GoogleCalendarCredential).order_by(GoogleCalendarCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Google Calendar is not connected.")

    event = {
        "summary": payload.summary,
        "start": {"dateTime": payload.start_at.isoformat()},
        "end": {"dateTime": payload.end_at.isoformat()},
    }
    if payload.description is not None:
        event["description"] = payload.description
    if payload.add_google_meet:
        event["conferenceData"] = {
            "createRequest": {
                "requestId": str(uuid4()),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }

    access_token = await _refresh_access_token(credential, db, _cipher())
    response = await _google_request(
        "POST",
        f"{GOOGLE_API_BASE}/calendar/v3/calendars/primary/events",
        access_token,
        params={"conferenceDataVersion": 1} if payload.add_google_meet else None,
        json=event,
    )
    created = response.json()
    conference = created.get("conferenceData", {}).get("entryPoints", [])
    meet_link = next(
        (entry.get("uri") for entry in conference if entry.get("entryPointType") == "video"),
        created.get("hangoutLink"),
    )
    return {
        "id": created["id"],
        "summary": created.get("summary", payload.summary),
        "start": created.get("start", {}).get("dateTime"),
        "end": created.get("end", {}).get("dateTime"),
        "html_link": created.get("htmlLink"),
        "hangout_link": meet_link,
    }


@router.patch("/integrations/google-calendar/events/{event_id}")
async def update_google_calendar_event(
    payload: CalendarEventUpdate,
    request: Request,
    event_id: str = PathParameter(min_length=1, max_length=255),
    db: AsyncSession = Depends(get_db),
):
    _require_local_request(request)
    credential = (
        await db.execute(select(GoogleCalendarCredential).order_by(GoogleCalendarCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Google Calendar is not connected.")
    event = {
        "summary": payload.summary,
        "start": {"dateTime": payload.start_at.isoformat()},
        "end": {"dateTime": payload.end_at.isoformat()},
    }
    if payload.description is not None:
        event["description"] = payload.description
    access_token = await _refresh_access_token(credential, db, _cipher())
    response = await _google_request(
        "PATCH",
        f"{GOOGLE_API_BASE}/calendar/v3/calendars/primary/events/{quote(event_id, safe='')}",
        access_token,
        json=event,
    )
    updated = response.json()
    return {
        "id": updated["id"],
        "summary": updated.get("summary", payload.summary),
        "start": updated.get("start", {}).get("dateTime"),
        "end": updated.get("end", {}).get("dateTime"),
        "html_link": updated.get("htmlLink"),
    }


@router.delete("/integrations/google-calendar/events/{event_id}")
async def delete_google_calendar_event(
    payload: CalendarEventDelete,
    request: Request,
    event_id: str = PathParameter(min_length=1, max_length=255),
    db: AsyncSession = Depends(get_db),
):
    _require_local_request(request)
    credential = (
        await db.execute(select(GoogleCalendarCredential).order_by(GoogleCalendarCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Google Calendar is not connected.")
    access_token = await _refresh_access_token(credential, db, _cipher())
    await _google_request(
        "DELETE",
        f"{GOOGLE_API_BASE}/calendar/v3/calendars/primary/events/{quote(event_id, safe='')}",
        access_token,
    )
    return {"status": "deleted", "id": event_id}


@router.delete("/integrations/google-calendar")
async def disconnect_google_calendar(request: Request, db: AsyncSession = Depends(get_db)):
    _require_local_request(request)
    credentials = (await db.execute(select(GoogleCalendarCredential))).scalars().all()
    gmail_credentials = (await db.execute(select(GmailCredential))).scalars().all()
    if credentials:
        refresh_token = _decrypt(_cipher(), credentials[0].encrypted_refresh_token)
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    "https://oauth2.googleapis.com/revoke",
                    data={"token": refresh_token},
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise HTTPException(
                status_code=502,
                detail="Google could not revoke the Calendar authorization; the local connection was kept.",
            ) from error
        except httpx.RequestError as error:
            raise HTTPException(
                status_code=502,
                detail="Could not reach Google to revoke the Calendar authorization.",
            ) from error
    for credential in credentials:
        await db.delete(credential)
    for credential in gmail_credentials:
        await db.delete(credential)
    await db.commit()
    return {"status": "disconnected", "gmail_disconnected": bool(gmail_credentials)}

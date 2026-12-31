import base64
import re
import secrets
from asyncio import gather
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import SMTP
from html.parser import HTMLParser
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.integrations.google_calendar import (
    GOOGLE_API_BASE,
    GOOGLE_AUTHORIZE_URL,
    STATE_COOKIE,
    _cipher,
    _decrypt,
    _local_request,
    _refresh_access_token,
    _state_secret,
    _google_request,
)
from app.integrations.provider import IntegrationProvider, IntegrationStatus
from app.models import GmailCredential, GoogleCalendarCredential
from app.schemas import GmailDraftCreate, GmailSendRequest

router = APIRouter()
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_COMPOSE_SCOPE = "https://www.googleapis.com/auth/gmail.compose"


class GmailProvider(IntegrationProvider):
    name = "gmail"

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
            else "Gmail send access is configured.",
        )


@router.get("/integrations/gmail/connect")
async def connect_gmail(request: Request):
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Gmail access is restricted to this device.")
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=503, detail="Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET first.")
    _cipher()
    nonce = secrets.token_urlsafe(32)
    state = jwt.encode(
        {
            "nonce": nonce,
            "provider": "gmail",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        _state_secret(),
        algorithm="HS256",
    )
    authorize_params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": f"openid email {GMAIL_READ_SCOPE} {GMAIL_SEND_SCOPE} {GMAIL_COMPOSE_SCOPE}",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    response = RedirectResponse(
        f"{GOOGLE_AUTHORIZE_URL}?{urlencode(authorize_params)}",
        status_code=302,
    )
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


class _HtmlTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.ignored_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in {"script", "style"}:
            self.ignored_tag = tag
        elif tag in {"br", "p", "div", "li"}:
            self.text.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == self.ignored_tag:
            self.ignored_tag = None
        elif tag in {"p", "div", "li"}:
            self.text.append("\n")

    def handle_data(self, data: str) -> None:
        if self.ignored_tag is None:
            self.text.append(data)


def _decode_part(part: dict) -> str:
    data = part.get("body", {}).get("data")
    if not data:
        return ""
    try:
        decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
    except (ValueError, UnicodeEncodeError) as error:
        raise HTTPException(status_code=502, detail="Gmail returned an invalid message body.") from error
    if part.get("mimeType") == "text/html":
        parser = _HtmlTextParser()
        parser.feed(decoded)
        decoded = "".join(parser.text)
    return decoded


def _message_body(payload: dict) -> str:
    parts = [payload]
    plain_text = ""
    html_text = ""
    while parts:
        part = parts.pop()
        mime_type = part.get("mimeType")
        if mime_type in {"text/plain", "text/html"}:
            content = _decode_part(part)
            if mime_type == "text/plain" and content:
                plain_text = content
                break
            if mime_type == "text/html" and content:
                html_text = content
        parts.extend(part.get("parts", []))
    return re.sub(r"\n{3,}", "\n\n", plain_text or html_text).strip()[:2000]


async def _read_inbox_message(message_id: str, access_token: str) -> dict:
    response = await _google_request(
        "GET",
        f"{GOOGLE_API_BASE}/gmail/v1/users/me/messages/{message_id}",
        access_token,
        params={"format": "full"},
    )
    message = response.json()
    headers = {
        header.get("name", "").lower(): header.get("value", "")
        for header in message.get("payload", {}).get("headers", [])
    }
    attachments = []
    parts = list(message.get("payload", {}).get("parts", []))
    while parts:
        part = parts.pop()
        if part.get("filename") and part.get("body", {}).get("attachmentId"):
            attachments.append(
                {
                    "filename": part["filename"],
                    "mime_type": part.get("mimeType", "application/octet-stream"),
                    "attachment_id": part["body"]["attachmentId"],
                }
            )
        parts.extend(part.get("parts", []))
    return {
        "id": message.get("id"),
        "from": headers.get("from", "(Unknown sender)"),
        "subject": headers.get("subject", "(No subject)"),
        "date": headers.get("date"),
        "snippet": message.get("snippet", ""),
        "body": _message_body(message.get("payload", {})),
        "attachments": attachments,
    }


@router.get("/integrations/gmail/inbox")
async def read_gmail_inbox(
    request: Request,
    limit: int = Query(default=5, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
    query: str = Query(default="", max_length=500),
):
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Gmail access is restricted to this device.")
    credential = (
        await db.execute(select(GmailCredential).order_by(GmailCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Gmail is not connected.")

    access_token = await _refresh_access_token(credential, db, _cipher())
    params: dict[str, str | int | list[str]] = {"maxResults": limit}
    if query.strip():
        params["q"] = query.strip()
    else:
        params["labelIds"] = ["INBOX"]
    listing = await _google_request(
        "GET",
        f"{GOOGLE_API_BASE}/gmail/v1/users/me/messages",
        access_token,
        params=params,
    )
    message_ids = [item["id"] for item in listing.json().get("messages", []) if item.get("id")]
    messages = await gather(*(_read_inbox_message(message_id, access_token) for message_id in message_ids))
    return {"messages": messages}


@router.get("/integrations/gmail/search")
async def search_gmail(
    request: Request,
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=5, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
):
    return await read_gmail_inbox(request, limit, db, q)


@router.post("/integrations/gmail/drafts")
async def create_gmail_draft(
    payload: GmailDraftCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Gmail access is restricted to this device.")
    credential = (
        await db.execute(select(GmailCredential).order_by(GmailCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Gmail is not connected.")
    message = EmailMessage()
    if payload.to_email:
        message["To"] = payload.to_email
    message["Subject"] = payload.subject
    message.set_content(payload.body)
    raw_message = base64.urlsafe_b64encode(message.as_bytes(policy=SMTP)).decode("ascii").rstrip("=")
    access_token = await _refresh_access_token(credential, db, _cipher())
    response = await _google_request(
        "POST",
        f"{GOOGLE_API_BASE}/gmail/v1/users/me/drafts",
        access_token,
        json={"message": {"raw": raw_message}},
    )
    draft = response.json()
    return {"status": "drafted", "id": draft.get("id"), "to_email": payload.to_email, "subject": payload.subject}


@router.post("/integrations/gmail/send")
async def send_gmail(
    payload: GmailSendRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Gmail access is restricted to this device.")
    credential = (
        await db.execute(select(GmailCredential).order_by(GmailCredential.id).limit(1))
    ).scalar_one_or_none()
    if credential is None:
        raise HTTPException(status_code=404, detail="Gmail is not connected.")

    message = EmailMessage()
    message["To"] = payload.to_email
    message["Subject"] = payload.subject
    message.set_content(payload.body)
    raw_message = base64.urlsafe_b64encode(message.as_bytes(policy=SMTP)).decode("ascii").rstrip("=")

    access_token = await _refresh_access_token(credential, db, _cipher())
    response = await _google_request(
        "POST",
        f"{GOOGLE_API_BASE}/gmail/v1/users/me/messages/send",
        access_token,
        json={"raw": raw_message},
    )
    result = response.json()
    return {
        "status": "sent",
        "id": result.get("id"),
        "thread_id": result.get("threadId"),
        "to_email": payload.to_email,
        "subject": payload.subject,
    }


@router.delete("/integrations/gmail")
async def disconnect_gmail(request: Request, db: AsyncSession = Depends(get_db)):
    if not _local_request(request):
        raise HTTPException(status_code=403, detail="Gmail access is restricted to this device.")
    credentials = (await db.execute(select(GmailCredential))).scalars().all()
    calendar_credentials = (await db.execute(select(GoogleCalendarCredential))).scalars().all()
    if credentials:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    "https://oauth2.googleapis.com/revoke",
                    data={"token": _decrypt(_cipher(), credentials[0].encrypted_refresh_token)},
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise HTTPException(
                status_code=502,
                detail="Google could not revoke Gmail authorization; the local connection was kept.",
            ) from error
        except httpx.RequestError as error:
            raise HTTPException(
                status_code=502,
                detail="Could not reach Google to revoke Gmail authorization.",
            ) from error

    for credential in credentials:
        await db.delete(credential)
    for credential in calendar_credentials:
        await db.delete(credential)
    await db.commit()
    return {"status": "disconnected", "calendar_disconnected": bool(calendar_credentials)}

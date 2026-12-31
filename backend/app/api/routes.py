import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import AgentController
from app.database import get_db
from app.integrations.gmail import GmailProvider, router as gmail_router
from app.integrations.google_calendar import GoogleCalendarProvider, router as google_calendar_router
from app.models import GmailCredential, GoogleCalendarCredential, Memory, User
from app.schemas import (
    ChatRequest,
    ChatResponse,
    DesktopAppCloseRequest,
    DesktopAppRequest,
    DesktopBrowserFillRequest,
    DesktopBrowserDownloadRequest,
    DesktopBrowserNavigateRequest,
    DesktopBrowserOpenRequest,
    DesktopBrowserSearchRequest,
    DesktopBrowserSubmitRequest,
    DesktopBrowserTabRequest,
    DesktopConfirmRequest,
    DesktopFileCopyRequest,
    DesktopFileDeleteRequest,
    DesktopFolderRequest,
    DesktopFileMoveRequest,
    DesktopFileRenameRequest,
    DesktopFileRequest,
    DesktopMuteRequest,
    DesktopPairRequest,
    DesktopVolumeRequest,
    DesktopWindowActionRequest,
    MemoryCreate,
    MemoryOut,
)
from app.config import settings

router = APIRouter()
router.include_router(google_calendar_router)
router.include_router(gmail_router)
agent = AgentController()


async def _local_agent(method: str, path: str, *, public: bool = False, **kwargs):
    if not settings.local_agent_token and not public:
        raise HTTPException(status_code=503, detail="Local-agent authentication is not configured.")
    headers = kwargs.pop("headers", {})
    if settings.local_agent_token:
        headers["Authorization"] = f"Bearer {settings.local_agent_token}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.request(
                method,
                f"{settings.local_agent_url}{path}",
                headers=headers,
                **kwargs,
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"HP local agent is offline: {exc}") from exc
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", "Local agent request failed.")
        except ValueError:
            detail = "Local agent request failed."
        raise HTTPException(status_code=response.status_code, detail=detail)
    return response.json()


@router.get("/health")
async def health():
    return {"status": "ok", "service": "hp-api"}


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest):
    result = await agent.handle(payload.message)
    return ChatResponse(**result)


@router.get("/desktop/health")
async def desktop_health():
    return await _local_agent("GET", "/health", public=True)


@router.post("/desktop/pair")
async def desktop_pair(payload: DesktopPairRequest):
    return await _local_agent("POST", "/pair", json={"device_name": payload.device_name})


@router.post("/desktop/unpair")
async def desktop_unpair(payload: DesktopConfirmRequest):
    if not payload.confirmed:
        raise HTTPException(status_code=422, detail="Unpairing requires explicit confirmation.")
    return await _local_agent("POST", "/unpair")


@router.get("/desktop/audit")
async def desktop_audit(limit: int = Query(default=100, ge=1, le=500)):
    return await _local_agent("GET", "/audit", params={"limit": limit})


@router.get("/desktop/apps")
async def desktop_apps(query: str = ""):
    return await _local_agent("GET", "/apps/search", params={"query": query})


@router.get("/desktop/files/roots")
async def desktop_file_roots():
    return await _local_agent("GET", "/files/roots")


@router.get("/desktop/windows")
async def desktop_windows():
    return await _local_agent("GET", "/windows")


@router.get("/desktop/browser/tabs")
async def desktop_browser_tabs():
    return await _local_agent("GET", "/browser/tabs")


@router.post("/desktop/browser/open")
async def desktop_browser_open(payload: DesktopBrowserOpenRequest):
    return await _local_agent("POST", "/browser/open", json=payload.model_dump())


@router.post("/desktop/browser/search")
async def desktop_browser_search(payload: DesktopBrowserSearchRequest):
    return await _local_agent("POST", "/browser/search", json=payload.model_dump())


@router.post("/desktop/browser/navigate")
async def desktop_browser_navigate(payload: DesktopBrowserNavigateRequest):
    return await _local_agent("POST", "/browser/navigate", json=payload.model_dump())


@router.get("/desktop/browser/read")
async def desktop_browser_read(tab_id: str = Query(min_length=1, max_length=50)):
    return await _local_agent("GET", "/browser/read", params={"tab_id": tab_id})


@router.post("/desktop/browser/fill")
async def desktop_browser_fill(payload: DesktopBrowserFillRequest):
    return await _local_agent("POST", "/browser/fill", json=payload.model_dump())


@router.post("/desktop/browser/submit")
async def desktop_browser_submit(payload: DesktopBrowserSubmitRequest):
    return await _local_agent("POST", "/browser/submit", json=payload.model_dump())


@router.post("/desktop/browser/download")
async def desktop_browser_download(payload: DesktopBrowserDownloadRequest):
    return await _local_agent("POST", "/browser/download", json=payload.model_dump())


@router.delete("/desktop/browser/tabs/{tab_id}")
async def desktop_browser_close(tab_id: str):
    return await _local_agent("DELETE", f"/browser/tabs/{tab_id}")


@router.post("/desktop/windows/action")
async def desktop_window_action(payload: DesktopWindowActionRequest):
    return await _local_agent("POST", "/windows/action", json=payload.model_dump())


@router.post("/desktop/apps/open")
async def desktop_open_app(payload: DesktopAppRequest):
    return await _local_agent("POST", "/apps/open", json=payload.model_dump())


@router.post("/desktop/apps/close")
async def desktop_close_app(payload: DesktopAppCloseRequest):
    return await _local_agent("POST", "/apps/close", json=payload.model_dump())


@router.get("/desktop/system")
async def desktop_system_status():
    return await _local_agent("GET", "/system/status")


@router.post("/desktop/system/lock")
async def desktop_lock():
    return await _local_agent("POST", "/system/lock")


@router.post("/desktop/system/volume")
async def desktop_volume(payload: DesktopVolumeRequest):
    return await _local_agent("POST", "/system/volume", json=payload.model_dump())


@router.post("/desktop/system/mute")
async def desktop_mute(payload: DesktopMuteRequest):
    return await _local_agent("POST", "/system/mute", json=payload.model_dump())


@router.get("/desktop/system/network")
async def desktop_network_status():
    return await _local_agent("GET", "/system/network")


@router.post("/desktop/system/wifi")
async def desktop_wifi(payload: DesktopConfirmRequest, enabled: bool = Query(...)):
    if not payload.confirmed:
        raise HTTPException(status_code=422, detail="Changing Wi-Fi requires explicit confirmation.")
    return await _local_agent("POST", "/system/wifi", json={"enabled": enabled, **payload.model_dump()})


@router.post("/desktop/system/power/{action}")
async def desktop_power(action: str, payload: DesktopConfirmRequest):
    if action not in {"restart", "shutdown", "sleep"}:
        raise HTTPException(status_code=422, detail="Invalid power action.")
    if not payload.confirmed:
        raise HTTPException(status_code=422, detail="This power action requires explicit confirmation.")
    return await _local_agent("POST", f"/system/power/{action}", json=payload.model_dump())


@router.get("/desktop/files/count")
async def desktop_file_count(
    path: str = Query(min_length=1, max_length=4096),
    kind: str = Query(default="all", pattern="^(all|images|documents|videos|pdfs)$"),
):
    return await _local_agent("GET", "/files/count", params={"path": path, "kind": kind})


@router.get("/desktop/files/search")
async def desktop_file_search(
    path: str = Query(min_length=1, max_length=4096),
    query: str = Query(default="", max_length=255),
    extension: str = Query(default="", max_length=20),
    limit: int = Query(default=100, ge=1, le=500),
    modified_after: str | None = None,
    sort: str = Query(default="name", pattern="^(name|modified_desc)$"),
    content_query: str = Query(default="", max_length=200),
):
    return await _local_agent(
        "GET",
        "/files/search",
        params={
            "path": path,
            "query": query,
            "extension": extension,
            "limit": limit,
            **({"modified_after": modified_after} if modified_after else {}),
            "sort": sort,
            "content_query": content_query,
        },
    )


@router.get("/desktop/files/duplicates")
async def desktop_file_duplicates(path: str):
    return await _local_agent("GET", "/files/duplicates", params={"path": path})


@router.post("/desktop/files/folder")
async def desktop_create_folder(payload: DesktopFolderRequest):
    return await _local_agent("POST", "/files/folder", json=payload.model_dump())


@router.post("/desktop/files/open")
async def desktop_open_file(payload: DesktopFileRequest):
    return await _local_agent("POST", "/files/open", json=payload.model_dump())


@router.get("/desktop/files/read")
async def desktop_read_file(path: str = Query(min_length=1, max_length=4096)):
    return await _local_agent("GET", "/files/read", params={"path": path})


@router.post("/desktop/files/move")
async def desktop_move_file(payload: DesktopFileMoveRequest):
    if not payload.confirmed:
        raise HTTPException(status_code=422, detail="Moving a file requires confirmation.")
    return await _local_agent(
        "POST",
        "/files/move",
        json=payload.model_dump(),
    )


@router.post("/desktop/files/rename")
async def desktop_rename_file(payload: DesktopFileRenameRequest):
    return await _local_agent(
        "POST",
        "/files/rename",
        json=payload.model_dump(),
    )


@router.post("/desktop/files/copy")
async def desktop_copy_file(payload: DesktopFileCopyRequest):
    return await _local_agent("POST", "/files/copy", json=payload.model_dump())


@router.post("/desktop/files/delete")
async def desktop_delete_file(payload: DesktopFileDeleteRequest):
    return await _local_agent("POST", "/files/delete", json=payload.model_dump())


@router.post("/desktop/automation/stop")
async def desktop_stop_automation():
    return await _local_agent("POST", "/automation/stop")


@router.post("/desktop/automation/start")
async def desktop_start_automation():
    return await _local_agent("POST", "/automation/start")


@router.get("/dashboard")
async def dashboard():
    return {
        "events": [],
        "recent_activity": [],
        "notifications": [],
        "tasks": [],
        "system_status": {"backend": "online", "local_agent": "not_paired"},
    }


@router.get("/integrations")
async def integrations(db: AsyncSession = Depends(get_db)):
    gmail_connected = (await db.execute(select(GmailCredential.id).limit(1))).scalar_one_or_none() is not None
    calendar_connected = (
        await db.execute(select(GoogleCalendarCredential.id).limit(1))
    ).scalar_one_or_none() is not None
    gmail_status = await GmailProvider().status()
    calendar_status = await GoogleCalendarProvider().status()
    return [
        {
            "provider": "gmail",
            "status": "connected" if gmail_connected else gmail_status.status,
            "permission": "configured" if gmail_connected else "none",
            "last_synced": None,
        },
        {
            "provider": "google_calendar",
            "status": "connected" if calendar_connected else calendar_status.status,
            "permission": "configured" if calendar_connected else "none",
            "last_synced": None,
        },
        {"provider": "whatsapp_personal", "status": "not_available", "permission": "none", "last_synced": None},
        {"provider": "whatsapp_business", "status": "not_configured", "permission": "none", "last_synced": None},
        {"provider": "vscode", "status": "not_paired", "permission": "none", "last_synced": None},
        {"provider": "local_files", "status": "not_paired", "permission": "none", "last_synced": None},
        {"provider": "computer_access", "status": "not_paired", "permission": "none", "last_synced": None},
    ]


@router.get("/memories", response_model=list[MemoryOut])
async def memories(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Memory).order_by(Memory.created_at.desc()))
    return list(result.scalars())


@router.post("/memories", response_model=MemoryOut)
async def create_memory(payload: MemoryCreate, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).limit(1))).scalar_one_or_none()
    if user is None:
        user = User(email="local@hp.local", display_name="Local User")
        db.add(user)
        await db.flush()
    memory = Memory(
        user_id=user.id,
        content=payload.content,
        category=payload.category,
    )
    db.add(memory)
    await db.commit()
    await db.refresh(memory)
    return memory


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: int, db: AsyncSession = Depends(get_db)):
    memory = await db.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    await db.delete(memory)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


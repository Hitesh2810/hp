from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import AgentController
from app.database import get_db
from app.integrations.gmail import GmailProvider, router as gmail_router
from app.integrations.google_calendar import GoogleCalendarProvider, router as google_calendar_router
from app.models import GmailCredential, GoogleCalendarCredential, Memory, User
from app.schemas import ChatRequest, ChatResponse, MemoryCreate, MemoryOut

router = APIRouter()
router.include_router(google_calendar_router)
router.include_router(gmail_router)
agent = AgentController()


@router.get("/health")
async def health():
    return {"status": "ok", "service": "hp-api"}


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest):
    result = await agent.handle(payload.message)
    return ChatResponse(**result)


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


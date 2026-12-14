from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: int | None = None


class ChatResponse(BaseModel):
    status: Literal["answered", "confirmation_required", "not_configured"]
    message: str
    conversation_id: int | None = None
    tool_calls: list[str] = Field(default_factory=list)


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    category: str = "preference"


class MemoryOut(BaseModel):
    id: int
    content: str
    category: str
    enabled: bool
    created_at: datetime


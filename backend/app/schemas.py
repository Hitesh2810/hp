from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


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


class CalendarEventCreate(BaseModel):
    summary: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    start_at: datetime
    end_at: datetime
    add_google_meet: bool = False
    confirmed: Literal[True]

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_event_times(self):
        if self.start_at.tzinfo is None or self.start_at.utcoffset() is None:
            raise ValueError("start_at must include a timezone.")
        if self.end_at.tzinfo is None or self.end_at.utcoffset() is None:
            raise ValueError("end_at must include a timezone.")
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at.")
        return self


class GmailSendRequest(BaseModel):
    to_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1, max_length=20000)
    confirmed: Literal[True]

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        value = value.strip()
        if not value or "\r" in value or "\n" in value:
            raise ValueError("subject must be a non-empty single line.")
        return value

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("body must not be empty.")
        return value


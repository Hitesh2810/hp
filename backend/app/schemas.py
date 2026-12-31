from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: int | None = None


class DesktopPairRequest(BaseModel):
    device_name: str = Field(min_length=1, max_length=100)
    confirmed: Literal[True]


class DesktopAppRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    path: str | None = Field(default=None, min_length=1, max_length=4096)


class DesktopAppSearchQuery(BaseModel):
    query: str = Field(default="", max_length=200)


class DesktopAppCloseRequest(DesktopAppRequest):
    confirmed: bool = False


class DesktopVolumeRequest(BaseModel):
    value: int = Field(ge=0, le=100)


class DesktopMuteRequest(BaseModel):
    muted: bool


class DesktopEmptyRequest(BaseModel):
    pass


class DesktopWindowActionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    action: Literal["switch", "minimize", "maximize", "restore"]


class DesktopBrowserOpenRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class DesktopBrowserSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    browser: Literal["chrome", "msedge"] = "msedge"


class DesktopFileCountQuery(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    kind: Literal["all", "images", "documents", "videos", "pdfs"] = "all"


class DesktopFileSearchQuery(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    query: str = Field(default="", max_length=255)
    extension: str = Field(default="", max_length=20)
    limit: int = Field(default=100, ge=1, le=500)
    sort: Literal["name", "modified_desc"] = "name"
    content_query: str = Field(default="", max_length=200)


class DesktopBrowserNavigateRequest(DesktopBrowserOpenRequest):
    tab_id: str = Field(min_length=1, max_length=50)


class DesktopBrowserTabRequest(BaseModel):
    tab_id: str = Field(min_length=1, max_length=50)


class DesktopBrowserFillRequest(DesktopBrowserTabRequest):
    fields: dict[str, str] = Field(min_length=1, max_length=25)


class DesktopBrowserSubmitRequest(DesktopBrowserTabRequest):
    button_name: str = Field(min_length=1, max_length=120)
    confirmed: Literal[True]


class DesktopBrowserDownloadRequest(DesktopBrowserOpenRequest):
    confirmed: Literal[True]


class DesktopFolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class DesktopConfirmRequest(BaseModel):
    confirmed: bool = False


class DesktopFileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class DesktopFileMoveRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    destination: str = Field(min_length=1, max_length=4096)
    confirmed: bool = False


class DesktopFileRenameRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    name: str = Field(min_length=1, max_length=255)
    confirmed: Literal[True]


class DesktopFileDeleteRequest(DesktopFileRequest):
    confirmed: Literal[True]


class DesktopFileCopyRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    destination: str = Field(min_length=1, max_length=4096)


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
        value = value.strip()
        if not value:
            raise ValueError("summary must not be blank.")
        return value

    @model_validator(mode="after")
    def validate_event_times(self):
        if self.start_at.tzinfo is None or self.start_at.utcoffset() is None:
            raise ValueError("start_at must include a timezone.")
        if self.end_at.tzinfo is None or self.end_at.utcoffset() is None:
            raise ValueError("end_at must include a timezone.")
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at.")
        return self


class CalendarEventUpdate(BaseModel):
    summary: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    start_at: datetime
    end_at: datetime
    confirmed: Literal[True]

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("summary must not be blank.")
        return value

    @model_validator(mode="after")
    def validate_event_times(self):
        if self.start_at.tzinfo is None or self.start_at.utcoffset() is None:
            raise ValueError("start_at must include a timezone.")
        if self.end_at.tzinfo is None or self.end_at.utcoffset() is None:
            raise ValueError("end_at must include a timezone.")
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at.")
        return self


class CalendarEventDelete(BaseModel):
    confirmed: Literal[True]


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


class GmailDraftCreate(BaseModel):
    to_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1, max_length=20000)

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


from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    provider: str | None
    model: str | None
    simulated: bool
    latency_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SendIn(BaseModel):
    text: str = Field(min_length=1)


class SendOut(BaseModel):
    user: MessageOut
    assistant: MessageOut


class ProviderIn(BaseModel):
    provider: str


class StatusOut(BaseModel):
    version: str
    provider: str
    model: str
    provider_ok: bool
    provider_detail: str
    simulated: bool
    available_providers: list[str]
    requests_this_month: int
    monthly_request_limit: int
    device: str


class AuditOut(BaseModel):
    id: str
    ts: datetime
    kind: str
    outcome: str
    detail: dict[str, Any] | None

    model_config = {"from_attributes": True}


class VoiceStateIn(BaseModel):
    state: str = Field(max_length=32)
    detail: str = Field(default="", max_length=300)


class VoiceStateOut(BaseModel):
    state: str
    detail: str
    updated_at: datetime | None
    online: bool
    muted: bool


class VoiceControl(BaseModel):
    muted: bool


class MemoryOut(BaseModel):
    id: str
    kind: str
    subject: str
    content: str
    source: str
    status: str
    conversation_id: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    kind: str = "fact"
    subject: str = Field(default="", max_length=100)


class MemoryPatch(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    kind: str | None = None
    subject: str | None = Field(default=None, max_length=100)
    status: str | None = None


class ToolOut(BaseModel):
    name: str
    description: str
    risk: str
    enabled: bool
    confirm: bool
    confirm_configurable: bool
    mac_only: bool
    timeout_s: float
    parameters: dict[str, Any]


class ToolPolicyIn(BaseModel):
    enabled: bool | None = None
    confirm: bool | None = None


class ActionOut(BaseModel):
    id: str
    conversation_id: str | None
    tool: str
    args: dict[str, Any]
    risk: str
    status: str
    result: dict[str, Any] | None
    error: str | None
    duration_ms: int | None
    created_at: datetime
    finished_at: datetime | None

    model_config = {"from_attributes": True}

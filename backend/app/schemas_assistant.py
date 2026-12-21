from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatIn(BaseModel):
    profile_id: str
    message: str = Field(min_length=1, max_length=1000)
    language: Literal["en", "hi", "mr"] | None = None
    conversation_id: str | None = None
    prescription_id: str | None = None
    simple_language: bool = False


class SourceOut(BaseModel):
    medicine_id: str
    name: str
    references: list[str]
    data_status: str


class ChatOut(BaseModel):
    conversation_id: str
    answer: str
    kind: str
    language: str
    emergency: bool
    sources: list[SourceOut]
    disclaimer: str


class MessageOut(BaseModel):
    role: str
    text: str
    kind: str | None = None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: str
    profile_id: str
    title: str
    message_count: int
    updated_at: datetime


class ConversationOut(ConversationSummary):
    messages: list[MessageOut]

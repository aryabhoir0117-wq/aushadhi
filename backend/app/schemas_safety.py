import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


# ---------- interaction checker ----------
class CheckIn(BaseModel):
    profile_id: str
    cabinet_ids: list[str] | None = Field(default=None, max_length=30)
    medicine_ids: list[str] = Field(default_factory=list, max_length=20)
    language: Literal["en", "hi", "mr"] | None = None


class CheckedItem(BaseModel):
    label: str
    source: str
    cabinet_id: str | None = None
    medicine_id: str | None = None
    ingredients: list[str] = []
    strengths: list[str] = []
    form: str | None = None
    checked: bool


class DuplicateOut(BaseModel):
    kind: str
    ingredient: str | None = None
    items: list[str]
    message: str
    sources: list[str] = []


class InteractionOut(BaseModel):
    medicines: list[str]
    labels: list[str]
    severity: str
    summary: str
    why_it_matters: str
    what_to_do: str
    sources: list[str]
    data_status: str


class CheckOut(BaseModel):
    result: str
    message: str
    items: list[CheckedItem]
    duplicates: list[DuplicateOut]
    interactions: list[InteractionOut]
    not_checked: list[str]
    pairs_checked: int
    coverage_note: str
    disclaimer: str


# ---------- expiry and stock ----------
class StockIn(BaseModel):
    quantity: int = Field(ge=0, le=100000)
    unit: str = Field(default="units", max_length=20)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=100000)
    batch_number: str | None = Field(default=None, max_length=60)


class AdjustIn(BaseModel):
    delta: int = Field(ge=-100000, le=100000)
    reason: Literal["purchase", "used", "discarded", "correction"]
    note: str | None = Field(default=None, max_length=200)
    event_date: dt.date | None = None


class StockOut(BaseModel):
    cabinet_id: str
    profile_id: str
    name: str
    strength: str | None = None
    status: str
    quantity: int | None = None
    unit: str = "units"
    low_stock_threshold: int | None = None
    batch_number: str | None = None
    stock_status: str
    expiry_date: dt.date | None = None
    expiry_status: str
    days_to_expiry: int | None = None


class AlertOut(BaseModel):
    type: str
    cabinet_id: str
    medicine_name: str
    message: str
    expiry_date: dt.date | None = None
    days_to_expiry: int | None = None
    quantity: int | None = None


class EventOut(BaseModel):
    id: str
    cabinet_id: str
    delta: int
    reason: str
    note: str | None = None
    quantity_after: int
    event_date: dt.date
    created_at: dt.datetime


class DisposalOut(BaseModel):
    title: str
    points: list[str]
    source_status: str


# ---------- prescription history ----------
class RxMed(BaseModel):
    name: str
    strength: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None


class RxSummary(BaseModel):
    id: str
    profile_id: str
    original_name: str
    status: str
    archived: bool = False
    prescription_date: str | None = None
    doctor_name: str | None = None
    created_at: dt.datetime
    medicine_names: list[str]
    medicine_count: int


class FieldChange(BaseModel):
    field: str
    old: str | None = None
    new: str | None = None


class ChangedMed(BaseModel):
    name: str
    changes: list[FieldChange]


class CompareOut(BaseModel):
    older: RxSummary
    newer: RxSummary
    added: list[RxMed]
    removed: list[RxMed]
    changed: list[ChangedMed]
    unchanged: list[RxMed]
    note: str

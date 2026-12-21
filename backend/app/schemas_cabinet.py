import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
CabinetStatus = Literal["active", "completed", "archived"]
CabinetSource = Literal["manual", "prescription", "scan"]


def check_time(value: str) -> str:
    if not TIME_RE.match(value):
        raise ValueError("Time must be HH:MM in 24-hour format")
    return value


class CabinetIn(BaseModel):
    profile_id: str
    name: str = Field(min_length=1, max_length=120)
    medicine_id: str | None = None
    strength: str | None = Field(default=None, max_length=60)
    form: str | None = Field(default=None, max_length=40)
    dosage_instructions: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=500)
    expiry_date: dt.date | None = None


class FromPrescriptionIn(BaseModel):
    prescription_id: str
    prescription_medicine_ids: list[str] | None = None


class FromScanIn(BaseModel):
    scan_id: str


class CabinetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    strength: str | None = Field(default=None, max_length=60)
    form: str | None = Field(default=None, max_length=40)
    dosage_instructions: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=500)
    expiry_date: dt.date | None = None
    status: CabinetStatus | None = None
    favourite: bool | None = None


class CabinetOut(BaseModel):
    id: str
    profile_id: str
    name: str
    medicine_id: str | None = None
    source: str
    strength: str | None = None
    form: str | None = None
    dosage_instructions: str | None = None
    notes: str | None = None
    expiry_date: dt.date | None = None
    status: str
    favourite: bool = False
    prescription_id: str | None = None
    created_at: dt.datetime


class ScheduleIn(BaseModel):
    cabinet_id: str
    times: list[str] = Field(min_length=1, max_length=8)
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    duration_days: int | None = Field(default=None, ge=1, le=365)
    timezone: str = "Asia/Kolkata"
    confirmed: bool

    @field_validator("times")
    @classmethod
    def valid_times(cls, v):
        for t in v:
            check_time(t)
        return sorted(set(v))

    @field_validator("confirmed")
    @classmethod
    def must_confirm(cls, v):
        if not v:
            raise ValueError("Please confirm the times match your prescription or the medicine label")
        return v

    @model_validator(mode="after")
    def one_end(self):
        if self.end_date and self.duration_days:
            raise ValueError("Send either end_date or duration_days, not both")
        return self


class ScheduleUpdate(BaseModel):
    times: list[str] | None = Field(default=None, min_length=1, max_length=8)
    end_date: dt.date | None = None
    active: bool | None = None
    confirmed: bool = False

    @field_validator("times")
    @classmethod
    def valid_times(cls, v):
        if v is None:
            return v
        for t in v:
            check_time(t)
        return sorted(set(v))


class ScheduleOut(BaseModel):
    id: str
    profile_id: str
    cabinet_id: str
    medicine_name: str
    times: list[str]
    start_date: dt.date
    end_date: dt.date | None = None
    timezone: str
    instructions_text: str | None = None
    active: bool


class DoseOut(BaseModel):
    schedule_id: str
    cabinet_id: str
    medicine_name: str
    strength: str | None = None
    date: dt.date
    time: str
    scheduled_at: dt.datetime
    status: str
    logged_at: dt.datetime | None = None
    note: str | None = None
    instructions_text: str | None = None


class LogIn(BaseModel):
    date: dt.date
    time: str
    status: Literal["taken", "skipped"]
    note: str | None = Field(default=None, max_length=200)

    @field_validator("time")
    @classmethod
    def valid_time(cls, v):
        return check_time(v)


class LogOut(BaseModel):
    id: str
    schedule_id: str
    date: dt.date
    time: str
    status: str
    note: str | None = None
    logged_at: dt.datetime


class AdherenceDay(BaseModel):
    date: dt.date
    taken: int
    skipped: int
    missed: int


class AdherenceOut(BaseModel):
    profile_id: str
    days: int
    from_date: dt.date
    to_date: dt.date
    due: int
    taken: int
    skipped: int
    missed: int
    adherence_percent: float | None = None
    by_day: list[AdherenceDay]
    note: str = "Descriptive summary of recorded doses only. It is not a clinical assessment."

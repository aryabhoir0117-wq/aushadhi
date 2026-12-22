import datetime as dt

from pydantic import BaseModel


class AdherenceBlock(BaseModel):
    due: int
    taken: int
    skipped: int
    missed: int
    adherence_percent: float | None = None


class DayRow(BaseModel):
    date: dt.date
    taken: int
    skipped: int
    missed: int


class MedicineRow(BaseModel):
    cabinet_id: str
    name: str
    due: int
    taken: int
    skipped: int
    missed: int
    adherence_percent: float | None = None
    schedule_active: bool


class InventoryRow(BaseModel):
    cabinet_id: str
    name: str
    kind: str
    expiry_date: dt.date | None = None
    quantity: int | None = None
    unit: str = "units"


class RxRow(BaseModel):
    id: str
    created_at: dt.datetime
    status: str
    medicine_count: int
    prescription_date: str | None = None


class MedicineCounts(BaseModel):
    active: int
    completed: int
    archived: int


class ReportOut(BaseModel):
    profile_id: str
    profile_name: str
    period: str
    from_date: dt.date
    to_date: dt.date
    generated_at: dt.datetime
    adherence: AdherenceBlock
    by_day: list[DayRow]
    by_medicine: list[MedicineRow]
    medicines: MedicineCounts
    inventory: list[InventoryRow]
    prescriptions: list[RxRow]
    notes: list[str]


class FamilyRow(BaseModel):
    profile_id: str
    name: str
    relation: str
    due: int
    taken: int
    skipped: int
    missed: int
    adherence_percent: float | None = None


class FamilyReportOut(BaseModel):
    period: str
    from_date: dt.date
    to_date: dt.date
    profiles: list[FamilyRow]
    note: str

from datetime import datetime

from pydantic import BaseModel


class IngredientOut(BaseModel):
    name: str
    strength: str | None = None


class MedicineSummary(BaseModel):
    id: str
    generic_name: str
    brands: list[str]
    category: str
    form: list[str]
    strengths_available: list[str]


class MedicineDetail(MedicineSummary):
    also_known_as: list[str] = []
    ingredients: list[IngredientOut]
    uses: list[str]
    how_it_works: str
    common_side_effects: list[str]
    serious_warnings: list[str]
    precautions: list[str]
    storage: str
    sources: list[str]
    data_status: str
    is_favourite: bool = False


class LabelOut(BaseModel):
    brand_name: str | None = None
    generic_names: list[str] = []
    strength: str | None = None
    form: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    expiry: str | None = None
    legible: bool = True
    confidence: float = 0.0


class CandidateOut(BaseModel):
    medicine: MedicineSummary
    score: float
    matched_on: list[str]


class ScanOut(BaseModel):
    id: str
    profile_id: str
    status: str
    message: str
    label: LabelOut | None = None
    barcode: str | None = None
    candidates: list[CandidateOut]
    confirmed_medicine_id: str | None = None
    created_at: datetime


class ConfirmIn(BaseModel):
    medicine_id: str

from pydantic import BaseModel, EmailStr, Field, field_validator
from datetime import date, datetime
from typing import Literal

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    consent: bool

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Consent is required to process medical records")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: str
    name: str
    email: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
Relation = Literal["self", "spouse", "parent", "child", "sibling", "grandparent", "other"]


class ProfileOut(BaseModel):
    id: str
    name: str
    email: str
    language: str = "en"
    large_text: bool = False


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    language: Literal["en", "hi", "mr"] | None = None
    large_text: bool | None = None


class FamilyIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    relation: Relation = "other"
    date_of_birth: date | None = None


class FamilyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    relation: Relation | None = None
    date_of_birth: date | None = None


class FamilyOut(BaseModel):
    id: str
    name: str
    relation: str
    date_of_birth: date | None = None
    is_self: bool
class MedicineItem(BaseModel):
    id: str
    name: str
    strength: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None
    confidence: float | None = None
    legible: bool = True
    needs_review: bool = False
    verified: bool = False


class PrescriptionOut(BaseModel):
    id: str
    profile_id: str
    original_name: str
    status: str
    prescription_date: str | None = None
    doctor_name: str | None = None
    notes: str | None = None
    medicines: list[MedicineItem]
    created_at: datetime


class MedicineEdit(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    strength: str | None = Field(default=None, max_length=60)
    dosage: str | None = Field(default=None, max_length=60)
    frequency: str | None = Field(default=None, max_length=80)
    duration: str | None = Field(default=None, max_length=60)
    instructions: str | None = Field(default=None, max_length=300)


class VerifyIn(BaseModel):
    prescription_date: str | None = Field(default=None, max_length=40)
    doctor_name: str | None = Field(default=None, max_length=100)
    medicines: list[MedicineEdit] = Field(max_length=50)

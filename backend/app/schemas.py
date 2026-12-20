from pydantic import BaseModel, EmailStr, Field, field_validator
from datetime import date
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
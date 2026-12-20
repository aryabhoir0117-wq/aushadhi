from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.deps import get_current_user
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def to_user_out(user: dict) -> UserOut:
    return UserOut(id=str(user["_id"]), name=user["name"], email=user["email"])


@router.post("/register", response_model=TokenOut, status_code=201)
async def register(data: RegisterIn):
    now = datetime.now(timezone.utc)
    user = {
        "name": data.name.strip(),
        "email": data.email.lower(),
        "password_hash": hash_password(data.password),
        "email_verified": False,
        "consent_given_at": now,
        "created_at": now,
    }
    try:
        result = await get_db().users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user["_id"] = result.inserted_id
    return TokenOut(
        access_token=create_access_token(str(result.inserted_id)),
        user=to_user_out(user),
    )


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn):
    user = await get_db().users.find_one({"email": data.email.lower()})
    if user is None or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    return TokenOut(
        access_token=create_access_token(str(user["_id"])),
        user=to_user_out(user),
    )


@router.get("/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    return to_user_out(user)
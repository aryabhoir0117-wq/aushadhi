from fastapi import APIRouter, Depends

from app.db import get_db
from app.deps import get_current_user
from app.schemas import ProfileOut, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


def to_profile(user: dict) -> ProfileOut:
    return ProfileOut(
        id=str(user["_id"]),
        name=user["name"],
        email=user["email"],
        language=user.get("language", "en"),
        large_text=user.get("large_text", False),
    )


@router.get("/me", response_model=ProfileOut)
async def get_me(user: dict = Depends(get_current_user)):
    return to_profile(user)


@router.patch("/me", response_model=ProfileOut)
async def update_me(data: UserUpdate, user: dict = Depends(get_current_user)):
    changes = data.model_dump(exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if changes:
        db = get_db()
        await db.users.update_one({"_id": user["_id"]}, {"$set": changes})
        user = await db.users.find_one({"_id": user["_id"]})
    return to_profile(user)
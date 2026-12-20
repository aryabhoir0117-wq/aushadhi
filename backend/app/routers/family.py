from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.schemas import FamilyIn, FamilyOut, FamilyUpdate

router = APIRouter(prefix="/family", tags=["family"])


def to_out(doc: dict) -> FamilyOut:
    dob = doc.get("date_of_birth")
    return FamilyOut(
        id=str(doc["_id"]),
        name=doc["name"],
        relation=doc["relation"],
        date_of_birth=date.fromisoformat(dob) if dob else None,
        is_self=doc.get("is_self", False),
    )


async def ensure_self_profile(user: dict) -> None:
    db = get_db()
    exists = await db.family_profiles.find_one(
        {"owner_id": user["_id"], "is_self": True}
    )
    if exists is None:
        await db.family_profiles.insert_one(
            {
                "owner_id": user["_id"],
                "name": user["name"],
                "relation": "self",
                "date_of_birth": None,
                "is_self": True,
                "created_at": datetime.now(timezone.utc),
            }
        )


@router.get("", response_model=list[FamilyOut])
async def list_profiles(user: dict = Depends(get_current_user)):
    await ensure_self_profile(user)
    cursor = get_db().family_profiles.find({"owner_id": user["_id"]}).sort("created_at", 1)
    return [to_out(doc) async for doc in cursor]


@router.post("", response_model=FamilyOut, status_code=201)
async def create_profile(data: FamilyIn, user: dict = Depends(get_current_user)):
    await ensure_self_profile(user)
    if data.relation == "self":
        raise HTTPException(status_code=400, detail="Your own profile already exists")
    doc = {
        "owner_id": user["_id"],
        "name": data.name.strip(),
        "relation": data.relation,
        "date_of_birth": data.date_of_birth.isoformat() if data.date_of_birth else None,
        "is_self": False,
        "created_at": datetime.now(timezone.utc),
    }
    result = await get_db().family_profiles.insert_one(doc)
    doc["_id"] = result.inserted_id
    return to_out(doc)


@router.get("/{profile_id}", response_model=FamilyOut)
async def get_profile(profile_id: str, user: dict = Depends(get_current_user)):
    return to_out(await get_owned_profile(profile_id, user))


@router.patch("/{profile_id}", response_model=FamilyOut)
async def update_profile(
    profile_id: str, data: FamilyUpdate, user: dict = Depends(get_current_user)
):
    doc = await get_owned_profile(profile_id, user)
    changes = data.model_dump(exclude_none=True)
    if doc.get("is_self"):
        changes.pop("relation", None)
    elif changes.get("relation") == "self":
        raise HTTPException(status_code=400, detail="Invalid relation")
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "date_of_birth" in changes:
        changes["date_of_birth"] = changes["date_of_birth"].isoformat()
    if changes:
        await get_db().family_profiles.update_one({"_id": doc["_id"]}, {"$set": changes})
        doc = await get_owned_profile(profile_id, user)
    return to_out(doc)


@router.delete("/{profile_id}", status_code=204)
async def delete_profile(profile_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_profile(profile_id, user)
    if doc.get("is_self"):
        raise HTTPException(status_code=400, detail="Your own profile cannot be deleted")
    await get_db().family_profiles.delete_one({"_id": doc["_id"]})
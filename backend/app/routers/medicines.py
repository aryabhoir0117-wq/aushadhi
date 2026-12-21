import re

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db
from app.deps import get_current_user
from app.schemas_medicine import IngredientOut, MedicineDetail, MedicineSummary

router = APIRouter(prefix="/medicines", tags=["medicines"])


def to_summary(doc: dict) -> MedicineSummary:
    return MedicineSummary(
        id=doc["_id"],
        generic_name=doc["generic_name"],
        brands=doc.get("brands", []),
        category=doc.get("category", ""),
        form=doc.get("form", []),
        strengths_available=doc.get("strengths_available", []),
    )


def to_detail(doc: dict, is_favourite: bool) -> MedicineDetail:
    return MedicineDetail(
        **to_summary(doc).model_dump(),
        also_known_as=doc.get("also_known_as", []),
        ingredients=[IngredientOut(**i) for i in doc.get("ingredients", [])],
        uses=doc.get("uses", []),
        how_it_works=doc.get("how_it_works", ""),
        common_side_effects=doc.get("common_side_effects", []),
        serious_warnings=doc.get("serious_warnings", []),
        precautions=doc.get("precautions", []),
        storage=doc.get("storage", ""),
        sources=doc.get("sources", []),
        data_status=doc.get("data_status", "seed"),
        is_favourite=is_favourite,
    )


async def get_medicine_or_404(medicine_id: str) -> dict:
    doc = await get_db().medicines.find_one({"_id": medicine_id})
    if doc is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return doc


@router.get("", response_model=list[MedicineSummary])
async def search_medicines(
    q: str | None = Query(default=None, max_length=80),
    category: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
    user: dict = Depends(get_current_user),
):
    query: dict = {}
    if q and q.strip():
        pattern = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [
            {"generic_name": pattern},
            {"brands": pattern},
            {"also_known_as": pattern},
            {"ingredients.name": pattern},
            {"category": pattern},
        ]
    if category:
        query["category"] = category
    cursor = get_db().medicines.find(query).sort("generic_name", 1).limit(limit)
    return [to_summary(doc) async for doc in cursor]


@router.get("/categories", response_model=list[str])
async def list_categories(user: dict = Depends(get_current_user)):
    return sorted(await get_db().medicines.distinct("category"))


@router.get("/favourites", response_model=list[MedicineSummary])
async def list_favourites(user: dict = Depends(get_current_user)):
    db = get_db()
    ids = [f["medicine_id"] async for f in db.medicine_favourites.find({"owner_id": user["_id"]})]
    cursor = db.medicines.find({"_id": {"$in": ids}}).sort("generic_name", 1)
    return [to_summary(doc) async for doc in cursor]


@router.get("/{medicine_id}", response_model=MedicineDetail)
async def get_medicine(medicine_id: str, user: dict = Depends(get_current_user)):
    doc = await get_medicine_or_404(medicine_id)
    fav = await get_db().medicine_favourites.find_one(
        {"owner_id": user["_id"], "medicine_id": medicine_id}
    )
    return to_detail(doc, fav is not None)


@router.put("/{medicine_id}/favourite", status_code=204)
async def add_favourite(medicine_id: str, user: dict = Depends(get_current_user)):
    await get_medicine_or_404(medicine_id)
    await get_db().medicine_favourites.update_one(
        {"owner_id": user["_id"], "medicine_id": medicine_id},
        {"$set": {"owner_id": user["_id"], "medicine_id": medicine_id}},
        upsert=True,
    )


@router.delete("/{medicine_id}/favourite", status_code=204)
async def remove_favourite(medicine_id: str, user: dict = Depends(get_current_user)):
    await get_db().medicine_favourites.delete_one(
        {"owner_id": user["_id"], "medicine_id": medicine_id}
    )

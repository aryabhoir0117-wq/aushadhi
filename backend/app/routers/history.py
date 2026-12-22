import datetime as dt
import re

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.prescriptions import get_owned_prescription
from app.schemas_safety import CompareOut, RxSummary
from app.services.history import compare_medicines

router = APIRouter(prefix="/history", tags=["history"])

DROP = {"owner_id", "file_path"}
NOTE = (
    "This shows differences in what was recorded on the two prescriptions. "
    "It does not suggest any change to treatment."
)


def to_summary(doc):
    names = [m["name"] for m in doc["medicines"]]
    return RxSummary(
        id=str(doc["_id"]),
        profile_id=str(doc["profile_id"]),
        original_name=doc["original_name"],
        status=doc["status"],
        archived=doc.get("archived", False),
        prescription_date=doc.get("prescription_date"),
        doctor_name=doc.get("doctor_name"),
        created_at=doc["created_at"],
        medicine_names=names,
        medicine_count=len(names),
    )


def ser(doc):
    d = {k: v for k, v in doc.items() if k not in DROP}
    d["id"] = str(d.pop("_id"))
    return jsonable_encoder(d, custom_encoder={ObjectId: str})


@router.get("/prescriptions", response_model=list[RxSummary])
async def history_prescriptions(
    profile_id: str,
    q: str | None = Query(default=None, max_length=80),
    from_date: dt.date | None = None,
    to_date: dt.date | None = None,
    status: str | None = Query(default=None, pattern="^(needs_review|verified)$"),
    archived: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    query: dict = {
        "owner_id": user["_id"],
        "profile_id": profile["_id"],
        "archived": True if archived else {"$ne": True},
    }
    if status:
        query["status"] = status
    if q and q.strip():
        query["medicines.name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    created: dict = {}
    if from_date:
        created["$gte"] = dt.datetime.combine(from_date, dt.time.min, tzinfo=dt.timezone.utc)
    if to_date:
        created["$lte"] = dt.datetime.combine(to_date, dt.time.max, tzinfo=dt.timezone.utc)
    if created:
        query["created_at"] = created
    cursor = get_db().prescriptions.find(query).sort("created_at", -1).limit(limit)
    return [to_summary(d) async for d in cursor]


@router.post("/prescriptions/{rx_id}/archive", response_model=RxSummary)
async def archive_prescription(rx_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_prescription(rx_id, user)
    await get_db().prescriptions.update_one({"_id": doc["_id"]}, {"$set": {"archived": True}})
    return to_summary(await get_owned_prescription(rx_id, user))


@router.post("/prescriptions/{rx_id}/unarchive", response_model=RxSummary)
async def unarchive_prescription(rx_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_prescription(rx_id, user)
    await get_db().prescriptions.update_one({"_id": doc["_id"]}, {"$set": {"archived": False}})
    return to_summary(await get_owned_prescription(rx_id, user))


@router.get("/compare", response_model=CompareOut)
async def compare_prescriptions(a: str, b: str, user: dict = Depends(get_current_user)):
    if a == b:
        raise HTTPException(status_code=422, detail="Choose two different prescriptions")
    rx_a = await get_owned_prescription(a, user)
    rx_b = await get_owned_prescription(b, user)
    if rx_a["profile_id"] != rx_b["profile_id"]:
        raise HTTPException(status_code=422, detail="Both prescriptions must belong to the same person")
    if rx_a["status"] != "verified" or rx_b["status"] != "verified":
        raise HTTPException(status_code=409, detail="Only verified prescriptions can be compared")
    older, newer = sorted([rx_a, rx_b], key=lambda r: r["created_at"])
    result = compare_medicines(older["medicines"], newer["medicines"])
    return CompareOut(older=to_summary(older), newer=to_summary(newer), note=NOTE, **result)


@router.get("/export/{profile_id}")
async def export_profile(profile_id: str, user: dict = Depends(get_current_user)):
    profile = await get_owned_profile(profile_id, user)
    db = get_db()
    scope = {"owner_id": user["_id"], "profile_id": profile["_id"]}
    now = dt.datetime.now(dt.timezone.utc)

    async def fetch(collection, limit, sort_field="created_at"):
        cursor = db[collection].find(scope).sort(sort_field, -1)
        return [ser(d) for d in await cursor.to_list(length=limit)]

    payload = {
        "exported_at": now.isoformat(),
        "profile": {
            "name": profile["name"],
            "relation": profile["relation"],
            "date_of_birth": profile.get("date_of_birth"),
        },
        "prescriptions": await fetch("prescriptions", 500),
        "cabinet": await fetch("user_medicines", 1000),
        "schedules": await fetch("medication_schedules", 1000),
        "dose_logs": await fetch("medication_logs", 5000, "logged_at"),
        "inventory_events": await fetch("inventory_events", 2000),
        "medicine_scans": await fetch("medicine_scans", 500),
        "assistant_conversations": await fetch("ai_conversations", 200, "updated_at"),
    }
    await db.audit_logs.insert_one(
        {"owner_id": user["_id"], "action": "export_profile", "profile_id": profile["_id"], "at": now}
    )
    filename = f"aushadhi-export-{now.date().isoformat()}.json"
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

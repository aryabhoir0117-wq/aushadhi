import datetime as dt
import re

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.schemas_cabinet import (
    CabinetIn,
    CabinetOut,
    CabinetUpdate,
    FromPrescriptionIn,
    FromScanIn,
)
from app.services.matcher import norm

router = APIRouter(prefix="/cabinet", tags=["cabinet"])

_NOISE = {
    "tab", "tablet", "tablets", "cap", "capsule", "capsules", "syp", "syrup",
    "susp", "suspension", "ip", "bp", "mg", "mcg", "ml", "g",
}
_NUMBER = re.compile(r"\d+(\.\d+)?(mg|mcg|ml|g)?")


def link_medicine(name, meds):
    """Link to the database only on an exact name match, never a partial one.
    'Pan D 40' must not link to Pantoprazole (Pan)."""
    tokens = [t for t in norm(name).split() if t not in _NOISE and not _NUMBER.fullmatch(t)]
    key = " ".join(tokens)
    if not key:
        return None
    hits = []
    for med in meds:
        names = [med["generic_name"], *med.get("brands", []), *med.get("also_known_as", [])]
        if key in {norm(n) for n in names}:
            hits.append(med["_id"])
    return hits[0] if len(hits) == 1 else None


def to_out(doc):
    exp = doc.get("expiry_date")
    return CabinetOut(
        id=str(doc["_id"]),
        profile_id=str(doc["profile_id"]),
        name=doc["name"],
        medicine_id=doc.get("medicine_id"),
        source=doc["source"],
        strength=doc.get("strength"),
        form=doc.get("form"),
        dosage_instructions=doc.get("dosage_instructions"),
        notes=doc.get("notes"),
        expiry_date=dt.date.fromisoformat(exp) if exp else None,
        status=doc["status"],
        favourite=doc.get("favourite", False),
        prescription_id=str(doc["prescription_id"]) if doc.get("prescription_id") else None,
        created_at=doc["created_at"],
    )


def new_doc(user, profile_oid, name, source, **fields):
    now = dt.datetime.now(dt.timezone.utc)
    return {
        "owner_id": user["_id"],
        "profile_id": profile_oid,
        "name": name.strip(),
        "source": source,
        "status": "active",
        "favourite": False,
        "created_at": now,
        "updated_at": now,
        **fields,
    }


async def get_owned_cabinet(item_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Medicine not found in cabinet")
    try:
        oid = ObjectId(item_id)
    except InvalidId:
        raise not_found
    doc = await get_db().user_medicines.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise not_found
    return doc


async def _db_meds():
    return await get_db().medicines.find(
        {}, {"generic_name": 1, "brands": 1, "also_known_as": 1}
    ).to_list(length=2000)


@router.post("", response_model=CabinetOut, status_code=201)
async def add_manual(data: CabinetIn, user: dict = Depends(get_current_user)):
    profile = await get_owned_profile(data.profile_id, user)
    meds = await _db_meds()
    medicine_id = data.medicine_id
    if medicine_id:
        if medicine_id not in {m["_id"] for m in meds}:
            raise HTTPException(status_code=404, detail="Medicine not found")
    else:
        medicine_id = link_medicine(data.name, meds)
    doc = new_doc(
        user,
        profile["_id"],
        data.name,
        "manual",
        medicine_id=medicine_id,
        strength=data.strength,
        form=data.form,
        dosage_instructions=data.dosage_instructions,
        notes=data.notes,
        expiry_date=data.expiry_date.isoformat() if data.expiry_date else None,
    )
    result = await get_db().user_medicines.insert_one(doc)
    doc["_id"] = result.inserted_id
    return to_out(doc)


@router.post("/from-prescription", response_model=list[CabinetOut], status_code=201)
async def add_from_prescription(data: FromPrescriptionIn, user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        oid = ObjectId(data.prescription_id)
    except InvalidId:
        raise HTTPException(status_code=404, detail="Prescription not found")
    rx = await db.prescriptions.find_one({"_id": oid, "owner_id": user["_id"]})
    if rx is None:
        raise HTTPException(status_code=404, detail="Prescription not found")
    if rx["status"] != "verified":
        raise HTTPException(status_code=409, detail="Please verify this prescription first")

    verified = [m for m in rx["medicines"] if m.get("verified")]
    if data.prescription_medicine_ids is not None:
        wanted = set(data.prescription_medicine_ids)
        verified = [m for m in verified if m["id"] in wanted]
    if not verified:
        raise HTTPException(status_code=422, detail="No verified medicines to add")

    existing = {
        d["prescription_medicine_id"]
        async for d in db.user_medicines.find(
            {"owner_id": user["_id"], "prescription_id": rx["_id"]}
        )
    }
    meds = await _db_meds()
    created = []
    for m in verified:
        if m["id"] in existing:
            continue
        parts = [m.get("dosage"), m.get("frequency"), m.get("duration"), m.get("instructions")]
        created.append(
            new_doc(
                user,
                rx["profile_id"],
                m["name"],
                "prescription",
                medicine_id=link_medicine(m["name"], meds),
                strength=m.get("strength"),
                dosage_instructions=" | ".join(p for p in parts if p) or None,
                prescription_id=rx["_id"],
                prescription_medicine_id=m["id"],
            )
        )
    if created:
        await db.user_medicines.insert_many(created)
    return [to_out(d) for d in created]


@router.post("/from-scan", response_model=CabinetOut, status_code=201)
async def add_from_scan(data: FromScanIn, user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        oid = ObjectId(data.scan_id)
    except InvalidId:
        raise HTTPException(status_code=404, detail="Scan not found")
    scan = await db.medicine_scans.find_one({"_id": oid, "owner_id": user["_id"]})
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan["status"] != "confirmed" or not scan.get("confirmed_medicine_id"):
        raise HTTPException(status_code=409, detail="Please confirm the scanned medicine first")
    med = await db.medicines.find_one({"_id": scan["confirmed_medicine_id"]})
    if med is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    label = scan.get("label") or {}
    doc = new_doc(
        user,
        scan["profile_id"],
        label.get("brand_name") or med["generic_name"],
        "scan",
        medicine_id=med["_id"],
        strength=label.get("strength"),
        form=label.get("form"),
        scan_id=scan["_id"],
    )
    result = await db.user_medicines.insert_one(doc)
    doc["_id"] = result.inserted_id
    return to_out(doc)


@router.get("", response_model=list[CabinetOut])
async def list_cabinet(
    profile_id: str,
    status: str | None = Query(default=None, pattern="^(active|completed|archived)$"),
    q: str | None = Query(default=None, max_length=80),
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    query: dict = {"owner_id": user["_id"], "profile_id": profile["_id"]}
    query["status"] = status if status else {"$ne": "archived"}
    if q and q.strip():
        query["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    cursor = get_db().user_medicines.find(query).sort("created_at", -1)
    return [to_out(d) async for d in cursor]


@router.get("/{item_id}", response_model=CabinetOut)
async def get_item(item_id: str, user: dict = Depends(get_current_user)):
    return to_out(await get_owned_cabinet(item_id, user))


@router.patch("/{item_id}", response_model=CabinetOut)
async def update_item(item_id: str, data: CabinetUpdate, user: dict = Depends(get_current_user)):
    doc = await get_owned_cabinet(item_id, user)
    changes = data.model_dump(exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "expiry_date" in changes:
        changes["expiry_date"] = changes["expiry_date"].isoformat()
    if changes:
        changes["updated_at"] = dt.datetime.now(dt.timezone.utc)
        db = get_db()
        await db.user_medicines.update_one({"_id": doc["_id"]}, {"$set": changes})
        if changes.get("status") in ("completed", "archived"):
            await db.medication_schedules.update_many(
                {"cabinet_id": doc["_id"]}, {"$set": {"active": False}}
            )
    return to_out(await get_owned_cabinet(item_id, user))


@router.delete("/{item_id}", status_code=204)
async def delete_item(item_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_cabinet(item_id, user)
    db = get_db()
    schedule_ids = [s["_id"] async for s in db.medication_schedules.find({"cabinet_id": doc["_id"]})]
    if schedule_ids:
        await db.medication_logs.delete_many({"schedule_id": {"$in": schedule_ids}})
        await db.medication_schedules.delete_many({"_id": {"$in": schedule_ids}})
    await db.inventory_events.delete_many({"cabinet_id": doc["_id"]})    
    await db.user_medicines.delete_one({"_id": doc["_id"]})

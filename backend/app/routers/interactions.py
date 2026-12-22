from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.schemas_safety import CheckedItem, CheckIn, CheckOut, DuplicateOut, InteractionOut
from app.services.interactions import COVERAGE_NOTE, assemble, candidate_pairs, make_item
from app.services.safety import disclaimer_text

router = APIRouter(prefix="/interactions", tags=["interactions"])
MAX_ITEMS = 30


@router.post("/check", response_model=CheckOut)
async def check_interactions(data: CheckIn, user: dict = Depends(get_current_user)):
    profile = await get_owned_profile(data.profile_id, user)
    db = get_db()
    query: dict = {"owner_id": user["_id"], "profile_id": profile["_id"]}

    if data.cabinet_ids is None:
        query["status"] = "active"
        cab_docs = await db.user_medicines.find(query).to_list(length=MAX_ITEMS)
    else:
        oids = []
        for cid in dict.fromkeys(data.cabinet_ids):
            try:
                oids.append(ObjectId(cid))
            except InvalidId:
                raise HTTPException(status_code=404, detail="Medicine not found in cabinet")
        cab_docs = []
        if oids:
            query["_id"] = {"$in": oids}
            cab_docs = await db.user_medicines.find(query).to_list(length=MAX_ITEMS)
        if len(cab_docs) != len(oids):
            raise HTTPException(status_code=404, detail="Medicine not found in cabinet")

    extra_ids = list(dict.fromkeys(data.medicine_ids))
    wanted = {d["medicine_id"] for d in cab_docs if d.get("medicine_id")} | set(extra_ids)
    meds = {m["_id"]: m async for m in db.medicines.find({"_id": {"$in": list(wanted)}})}
    for mid in extra_ids:
        if mid not in meds:
            raise HTTPException(status_code=404, detail="Medicine not found")

    items = [make_item(d["name"], "cabinet", meds.get(d.get("medicine_id")), d) for d in cab_docs]
    items += [make_item(meds[mid]["generic_name"], "database", meds[mid]) for mid in extra_ids]
    if len(items) > MAX_ITEMS:
        raise HTTPException(status_code=422, detail="Please check at most 30 medicines at a time")

    pair_ids = candidate_pairs(items)
    pair_docs = []
    if pair_ids:
        pair_docs = await db.interactions.find({"_id": {"$in": pair_ids}}).to_list(length=len(pair_ids))
    duplicates, interactions = assemble(items, pair_docs)

    not_checked = [i["label"] for i in items if not i["checked"]]
    checked_count = sum(1 for i in items if i["checked"])
    if checked_count < 2:
        result = "not_enough_items"
        message = (
            "Add at least two medicines to run a check."
            if len(items) < 2
            else "Fewer than two of these medicines are in our database, so no check could be done."
        )
    elif duplicates or interactions:
        result = "flags_found"
        message = "We found combinations worth checking with your doctor or pharmacist."
    else:
        result = "nothing_found"
        message = (
            "We did not find a match in our limited database. "
            "This does not mean the combination is safe."
        )
    if not_checked and checked_count >= 2:
        message += " Some medicines could not be checked because they are not linked to our medicine database."

    language = data.language or user.get("language", "en")
    return CheckOut(
        result=result,
        message=message,
        items=[CheckedItem(**i) for i in items],
        duplicates=[DuplicateOut(**d) for d in duplicates],
        interactions=[InteractionOut(**i) for i in interactions],
        not_checked=not_checked,
        pairs_checked=len(pair_ids),
        coverage_note=COVERAGE_NOTE,
        disclaimer=disclaimer_text(language),
    )

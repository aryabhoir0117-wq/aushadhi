import re
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.medicines import get_medicine_or_404, to_summary
from app.routers.prescriptions import detect_type
from app.schemas_medicine import CandidateOut, ConfirmIn, LabelOut, ScanOut
from app.services.extractor import ExtractionError
from app.services.label_extractor import read_label
from app.services.matcher import decide, rank
from app.services.preprocess import enhance_image

router = APIRouter(prefix="/medicine-scanner", tags=["medicine-scanner"])

MAX_BYTES = 10 * 1024 * 1024
BARCODE_RE = re.compile(r"^[A-Za-z0-9._\-]{4,64}$")

MESSAGES = {
    "matched": "Matched with high confidence. Please check that the details match your package.",
    "confirm": "We found possible matches but could not be sure. Please check your package and choose the right one.",
    "no_match": (
        "We could not match this package to a medicine in our database. Nothing has been guessed. "
        "Try a clearer photo or search for the medicine by name."
    ),
    "confirmed": "Confirmed by you.",
}


async def build_out(doc: dict) -> ScanOut:
    ids = [c["medicine_id"] for c in doc["candidates"]]
    if doc.get("confirmed_medicine_id"):
        ids.append(doc["confirmed_medicine_id"])
    meds = {m["_id"]: m async for m in get_db().medicines.find({"_id": {"$in": ids}})}
    candidates = [
        CandidateOut(
            medicine=to_summary(meds[c["medicine_id"]]),
            score=c["score"],
            matched_on=c["matched_on"],
        )
        for c in doc["candidates"]
        if c["medicine_id"] in meds
    ]
    return ScanOut(
        id=str(doc["_id"]),
        profile_id=str(doc["profile_id"]),
        status=doc["status"],
        message=MESSAGES.get(doc["status"], ""),
        label=LabelOut(**doc["label"]) if doc.get("label") else None,
        barcode=doc.get("barcode"),
        candidates=candidates,
        confirmed_medicine_id=doc.get("confirmed_medicine_id"),
        created_at=doc["created_at"],
    )


async def get_owned_scan(scan_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Scan not found")
    try:
        oid = ObjectId(scan_id)
    except InvalidId:
        raise not_found
    doc = await get_db().medicine_scans.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise not_found
    return doc


@router.post("", response_model=ScanOut, status_code=201)
async def scan_medicine(
    profile_id: str = Form(...),
    barcode: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)

    barcode = (barcode or "").strip() or None
    if barcode and not BARCODE_RE.match(barcode):
        raise HTTPException(status_code=422, detail="Invalid barcode")

    data = b""
    if file is not None:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="File is larger than 10 MB")
    if not data and not barcode:
        raise HTTPException(status_code=422, detail="Send a photo or a barcode")

    label = None
    mime = ext = None
    if data:
        detected = detect_type(data)
        if detected is None or detected[0] == "application/pdf":
            raise HTTPException(status_code=415, detail="Only JPG or PNG images are allowed")
        mime, ext = detected
        try:
            send = await run_in_threadpool(enhance_image, data)
        except ValueError:
            raise HTTPException(status_code=422, detail="The image could not be read")
        try:
            result = await read_label(send, "image/jpeg")
        except ExtractionError as exc:
            if exc.busy:
                raise HTTPException(
                    status_code=503,
                    detail="The reading service is busy right now. Please try again in a minute.",
                )
            raise HTTPException(
                status_code=502,
                detail="Could not read the package. Please try a clearer photo.",
            )
        if result.is_medicine_package:
            label = result
        elif not barcode:
            raise HTTPException(status_code=422, detail="This does not look like medicine packaging")

    # Small database for now: compare against everything. Switch to indexed search when it grows.
    meds = await get_db().medicines.find({}).to_list(length=2000)
    candidates = rank(meds, label, barcode)
    status = decide(candidates)

    scan_id = ObjectId()
    path = None
    if data:
        folder = Path(settings.storage_dir) / "scans" / str(user["_id"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{scan_id}{ext}"
        path.write_bytes(data)

    doc = {
        "_id": scan_id,
        "owner_id": user["_id"],
        "profile_id": profile["_id"],
        "barcode": barcode,
        "file_path": str(path) if path else None,
        "content_type": mime,
        "label": label.model_dump() if label else None,
        "candidates": candidates,
        "status": status,
        "created_at": datetime.now(timezone.utc),
    }
    await get_db().medicine_scans.insert_one(doc)
    return await build_out(doc)


@router.get("", response_model=list[ScanOut])
async def list_scans(profile_id: str | None = None, user: dict = Depends(get_current_user)):
    query: dict = {"owner_id": user["_id"]}
    if profile_id:
        profile = await get_owned_profile(profile_id, user)
        query["profile_id"] = profile["_id"]
    cursor = get_db().medicine_scans.find(query).sort("created_at", -1).limit(50)
    return [await build_out(doc) async for doc in cursor]


@router.get("/{scan_id}", response_model=ScanOut)
async def get_scan(scan_id: str, user: dict = Depends(get_current_user)):
    return await build_out(await get_owned_scan(scan_id, user))


@router.post("/{scan_id}/confirm", response_model=ScanOut)
async def confirm_scan(scan_id: str, data: ConfirmIn, user: dict = Depends(get_current_user)):
    doc = await get_owned_scan(scan_id, user)
    await get_medicine_or_404(data.medicine_id)
    await get_db().medicine_scans.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "status": "confirmed",
                "confirmed_medicine_id": data.medicine_id,
                "confirmed_at": datetime.now(timezone.utc),
            }
        },
    )
    return await build_out(await get_owned_scan(scan_id, user))


@router.delete("/{scan_id}", status_code=204)
async def delete_scan(scan_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_scan(scan_id, user)
    if doc.get("file_path"):
        Path(doc["file_path"]).unlink(missing_ok=True)
    await get_db().medicine_scans.delete_one({"_id": doc["_id"]})

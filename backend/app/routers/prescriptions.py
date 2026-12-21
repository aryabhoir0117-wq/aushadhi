import uuid
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.schemas import MedicineItem, PrescriptionOut, VerifyIn
from app.services.extractor import ExtractionError, extract_prescription
from app.services.preprocess import enhance_image

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])

MAX_BYTES = 10 * 1024 * 1024
REVIEW_BELOW = 0.8


def detect_type(data: bytes):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"%PDF-"):
        return "application/pdf", ".pdf"
    return None


def to_out(doc: dict) -> PrescriptionOut:
    return PrescriptionOut(
        id=str(doc["_id"]),
        profile_id=str(doc["profile_id"]),
        original_name=doc["original_name"],
        status=doc["status"],
        prescription_date=doc.get("prescription_date"),
        doctor_name=doc.get("doctor_name"),
        notes=doc.get("notes"),
        medicines=[MedicineItem(**m) for m in doc["medicines"]],
        created_at=doc["created_at"],
    )


async def get_owned_prescription(rx_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Prescription not found")
    try:
        oid = ObjectId(rx_id)
    except InvalidId:
        raise not_found
    doc = await get_db().prescriptions.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise not_found
    return doc


@router.post("", response_model=PrescriptionOut, status_code=201)
async def upload_prescription(
    profile_id: str = Form(...),
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)

    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 10 MB")
    detected = detect_type(data)
    if detected is None:
        raise HTTPException(status_code=415, detail="Only JPG, PNG or PDF files are allowed")
    mime, ext = detected

    send_bytes, send_mime = data, mime
    if mime != "application/pdf":
        try:
            send_bytes = await run_in_threadpool(enhance_image, data)
            send_mime = "image/jpeg"
        except ValueError:
            raise HTTPException(status_code=422, detail="The image could not be read")

    try:
        result = await extract_prescription(send_bytes, send_mime)
    except ExtractionError as exc:
        if exc.busy:
            raise HTTPException(
                status_code=503,
                detail="The reading service is busy right now. Please try again in a minute.",
            )
        raise HTTPException(
            status_code=502,
            detail="Could not read the prescription. Please try a clearer photo.",
        )
    if not result.is_prescription:
        raise HTTPException(status_code=422, detail="This does not look like a prescription")

    rx_id = ObjectId()
    folder = Path(settings.storage_dir) / "prescriptions" / str(user["_id"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{rx_id}{ext}"
    path.write_bytes(data)

    medicines = []
    for m in result.medicines:
        confidence = round(min(max(m.confidence, 0.0), 1.0), 2)
        medicines.append(
            {
                "id": uuid.uuid4().hex,
                "name": m.name.strip(),
                "strength": m.strength,
                "dosage": m.dosage,
                "frequency": m.frequency,
                "duration": m.duration,
                "instructions": m.instructions,
                "confidence": confidence,
                "legible": m.legible,
                "needs_review": (not m.legible) or confidence < REVIEW_BELOW,
                "verified": False,
            }
        )

    doc = {
        "_id": rx_id,
        "owner_id": user["_id"],
        "profile_id": profile["_id"],
        "original_name": (file.filename or "prescription")[:120],
        "file_path": str(path),
        "content_type": mime,
        "status": "needs_review",
        "prescription_date": result.prescription_date,
        "doctor_name": result.doctor_name,
        "notes": result.notes,
        "medicines": medicines,
        "created_at": datetime.now(timezone.utc),
    }
    await get_db().prescriptions.insert_one(doc)
    return to_out(doc)


@router.get("", response_model=list[PrescriptionOut])
async def list_prescriptions(
    profile_id: str | None = None, user: dict = Depends(get_current_user)
):
    query: dict = {"owner_id": user["_id"]}
    if profile_id:
        profile = await get_owned_profile(profile_id, user)
        query["profile_id"] = profile["_id"]
    cursor = get_db().prescriptions.find(query).sort("created_at", -1)
    return [to_out(doc) async for doc in cursor]


@router.get("/{rx_id}", response_model=PrescriptionOut)
async def get_prescription(rx_id: str, user: dict = Depends(get_current_user)):
    return to_out(await get_owned_prescription(rx_id, user))


@router.get("/{rx_id}/file")
async def get_prescription_file(rx_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_prescription(rx_id, user)
    path = Path(doc["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type=doc["content_type"])


@router.put("/{rx_id}/medicines", response_model=PrescriptionOut)
async def verify_prescription(
    rx_id: str, data: VerifyIn, user: dict = Depends(get_current_user)
):
    """The user's reviewed list replaces the extracted one. This is the verification step."""
    doc = await get_owned_prescription(rx_id, user)
    existing = {m["id"]: m for m in doc["medicines"]}

    medicines = []
    for m in data.medicines:
        prev = existing.get(m.id) if m.id else None
        medicines.append(
            {
                "id": prev["id"] if prev else uuid.uuid4().hex,
                "name": m.name.strip(),
                "strength": m.strength,
                "dosage": m.dosage,
                "frequency": m.frequency,
                "duration": m.duration,
                "instructions": m.instructions,
                "confidence": prev["confidence"] if prev else None,
                "legible": True,
                "needs_review": False,
                "verified": True,
            }
        )

    await get_db().prescriptions.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "medicines": medicines,
                "prescription_date": data.prescription_date,
                "doctor_name": data.doctor_name,
                "status": "verified",
                "verified_at": datetime.now(timezone.utc),
            }
        },
    )
    return to_out(await get_owned_prescription(rx_id, user))


@router.delete("/{rx_id}", status_code=204)
async def delete_prescription(rx_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_prescription(rx_id, user)
    Path(doc["file_path"]).unlink(missing_ok=True)
    await get_db().prescriptions.delete_one({"_id": doc["_id"]})
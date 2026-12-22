import datetime as dt
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.cabinet import get_owned_cabinet
from app.schemas_safety import AdjustIn, AlertOut, DisposalOut, EventOut, StockIn, StockOut

router = APIRouter(prefix="/inventory", tags=["inventory"])
DEFAULT_TZ = "Asia/Kolkata"

DISPOSAL = {
    "title": "Disposing of unused or expired medicines",
    "points": [
        "Check the leaflet or pack for any specific disposal instructions.",
        "Ask your pharmacist or a local pharmacy whether they accept unused or expired medicines.",
        "Keep medicines out of reach of children and pets until they are disposed of.",
        "Remove or scratch out personal information on labels before throwing away packaging.",
        "Do not share leftover or expired medicines with other people.",
    ],
    "source_status": (
        "Placeholder general guidance. Replace with official guidance (for example from CDSCO or "
        "your state authority) before release."
    ),
}


def today_in(tz):
    try:
        zone = ZoneInfo(tz)
    except Exception:
        raise HTTPException(status_code=422, detail="Unknown timezone")
    return dt.datetime.now(zone).date()


def expiry_info(expiry_iso, today, soon_days):
    if not expiry_iso:
        return "unknown", None
    days = (dt.date.fromisoformat(expiry_iso) - today).days
    if days < 0:
        return "expired", days
    if days <= soon_days:
        return "expiring_soon", days
    return "ok", days


def stock_status(doc):
    quantity = doc.get("quantity")
    if quantity is None:
        return "unknown"
    if quantity == 0:
        return "out_of_stock"
    threshold = doc.get("low_stock_threshold")
    if threshold is not None and quantity <= threshold:
        return "low"
    return "ok"


def to_stock(doc, today, soon_days=30):
    exp = doc.get("expiry_date")
    exp_status, days_left = expiry_info(exp, today, soon_days)
    return StockOut(
        cabinet_id=str(doc["_id"]),
        profile_id=str(doc["profile_id"]),
        name=doc["name"],
        strength=doc.get("strength"),
        status=doc["status"],
        quantity=doc.get("quantity"),
        unit=doc.get("unit", "units"),
        low_stock_threshold=doc.get("low_stock_threshold"),
        batch_number=doc.get("batch_number"),
        stock_status=stock_status(doc),
        expiry_date=dt.date.fromisoformat(exp) if exp else None,
        expiry_status=exp_status,
        days_to_expiry=days_left,
    )


def event_out(e):
    return EventOut(
        id=str(e["_id"]),
        cabinet_id=str(e["cabinet_id"]),
        delta=e["delta"],
        reason=e["reason"],
        note=e.get("note"),
        quantity_after=e["quantity_after"],
        event_date=dt.date.fromisoformat(e["event_date"]),
        created_at=e["created_at"],
    )


async def log_event(user, doc, delta, reason, note, quantity_after, event_date):
    await get_db().inventory_events.insert_one(
        {
            "owner_id": user["_id"],
            "profile_id": doc["profile_id"],
            "cabinet_id": doc["_id"],
            "delta": delta,
            "reason": reason,
            "note": note,
            "quantity_after": quantity_after,
            "event_date": event_date.isoformat(),
            "created_at": dt.datetime.now(dt.timezone.utc),
        }
    )


@router.get("/disposal-guidance", response_model=DisposalOut)
async def disposal_guidance(user: dict = Depends(get_current_user)):
    return DisposalOut(**DISPOSAL)


@router.get("/alerts", response_model=list[AlertOut])
async def alerts(
    profile_id: str,
    days: int = Query(default=30, ge=1, le=180),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    today = today_in(tz)
    cursor = get_db().user_medicines.find(
        {"owner_id": user["_id"], "profile_id": profile["_id"], "status": {"$ne": "archived"}}
    )
    out = []
    async for d in cursor:
        exp = d.get("expiry_date")
        exp_status, days_left = expiry_info(exp, today, days)
        base = {"cabinet_id": str(d["_id"]), "medicine_name": d["name"]}
        if exp_status == "expired":
            out.append(
                AlertOut(
                    type="expired",
                    message=f"{d['name']} is past its expiry date ({exp}). Check with a pharmacist, and see the disposal guidance.",
                    expiry_date=dt.date.fromisoformat(exp),
                    days_to_expiry=days_left,
                    **base,
                )
            )
        elif exp_status == "expiring_soon":
            out.append(
                AlertOut(
                    type="expiring_soon",
                    message=f"{d['name']} expires in {days_left} day(s) ({exp}).",
                    expiry_date=dt.date.fromisoformat(exp),
                    days_to_expiry=days_left,
                    **base,
                )
            )
        status = stock_status(d)
        unit = d.get("unit", "units")
        if status == "out_of_stock":
            out.append(
                AlertOut(type="out_of_stock", message=f"{d['name']} is out of stock.", quantity=0, **base)
            )
        elif status == "low":
            out.append(
                AlertOut(
                    type="low_stock",
                    message=f"{d['name']} is running low ({d['quantity']} {unit} left).",
                    quantity=d["quantity"],
                    **base,
                )
            )
    order = {"expired": 0, "out_of_stock": 1, "expiring_soon": 2, "low_stock": 3}
    out.sort(key=lambda a: (order[a.type], a.days_to_expiry or 0))
    return out


@router.get("", response_model=list[StockOut])
async def list_stock(profile_id: str, tz: str = DEFAULT_TZ, user: dict = Depends(get_current_user)):
    profile = await get_owned_profile(profile_id, user)
    today = today_in(tz)
    cursor = get_db().user_medicines.find(
        {"owner_id": user["_id"], "profile_id": profile["_id"], "status": {"$ne": "archived"}}
    ).sort("name", 1)
    return [to_stock(d, today) async for d in cursor]


@router.put("/{cabinet_id}", response_model=StockOut)
async def set_stock(cabinet_id: str, data: StockIn, user: dict = Depends(get_current_user)):
    doc = await get_owned_cabinet(cabinet_id, user)
    now = dt.datetime.now(dt.timezone.utc)
    old = doc.get("quantity")
    await get_db().user_medicines.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "quantity": data.quantity,
                "unit": data.unit.strip() or "units",
                "low_stock_threshold": data.low_stock_threshold,
                "batch_number": data.batch_number,
                "updated_at": now,
            }
        },
    )
    if old != data.quantity:
        await log_event(
            user, doc, data.quantity - (old or 0), "correction", "Stock set",
            data.quantity, today_in(DEFAULT_TZ),
        )
    return to_stock(await get_owned_cabinet(cabinet_id, user), today_in(DEFAULT_TZ))


@router.post("/{cabinet_id}/adjust", response_model=StockOut)
async def adjust_stock(cabinet_id: str, data: AdjustIn, user: dict = Depends(get_current_user)):
    doc = await get_owned_cabinet(cabinet_id, user)
    if doc.get("quantity") is None:
        raise HTTPException(status_code=409, detail="Set the stock for this medicine first")
    if data.delta == 0:
        raise HTTPException(status_code=422, detail="The change cannot be zero")
    if (data.reason == "purchase" and data.delta < 0) or (
        data.reason in ("used", "discarded") and data.delta > 0
    ):
        raise HTTPException(status_code=422, detail="The change does not match the reason")

    query: dict = {"_id": doc["_id"]}
    if data.delta < 0:
        query["quantity"] = {"$gte": -data.delta}
    updated = await get_db().user_medicines.find_one_and_update(
        query,
        {"$inc": {"quantity": data.delta}, "$set": {"updated_at": dt.datetime.now(dt.timezone.utc)}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(status_code=422, detail="That would make the quantity negative")
    await log_event(
        user, doc, data.delta, data.reason, data.note,
        updated["quantity"], data.event_date or today_in(DEFAULT_TZ),
    )
    return to_stock(updated, today_in(DEFAULT_TZ))


@router.get("/{cabinet_id}/events", response_model=list[EventOut])
async def stock_events(cabinet_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_cabinet(cabinet_id, user)
    cursor = (
        get_db()
        .inventory_events.find({"cabinet_id": doc["_id"], "owner_id": user["_id"]})
        .sort("created_at", -1)
        .limit(100)
    )
    return [event_out(e) async for e in cursor]

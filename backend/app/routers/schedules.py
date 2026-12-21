import datetime as dt
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.cabinet import get_owned_cabinet
from app.schemas_cabinet import (
    AdherenceDay,
    AdherenceOut,
    DoseOut,
    LogIn,
    LogOut,
    ScheduleIn,
    ScheduleOut,
    ScheduleUpdate,
    check_time,
)
from app.services.planner import active_on, build_doses

router = APIRouter(prefix="/schedules", tags=["schedules"])
DEFAULT_TZ = "Asia/Kolkata"


def zone_or_422(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except Exception:
        raise HTTPException(status_code=422, detail="Unknown timezone")


async def get_owned_schedule(schedule_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Schedule not found")
    try:
        oid = ObjectId(schedule_id)
    except InvalidId:
        raise not_found
    doc = await get_db().medication_schedules.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise not_found
    return doc


async def to_out(s: dict) -> ScheduleOut:
    cab = await get_db().user_medicines.find_one({"_id": s["cabinet_id"]})
    end = s.get("end_date")
    return ScheduleOut(
        id=str(s["_id"]),
        profile_id=str(s["profile_id"]),
        cabinet_id=str(s["cabinet_id"]),
        medicine_name=cab["name"] if cab else "",
        times=s["times"],
        start_date=dt.date.fromisoformat(s["start_date"]),
        end_date=dt.date.fromisoformat(end) if end else None,
        timezone=s.get("timezone", DEFAULT_TZ),
        instructions_text=s.get("instructions_text"),
        active=s.get("active", True),
    )


async def load_schedules(profile_oid, user):
    return await get_db().medication_schedules.find(
        {"owner_id": user["_id"], "profile_id": profile_oid, "active": True}
    ).to_list(length=500)


async def load_cabinet(schedules):
    ids = list({s["cabinet_id"] for s in schedules})
    if not ids:
        return {}
    return {c["_id"]: c async for c in get_db().user_medicines.find({"_id": {"$in": ids}})}


async def load_logs(schedules, days):
    if not schedules:
        return {}
    cursor = get_db().medication_logs.find(
        {
            "schedule_id": {"$in": [s["_id"] for s in schedules]},
            "date": {"$in": [d.isoformat() for d in days]},
        }
    )
    return {(str(entry["schedule_id"]), entry["date"], entry["time"]): entry async for entry in cursor}


def log_out(entry: dict) -> LogOut:
    return LogOut(
        id=str(entry["_id"]),
        schedule_id=str(entry["schedule_id"]),
        date=dt.date.fromisoformat(entry["date"]),
        time=entry["time"],
        status=entry["status"],
        note=entry.get("note"),
        logged_at=entry["logged_at"],
    )


@router.post("", response_model=ScheduleOut, status_code=201)
async def create_schedule(data: ScheduleIn, user: dict = Depends(get_current_user)):
    cab = await get_owned_cabinet(data.cabinet_id, user)
    if cab["status"] != "active":
        raise HTTPException(status_code=409, detail="Only active medicines can be scheduled")
    zone = zone_or_422(data.timezone)
    db = get_db()
    if await db.medication_schedules.find_one({"cabinet_id": cab["_id"], "active": True}):
        raise HTTPException(status_code=409, detail="This medicine already has a schedule. Edit it instead.")

    start = data.start_date or dt.datetime.now(zone).date()
    end = data.end_date
    if end is None and data.duration_days:
        end = start + dt.timedelta(days=data.duration_days - 1)
    if end is not None and end < start:
        raise HTTPException(status_code=422, detail="End date is before the start date")
    if end is not None and (end - start).days > 365:
        raise HTTPException(status_code=422, detail="A schedule can last at most one year")

    doc = {
        "owner_id": user["_id"],
        "profile_id": cab["profile_id"],
        "cabinet_id": cab["_id"],
        "times": data.times,
        "start_date": start.isoformat(),
        "end_date": end.isoformat() if end else None,
        "timezone": data.timezone,
        "instructions_text": cab.get("dosage_instructions"),
        "active": True,
        "confirmed_at": dt.datetime.now(dt.timezone.utc),
        "created_at": dt.datetime.now(dt.timezone.utc),
    }
    result = await db.medication_schedules.insert_one(doc)
    doc["_id"] = result.inserted_id
    return await to_out(doc)


@router.get("", response_model=list[ScheduleOut])
async def list_schedules(
    profile_id: str, active: bool | None = None, user: dict = Depends(get_current_user)
):
    profile = await get_owned_profile(profile_id, user)
    query: dict = {"owner_id": user["_id"], "profile_id": profile["_id"]}
    if active is not None:
        query["active"] = active
    cursor = get_db().medication_schedules.find(query).sort("created_at", -1)
    return [await to_out(s) async for s in cursor]


@router.get("/today", response_model=list[DoseOut])
async def doses_for_day(
    profile_id: str,
    day: dt.date | None = Query(default=None, alias="date"),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    zone = zone_or_422(tz)
    now = dt.datetime.now(dt.timezone.utc)
    target = day or now.astimezone(zone).date()
    schedules = await load_schedules(profile["_id"], user)
    cab = await load_cabinet(schedules)
    logs = await load_logs(schedules, [target])
    return [DoseOut(**d) for d in build_doses(schedules, cab, logs, target, now)]


@router.get("/upcoming", response_model=list[DoseOut])
async def upcoming_doses(
    profile_id: str,
    hours: int = Query(default=48, ge=1, le=168),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    """Pending doses in the next N hours. The app uses this to schedule on-device reminders."""
    profile = await get_owned_profile(profile_id, user)
    zone = zone_or_422(tz)
    now = dt.datetime.now(dt.timezone.utc)
    first = now.astimezone(zone).date()
    days = [first + dt.timedelta(days=i) for i in range(hours // 24 + 2)]
    schedules = await load_schedules(profile["_id"], user)
    cab = await load_cabinet(schedules)
    logs = await load_logs(schedules, days)
    limit = now + dt.timedelta(hours=hours)
    out = []
    for day in days:
        for d in build_doses(schedules, cab, logs, day, now):
            if d["status"] == "pending" and now <= d["scheduled_at"] <= limit:
                out.append(DoseOut(**d))
    return out


@router.get("/logs", response_model=list[LogOut])
async def list_logs(
    profile_id: str,
    from_date: dt.date | None = None,
    to_date: dt.date | None = None,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    end = to_date or dt.datetime.now(dt.timezone.utc).date()
    start = from_date or end - dt.timedelta(days=6)
    cursor = (
        get_db()
        .medication_logs.find(
            {
                "owner_id": user["_id"],
                "profile_id": profile["_id"],
                "date": {"$gte": start.isoformat(), "$lte": end.isoformat()},
            }
        )
        .sort([("date", -1), ("time", -1)])
        .limit(500)
    )
    return [log_out(entry) async for entry in cursor]


@router.get("/adherence", response_model=AdherenceOut)
async def adherence(
    profile_id: str,
    days: int = Query(default=7, ge=1, le=90),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    zone = zone_or_422(tz)
    now = dt.datetime.now(dt.timezone.utc)
    last = now.astimezone(zone).date()
    window = [last - dt.timedelta(days=i) for i in range(days - 1, -1, -1)]
    schedules = await load_schedules(profile["_id"], user)
    cab = await load_cabinet(schedules)
    logs = await load_logs(schedules, window)

    totals = {"taken": 0, "skipped": 0, "missed": 0}
    by_day = []
    for day in window:
        counts = {"taken": 0, "skipped": 0, "missed": 0}
        for d in build_doses(schedules, cab, logs, day, now):
            if d["status"] in counts:
                counts[d["status"]] += 1
        for k in totals:
            totals[k] += counts[k]
        by_day.append(AdherenceDay(date=day, **counts))

    due = sum(totals.values())
    percent = round(totals["taken"] / due * 100, 1) if due else None
    return AdherenceOut(
        profile_id=str(profile["_id"]),
        days=days,
        from_date=window[0],
        to_date=window[-1],
        due=due,
        adherence_percent=percent,
        by_day=by_day,
        **totals,
    )


@router.get("/{schedule_id}", response_model=ScheduleOut)
async def get_schedule(schedule_id: str, user: dict = Depends(get_current_user)):
    return await to_out(await get_owned_schedule(schedule_id, user))


@router.patch("/{schedule_id}", response_model=ScheduleOut)
async def update_schedule(
    schedule_id: str, data: ScheduleUpdate, user: dict = Depends(get_current_user)
):
    s = await get_owned_schedule(schedule_id, user)
    changes: dict = {}
    if data.times is not None:
        if not data.confirmed:
            raise HTTPException(
                status_code=422,
                detail="Please confirm the new times match your prescription or the medicine label",
            )
        changes["times"] = data.times
        changes["confirmed_at"] = dt.datetime.now(dt.timezone.utc)
    if data.end_date is not None:
        if data.end_date < dt.date.fromisoformat(s["start_date"]):
            raise HTTPException(status_code=422, detail="End date is before the start date")
        changes["end_date"] = data.end_date.isoformat()
    if data.active is not None:
        changes["active"] = data.active
    if changes:
        await get_db().medication_schedules.update_one({"_id": s["_id"]}, {"$set": changes})
    return await to_out(await get_owned_schedule(schedule_id, user))


@router.delete("/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: str, user: dict = Depends(get_current_user)):
    s = await get_owned_schedule(schedule_id, user)
    db = get_db()
    await db.medication_logs.delete_many({"schedule_id": s["_id"]})
    await db.medication_schedules.delete_one({"_id": s["_id"]})


@router.post("/{schedule_id}/log", response_model=LogOut)
async def log_dose(schedule_id: str, data: LogIn, user: dict = Depends(get_current_user)):
    s = await get_owned_schedule(schedule_id, user)
    if data.time not in s["times"]:
        raise HTTPException(status_code=422, detail="This time is not part of the schedule")
    if not active_on(s, data.date, require_active=False):
        raise HTTPException(status_code=422, detail="This date is outside the schedule")
    zone = zone_or_422(s.get("timezone", DEFAULT_TZ))
    if data.date > dt.datetime.now(zone).date():
        raise HTTPException(status_code=422, detail="You cannot record a dose for a future day")

    now = dt.datetime.now(dt.timezone.utc)
    entry = await get_db().medication_logs.find_one_and_update(
        {"schedule_id": s["_id"], "date": data.date.isoformat(), "time": data.time},
        {
            "$set": {"status": data.status, "note": data.note, "logged_at": now},
            "$setOnInsert": {
                "owner_id": user["_id"],
                "profile_id": s["profile_id"],
                "cabinet_id": s["cabinet_id"],
            },
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return log_out(entry)


@router.delete("/{schedule_id}/log", status_code=204)
async def undo_log(
    schedule_id: str,
    log_date: dt.date = Query(alias="date"),
    time: str = Query(...),
    user: dict = Depends(get_current_user),
):
    s = await get_owned_schedule(schedule_id, user)
    try:
        check_time(time)
    except ValueError:
        raise HTTPException(status_code=422, detail="Time must be HH:MM in 24-hour format")
    await get_db().medication_logs.delete_one(
        {"schedule_id": s["_id"], "date": log_date.isoformat(), "time": time}
    )

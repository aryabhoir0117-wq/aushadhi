import datetime as dt

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.schedules import load_cabinet, load_logs, load_schedules, zone_or_422
from app.schemas_notify import (
    DeviceIn,
    DeviceOut,
    NotificationOut,
    PrefsIn,
    PrefsOut,
    ScheduledNotification,
    ScheduleFeed,
    SyncOut,
    TestPushOut,
    UnreadOut,
)
from app.services import push
from app.services.notifications import (
    CONDITIONAL_TYPES,
    DEFAULT_PREFS,
    build_schedule_feed,
    inbox_candidates,
)
from app.services.planner import build_doses

router = APIRouter(prefix="/notifications", tags=["notifications"])
DEFAULT_TZ = "Asia/Kolkata"
FEED_NOTE = (
    "Schedule these as local notifications on the phone. When the user records a dose or changes a "
    "schedule, request this feed again and cancel any pending notification that is no longer listed."
)


async def get_prefs(user):
    doc = await get_db().notification_prefs.find_one({"_id": user["_id"]}) or {}
    return {**DEFAULT_PREFS, **{k: v for k, v in doc.items() if k in DEFAULT_PREFS}}


def parse_id(value, message):
    try:
        return ObjectId(value)
    except InvalidId:
        raise HTTPException(status_code=404, detail=message)


def to_out(d):
    return NotificationOut(
        id=str(d["_id"]),
        profile_id=str(d["profile_id"]),
        type=d["type"],
        severity=d["severity"],
        title=d["title"],
        body=d["body"],
        deep_link=d["deep_link"],
        params=d.get("params", {}),
        read=d.get("read", False),
        resolved=d.get("resolved", False),
        created_at=d["created_at"],
    )


async def get_owned_notification(notification_id, user):
    oid = parse_id(notification_id, "Notification not found")
    doc = await get_db().notifications.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return doc


async def unread_count(user, profile_oid=None):
    query = {"owner_id": user["_id"], "read": False, "resolved": {"$ne": True}}
    if profile_oid is not None:
        query["profile_id"] = profile_oid
    return await get_db().notifications.count_documents(query)


# ---------- preferences ----------
@router.get("/preferences", response_model=PrefsOut)
async def get_preferences(user: dict = Depends(get_current_user)):
    return PrefsOut(**await get_prefs(user))


@router.put("/preferences", response_model=PrefsOut)
async def set_preferences(data: PrefsIn, user: dict = Depends(get_current_user)):
    values = data.model_dump()
    await get_db().notification_prefs.update_one({"_id": user["_id"]}, {"$set": values}, upsert=True)
    return PrefsOut(**values)


# ---------- schedule feed for on-device notifications ----------
@router.get("/schedule", response_model=ScheduleFeed)
async def schedule_feed(
    profile_id: str,
    hours: int = Query(default=72, ge=1, le=168),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    prefs = await get_prefs(user)
    zone = zone_or_422(tz)
    now = dt.datetime.now(dt.timezone.utc)
    horizon_end = now + dt.timedelta(hours=hours)
    first = now.astimezone(zone).date()
    days = [first + dt.timedelta(days=i) for i in range(hours // 24 + 2)]

    schedules = await load_schedules(profile["_id"], user)
    cab = await load_cabinet(schedules)
    logs = await load_logs(schedules, days)
    doses = []
    for day in days:
        doses += [d for d in build_doses(schedules, cab, logs, day, now) if d["status"] == "pending"]

    expiry_items = await get_db().user_medicines.find(
        {
            "owner_id": user["_id"],
            "profile_id": profile["_id"],
            "status": {"$ne": "archived"},
            "expiry_date": {"$ne": None},
        }
    ).to_list(length=1000)

    items = build_schedule_feed(profile, prefs, doses, expiry_items, now, horizon_end, zone)
    return ScheduleFeed(
        generated_at=now,
        horizon_hours=hours,
        items=[ScheduledNotification(**i) for i in items],
        preferences=PrefsOut(**prefs),
        note=FEED_NOTE,
    )


# ---------- in-app inbox ----------
@router.post("/sync", response_model=SyncOut)
async def sync_inbox(profile_id: str, tz: str = DEFAULT_TZ, user: dict = Depends(get_current_user)):
    profile = await get_owned_profile(profile_id, user)
    prefs = await get_prefs(user)
    zone = zone_or_422(tz)
    db = get_db()
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(zone).date()

    cab_items = await db.user_medicines.find(
        {"owner_id": user["_id"], "profile_id": profile["_id"], "status": {"$ne": "archived"}}
    ).to_list(length=1000)

    schedules = await load_schedules(profile["_id"], user)
    cab = await load_cabinet(schedules)
    days = [today - dt.timedelta(days=1), today]
    logs = await load_logs(schedules, days)
    missed = []
    for day in days:
        missed += [d for d in build_doses(schedules, cab, logs, day, now) if d["status"] == "missed"]

    review_rxs = await db.prescriptions.find(
        {
            "owner_id": user["_id"],
            "profile_id": profile["_id"],
            "status": "needs_review",
            "archived": {"$ne": True},
        }
    ).to_list(length=20)

    candidates = inbox_candidates(prefs, cab_items, missed, review_rxs, today)
    active_keys = [c["key"] for c in candidates]

    created = 0
    for c in candidates:
        fields = {k: v for k, v in c.items() if k != "key"}
        result = await db.notifications.update_one(
            {"owner_id": user["_id"], "key": c["key"]},
            {
                "$setOnInsert": {
                    **fields,
                    "profile_id": profile["_id"],
                    "read": False,
                    "resolved": False,
                    "created_at": now,
                }
            },
            upsert=True,
        )
        if result.upserted_id is not None:
            created += 1

    base = {"owner_id": user["_id"], "profile_id": profile["_id"]}
    await db.notifications.update_many(
        {**base, "key": {"$in": active_keys}, "resolved": True},
        {"$set": {"resolved": False, "read": False}},
    )
    await db.notifications.update_many(
        {**base, "type": {"$in": CONDITIONAL_TYPES}, "key": {"$nin": active_keys}, "resolved": {"$ne": True}},
        {"$set": {"resolved": True}},
    )
    return SyncOut(created=created, unread=await unread_count(user, profile["_id"]))


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    profile_id: str | None = None,
    unread_only: bool = False,
    include_resolved: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    user: dict = Depends(get_current_user),
):
    query: dict = {"owner_id": user["_id"]}
    if profile_id:
        profile = await get_owned_profile(profile_id, user)
        query["profile_id"] = profile["_id"]
    if unread_only:
        query["read"] = False
    if not include_resolved:
        query["resolved"] = {"$ne": True}
    cursor = get_db().notifications.find(query).sort("created_at", -1).limit(limit)
    return [to_out(d) async for d in cursor]


@router.get("/unread-count", response_model=UnreadOut)
async def get_unread_count(profile_id: str | None = None, user: dict = Depends(get_current_user)):
    profile_oid = None
    if profile_id:
        profile_oid = (await get_owned_profile(profile_id, user))["_id"]
    return UnreadOut(unread=await unread_count(user, profile_oid))


@router.post("/read-all", response_model=UnreadOut)
async def read_all(profile_id: str | None = None, user: dict = Depends(get_current_user)):
    query: dict = {"owner_id": user["_id"], "read": False}
    if profile_id:
        query["profile_id"] = (await get_owned_profile(profile_id, user))["_id"]
    await get_db().notifications.update_many(query, {"$set": {"read": True}})
    return UnreadOut(unread=0)


# ---------- push devices (Firebase, optional) ----------
@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(user: dict = Depends(get_current_user)):
    cursor = get_db().devices.find({"owner_id": user["_id"]}).sort("created_at", -1)
    return [
        DeviceOut(id=str(d["_id"]), platform=d["platform"], device_name=d.get("device_name"), created_at=d["created_at"])
        async for d in cursor
    ]


@router.post("/devices", response_model=DeviceOut)
async def register_device(data: DeviceIn, user: dict = Depends(get_current_user)):
    now = dt.datetime.now(dt.timezone.utc)
    doc = await get_db().devices.find_one_and_update(
        {"token": data.token},
        {
            "$set": {
                "owner_id": user["_id"],
                "platform": data.platform,
                "device_name": data.device_name,
                "last_seen": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return DeviceOut(
        id=str(doc["_id"]), platform=doc["platform"], device_name=doc.get("device_name"), created_at=doc["created_at"]
    )


@router.delete("/devices/{device_id}", status_code=204)
async def remove_device(device_id: str, user: dict = Depends(get_current_user)):
    oid = parse_id(device_id, "Device not found")
    result = await get_db().devices.delete_one({"_id": oid, "owner_id": user["_id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Device not found")


@router.post("/test-push", response_model=TestPushOut)
async def test_push(user: dict = Depends(get_current_user)):
    if not push.configured():
        raise HTTPException(status_code=503, detail="Push notifications are not set up on the server yet")
    db = get_db()
    devices = await db.devices.find({"owner_id": user["_id"]}).to_list(length=20)
    if not devices:
        raise HTTPException(status_code=409, detail="No device is registered for this account")
    sent = failed = removed = 0
    for dev in devices:
        result = await push.send_push(
            dev["token"], "Aushadhi", "Push notifications are working.", {"deep_link": "home"}
        )
        if result == "sent":
            sent += 1
        elif result == "invalid":
            removed += 1
            await db.devices.delete_one({"_id": dev["_id"]})
        else:
            failed += 1
    return TestPushOut(sent=sent, failed=failed, removed=removed)


# ---------- single notification (keep after the fixed paths above) ----------
@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_notification(notification_id, user)
    await get_db().notifications.update_one({"_id": doc["_id"]}, {"$set": {"read": True}})
    return to_out(await get_owned_notification(notification_id, user))


@router.delete("/{notification_id}", status_code=204)
async def delete_notification(notification_id: str, user: dict = Depends(get_current_user)):
    doc = await get_owned_notification(notification_id, user)
    await get_db().notifications.delete_one({"_id": doc["_id"]})

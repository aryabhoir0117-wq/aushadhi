import datetime as dt

from app.routers.inventory import expiry_info, stock_status
from app.services.planner import build_doses

PERIODS = {"weekly": 7, "monthly": 30}


def percent(taken, due):
    return round(taken / due * 100, 1) if due else None


async def adherence_for(db, owner_id, profile_oid, window, now):
    """Taken, skipped and missed doses over a window of days.

    Schedules that are no longer active only count doses the user recorded, so a finished
    course still appears in the report and no missed doses are invented for it.
    """
    all_sched = await db.medication_schedules.find(
        {"owner_id": owner_id, "profile_id": profile_oid}
    ).to_list(length=1000)
    active = [s for s in all_sched if s.get("active", True)]
    inactive = [{**s, "active": True} for s in all_sched if not s.get("active", True)]

    cab, logs = {}, {}
    if all_sched:
        ids = list({s["cabinet_id"] for s in all_sched})
        cab = {c["_id"]: c async for c in db.user_medicines.find({"_id": {"$in": ids}})}
        cursor = db.medication_logs.find(
            {
                "schedule_id": {"$in": [s["_id"] for s in all_sched]},
                "date": {"$in": [d.isoformat() for d in window]},
            }
        )
        logs = {(str(e["schedule_id"]), e["date"], e["time"]): e async for e in cursor}

    by_day = []
    per_med = {}
    for day in window:
        counts = {"taken": 0, "skipped": 0, "missed": 0}
        doses = build_doses(active, cab, logs, day, now)
        doses += [d for d in build_doses(inactive, cab, logs, day, now) if d["status"] in ("taken", "skipped")]
        for d in doses:
            state = d["status"]
            if state not in counts:
                continue
            counts[state] += 1
            row = per_med.setdefault(
                d["cabinet_id"], {"name": d["medicine_name"], "taken": 0, "skipped": 0, "missed": 0}
            )
            row[state] += 1
        by_day.append({"date": day, **counts})
    active_ids = {str(s["cabinet_id"]) for s in active}
    return by_day, per_med, active_ids

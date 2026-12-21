import datetime as dt
from zoneinfo import ZoneInfo

MISSED_AFTER_MINUTES = 120
DEFAULT_TZ = "Asia/Kolkata"


def tz_of(name):
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except Exception:
        return ZoneInfo(DEFAULT_TZ)


def scheduled_at(day, hhmm, zone):
    return dt.datetime.combine(day, dt.time(int(hhmm[:2]), int(hhmm[3:])), tzinfo=zone)


def active_on(schedule, day, require_active=True):
    if require_active and not schedule.get("active", True):
        return False
    start = dt.date.fromisoformat(schedule["start_date"])
    end = dt.date.fromisoformat(schedule["end_date"]) if schedule.get("end_date") else None
    return start <= day and (end is None or day <= end)


def dose_status(log, when, now):
    if log:
        return log["status"]
    if now > when + dt.timedelta(minutes=MISSED_AFTER_MINUTES):
        return "missed"
    return "pending"


def build_doses(schedules, cabinet_by_id, logs_by_key, day, now):
    doses = []
    for s in schedules:
        if not active_on(s, day):
            continue
        cab = cabinet_by_id.get(s["cabinet_id"])
        if cab is None:
            continue
        zone = tz_of(s.get("timezone"))
        for hhmm in s["times"]:
            when = scheduled_at(day, hhmm, zone)
            log = logs_by_key.get((str(s["_id"]), day.isoformat(), hhmm))
            doses.append(
                {
                    "schedule_id": str(s["_id"]),
                    "cabinet_id": str(cab["_id"]),
                    "medicine_name": cab["name"],
                    "strength": cab.get("strength"),
                    "date": day,
                    "time": hhmm,
                    "scheduled_at": when,
                    "status": dose_status(log, when, now),
                    "logged_at": log["logged_at"] if log else None,
                    "note": log.get("note") if log else None,
                    "instructions_text": s.get("instructions_text"),
                }
            )
    doses.sort(key=lambda d: d["scheduled_at"])
    return doses

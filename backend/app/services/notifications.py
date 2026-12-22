import datetime as dt
import zlib

from app.routers.inventory import expiry_info, stock_status
from app.services.planner import MISSED_AFTER_MINUTES

DEFAULT_PREFS = {
    "dose_reminders": True,
    "missed_dose_alerts": True,
    "expiry_alerts": True,
    "expiry_lead_days": 30,
    "low_stock_alerts": True,
    "hide_medicine_names": False,
    "reminder_lead_minutes": 0,
}
CONDITIONAL_TYPES = ["expired", "expiring_soon", "low_stock", "out_of_stock", "prescription_review"]


def numeric_id(key):
    """Stable 31-bit id so the phone can replace or cancel the same notification."""
    return zlib.crc32(key.encode("utf-8")) & 0x7FFFFFFF


def build_schedule_feed(profile, prefs, doses, expiry_items, now, horizon_end, zone):
    pid = str(profile["_id"])
    hide = prefs["hide_medicine_names"]
    who = "" if hide or profile.get("is_self") else f"{profile['name']}: "
    lead = dt.timedelta(minutes=prefs["reminder_lead_minutes"])
    items = []

    def add(key, type_, title, body, at, deep_link, ref_id=None, cancel=False):
        items.append(
            {
                "id": numeric_id(key),
                "key": key,
                "type": type_,
                "title": title,
                "body": body,
                "at": at,
                "profile_id": pid,
                "deep_link": deep_link,
                "ref_id": ref_id,
                "cancel_when_logged": cancel,
            }
        )

    if prefs["dose_reminders"]:
        groups = {}
        for d in doses:
            if d["scheduled_at"] <= horizon_end:
                groups.setdefault(d["scheduled_at"], []).append(d)
        for when in sorted(groups):
            at = when - lead
            if at <= now:
                continue
            clock = when.astimezone(zone).strftime("%H:%M")
            if hide:
                title, body = "Medicine reminder", "It is time for a scheduled medicine."
            else:
                label = ", ".join(
                    " ".join(p for p in (d["medicine_name"], d.get("strength")) if p)
                    for d in groups[when]
                )
                title = f"{who}Medicine reminder"
                body = f"{label} - scheduled for {clock}"
            add(f"dose:{pid}:{when.isoformat()}", "dose_reminder", title, body, at, "planner")

    if prefs["missed_dose_alerts"]:
        for d in doses:
            at = d["scheduled_at"] + dt.timedelta(minutes=MISSED_AFTER_MINUTES)
            if not (now < at <= horizon_end):
                continue
            clock = d["scheduled_at"].astimezone(zone).strftime("%H:%M")
            if hide:
                title = "Dose not recorded"
                body = "A scheduled dose has not been recorded. Open Aushadhi to update it."
            else:
                title = f"{who}Dose not recorded"
                body = f"{d['medicine_name']} scheduled for {clock} has no recorded dose."
            key = f"missed:{d['schedule_id']}:{d['date'].isoformat()}:{d['time']}"
            add(key, "missed_dose", title, body, at, "planner", ref_id=d["schedule_id"], cancel=True)

    if prefs["expiry_alerts"]:
        thresholds = sorted({prefs["expiry_lead_days"], 7, 1, 0}, reverse=True)
        for item in expiry_items:
            exp = dt.date.fromisoformat(item["expiry_date"])
            for t in thresholds:
                at = dt.datetime.combine(exp - dt.timedelta(days=t), dt.time(9, 0), tzinfo=zone)
                if not (now < at <= horizon_end):
                    continue
                when_text = (
                    "expires today" if t == 0 else "expires tomorrow" if t == 1 else f"expires in {t} days"
                )
                if hide:
                    title, body = "Expiry reminder", "A medicine in your cabinet is expiring soon."
                else:
                    title = f"{who}Expiry reminder"
                    body = f"{item['name']} {when_text} ({exp.isoformat()})."
                add(
                    f"expiry:{item['_id']}:{t}:{exp.isoformat()}",
                    "expiry",
                    title,
                    body,
                    at,
                    "inventory",
                    ref_id=str(item["_id"]),
                )

    items.sort(key=lambda i: i["at"])
    return items


def inbox_candidates(prefs, cab_items, missed_doses, review_rxs, today):
    out = []

    def add(key, type_, severity, title, body, deep_link, **params):
        out.append(
            {
                "key": key,
                "type": type_,
                "severity": severity,
                "title": title,
                "body": body,
                "deep_link": deep_link,
                "params": params,
            }
        )

    for c in cab_items:
        name, cid, exp = c["name"], str(c["_id"]), c.get("expiry_date")
        if prefs["expiry_alerts"]:
            status, days = expiry_info(exp, today, prefs["expiry_lead_days"])
            if status == "expired":
                add(
                    f"expired:{cid}:{exp}", "expired", "urgent",
                    f"{name} is past its expiry date",
                    "Check with a pharmacist and see the disposal guidance.",
                    "inventory", name=name, expiry_date=exp, cabinet_id=cid,
                )
            elif status == "expiring_soon":
                add(
                    f"expiring:{cid}:{exp}", "expiring_soon", "warning",
                    f"{name} is expiring soon",
                    f"Expires on {exp} ({days} day(s) left).",
                    "inventory", name=name, expiry_date=exp, days=days, cabinet_id=cid,
                )
        if prefs["low_stock_alerts"] and c.get("status") == "active":
            state = stock_status(c)
            unit = c.get("unit", "units")
            if state == "out_of_stock":
                add(
                    f"stock:{cid}:out", "out_of_stock", "warning",
                    f"{name} is out of stock",
                    "Update your stock when you restock.",
                    "inventory", name=name, cabinet_id=cid,
                )
            elif state == "low":
                quantity = c["quantity"]
                add(
                    f"stock:{cid}:low:{quantity}", "low_stock", "warning",
                    f"{name} is running low",
                    f"{quantity} {unit} left.",
                    "inventory", name=name, quantity=quantity, unit=unit, cabinet_id=cid,
                )

    if prefs["missed_dose_alerts"]:
        for d in missed_doses:
            day = d["date"].isoformat()
            add(
                f"missed:{d['schedule_id']}:{day}:{d['time']}", "missed_dose", "warning",
                f"Dose not recorded: {d['medicine_name']}",
                f"Scheduled for {d['time']} on {day}. No dose was recorded.",
                "planner", name=d["medicine_name"], date=day, time=d["time"],
                schedule_id=d["schedule_id"],
            )

    for rx in review_rxs:
        add(
            f"rx_review:{rx['_id']}", "prescription_review", "info",
            "A prescription is waiting for your review",
            "Check the extracted medicines and confirm them before saving.",
            "prescriptions", prescription_id=str(rx["_id"]),
        )
    return out

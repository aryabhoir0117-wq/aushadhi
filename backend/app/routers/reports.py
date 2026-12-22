import datetime as dt
from collections import Counter

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.routers.inventory import expiry_info, stock_status
from app.routers.schedules import zone_or_422
from app.schemas_reports import (
    AdherenceBlock,
    DayRow,
    FamilyReportOut,
    FamilyRow,
    InventoryRow,
    MedicineCounts,
    MedicineRow,
    ReportOut,
    RxRow,
)
from app.services.pdf_report import build_pdf
from app.services.reports import PERIODS, adherence_for, percent

router = APIRouter(prefix="/reports", tags=["reports"])
DEFAULT_TZ = "Asia/Kolkata"
PERIOD_PATTERN = "^(weekly|monthly)$"
NOTES = [
    "Descriptive summary of recorded information only. It is not a clinical assessment of treatment.",
    "A dose counts as missed when nothing was recorded within 2 hours of the scheduled time. "
    "Schedules that are no longer active include only the doses you recorded.",
]


def make_window(period, zone):
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(zone).date()
    days = PERIODS[period]
    return now, today, [today - dt.timedelta(days=i) for i in range(days - 1, -1, -1)]


def totals_of(by_day):
    return {k: sum(d[k] for d in by_day) for k in ("taken", "skipped", "missed")}


async def make_report(user, profile, period, zone):
    db = get_db()
    now, today, window = make_window(period, zone)
    by_day, per_med, active_ids = await adherence_for(db, user["_id"], profile["_id"], window, now)
    totals = totals_of(by_day)
    due = sum(totals.values())

    cab_items = await db.user_medicines.find(
        {"owner_id": user["_id"], "profile_id": profile["_id"]}
    ).to_list(length=2000)
    counts = Counter(c["status"] for c in cab_items)

    by_medicine = []
    for cid, row in per_med.items():
        med_due = row["taken"] + row["skipped"] + row["missed"]
        by_medicine.append(
            MedicineRow(
                cabinet_id=cid,
                name=row["name"],
                due=med_due,
                taken=row["taken"],
                skipped=row["skipped"],
                missed=row["missed"],
                adherence_percent=percent(row["taken"], med_due),
                schedule_active=cid in active_ids,
            )
        )
    by_medicine.sort(key=lambda m: m.name.lower())

    inventory = []
    for c in cab_items:
        if c["status"] == "archived":
            continue
        exp = c.get("expiry_date")
        exp_state, _ = expiry_info(exp, today, 30)
        unit = c.get("unit", "units")
        if exp_state in ("expired", "expiring_soon"):
            inventory.append(
                InventoryRow(
                    cabinet_id=str(c["_id"]), name=c["name"], kind=exp_state,
                    expiry_date=dt.date.fromisoformat(exp), quantity=c.get("quantity"), unit=unit,
                )
            )
        if c["status"] == "active":
            state = stock_status(c)
            if state in ("out_of_stock", "low"):
                inventory.append(
                    InventoryRow(
                        cabinet_id=str(c["_id"]), name=c["name"],
                        kind="out_of_stock" if state == "out_of_stock" else "low_stock",
                        expiry_date=dt.date.fromisoformat(exp) if exp else None,
                        quantity=c.get("quantity"), unit=unit,
                    )
                )
    order = {"expired": 0, "out_of_stock": 1, "expiring_soon": 2, "low_stock": 3}
    inventory.sort(key=lambda i: (order[i.kind], i.name.lower()))

    start = dt.datetime.combine(window[0], dt.time.min, tzinfo=zone)
    end = dt.datetime.combine(window[-1], dt.time.max, tzinfo=zone)
    rx_cursor = (
        db.prescriptions.find(
            {
                "owner_id": user["_id"],
                "profile_id": profile["_id"],
                "created_at": {"$gte": start, "$lte": end},
            }
        )
        .sort("created_at", -1)
        .limit(20)
    )
    prescriptions = [
        RxRow(
            id=str(rx["_id"]), created_at=rx["created_at"], status=rx["status"],
            medicine_count=len(rx["medicines"]), prescription_date=rx.get("prescription_date"),
        )
        async for rx in rx_cursor
    ]

    return ReportOut(
        profile_id=str(profile["_id"]),
        profile_name=profile["name"],
        period=period,
        from_date=window[0],
        to_date=window[-1],
        generated_at=now,
        adherence=AdherenceBlock(due=due, adherence_percent=percent(totals["taken"], due), **totals),
        by_day=[DayRow(**d) for d in by_day],
        by_medicine=by_medicine,
        medicines=MedicineCounts(
            active=counts.get("active", 0), completed=counts.get("completed", 0), archived=counts.get("archived", 0)
        ),
        inventory=inventory,
        prescriptions=prescriptions,
        notes=NOTES,
    )


@router.get("/summary", response_model=ReportOut)
async def report_summary(
    profile_id: str,
    period: str = Query(default="weekly", pattern=PERIOD_PATTERN),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    return await make_report(user, profile, period, zone_or_422(tz))


@router.get("/family", response_model=FamilyReportOut)
async def family_report(
    period: str = Query(default="weekly", pattern=PERIOD_PATTERN),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    db = get_db()
    zone = zone_or_422(tz)
    now, _, window = make_window(period, zone)
    rows = []
    async for p in db.family_profiles.find({"owner_id": user["_id"]}).sort("created_at", 1):
        by_day, _, _ = await adherence_for(db, user["_id"], p["_id"], window, now)
        totals = totals_of(by_day)
        due = sum(totals.values())
        rows.append(
            FamilyRow(
                profile_id=str(p["_id"]), name=p["name"], relation=p["relation"], due=due,
                adherence_percent=percent(totals["taken"], due), **totals,
            )
        )
    return FamilyReportOut(
        period=period, from_date=window[0], to_date=window[-1], profiles=rows, note=NOTES[0]
    )


@router.get("/pdf")
async def report_pdf(
    profile_id: str,
    period: str = Query(default="weekly", pattern=PERIOD_PATTERN),
    tz: str = DEFAULT_TZ,
    user: dict = Depends(get_current_user),
):
    profile = await get_owned_profile(profile_id, user)
    report = await make_report(user, profile, period, zone_or_422(tz))
    pdf = await run_in_threadpool(build_pdf, report.model_dump())
    await get_db().audit_logs.insert_one(
        {
            "owner_id": user["_id"],
            "action": "report_pdf",
            "profile_id": profile["_id"],
            "at": dt.datetime.now(dt.timezone.utc),
        }
    )
    filename = f"aushadhi-{period}-report-{report.to_date.isoformat()}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

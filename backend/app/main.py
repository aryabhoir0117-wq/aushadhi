from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db
from app.config import settings
from app.routers import (
    assistant,
    auth,
    cabinet,
    family,
    history,
    interactions,
    inventory,
    medicine_scanner,
    medicines,
    notifications,
    prescriptions,
    reports,
    schedules,
    users,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.close()


def allowed_origins():
    raw = settings.cors_origins.strip()
    if raw == "*":
        return ["*"]
    origins = [
        settings.frontend_origin,
        "capacitor://localhost",
        "https://localhost",
        "http://localhost",
    ]
    return origins + [o.strip() for o in raw.split(",") if o.strip()]


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# The app sends a bearer token in a header (no cookies), so credentials are not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(family.router)
app.include_router(prescriptions.router)
app.include_router(medicines.router)
app.include_router(medicine_scanner.router)
app.include_router(assistant.router)
app.include_router(cabinet.router)
app.include_router(schedules.router)
app.include_router(interactions.router)
app.include_router(inventory.router)
app.include_router(history.router)
app.include_router(notifications.router)
app.include_router(reports.router)


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "database": "connected"}

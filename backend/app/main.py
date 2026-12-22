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
    prescriptions,
    schedules,
    users,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# The Android app (Capacitor) calls the API from these origins.
ALLOWED_ORIGINS = [
    settings.frontend_origin,
    "capacitor://localhost",
    "https://localhost",
    "http://localhost",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "database": "connected"}

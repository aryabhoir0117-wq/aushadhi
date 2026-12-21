from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db
from app.config import settings
from app.routers import (
    assistant,
    auth,
    family,
    medicine_scanner,
    medicines,
    prescriptions,
    users,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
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


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "database": "connected"}

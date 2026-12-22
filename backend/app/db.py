from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

client: AsyncIOMotorClient | None = None


async def connect():
    global client
    client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    await client.admin.command("ping")
    db = client[settings.mongodb_db]
    await db.users.create_index("email", unique=True)
    await db.family_profiles.create_index("owner_id")
    await db.prescriptions.create_index([("owner_id", 1), ("profile_id", 1)])
    await db.medicine_scans.create_index([("owner_id", 1), ("profile_id", 1)])
    await db.medicine_favourites.create_index(
        [("owner_id", 1), ("medicine_id", 1)], unique=True
    )
    await db.medicines.create_index("barcodes")
    await db.user_medicines.create_index([("owner_id", 1), ("profile_id", 1), ("status", 1)])
    await db.medication_schedules.create_index([("owner_id", 1), ("profile_id", 1)])
    await db.medication_logs.create_index(
        [("schedule_id", 1), ("date", 1), ("time", 1)], unique=True
    )
    await db.medication_logs.create_index([("owner_id", 1), ("profile_id", 1), ("date", 1)])
    await db.inventory_events.create_index([("cabinet_id", 1), ("created_at", -1)])
    await db.interactions.create_index("medicines")
    await db.audit_logs.create_index([("owner_id", 1), ("at", -1)])
    await db.notifications.create_index([("owner_id", 1), ("key", 1)], unique=True)
    await db.notifications.create_index(
        [("owner_id", 1), ("profile_id", 1), ("read", 1), ("created_at", -1)]
    )
    await db.devices.create_index("token", unique=True)
    await db.devices.create_index("owner_id")


async def close():
    if client is not None:
        client.close()


def get_db():
    return client[settings.mongodb_db]

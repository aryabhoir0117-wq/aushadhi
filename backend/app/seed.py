import asyncio

from app import db
from app.seed_data import MEDICINES


async def main():
    await db.connect()
    database = db.get_db()
    for med in MEDICINES:
        doc = dict(med)
        medicine_id = doc.pop("_id")
        await database.medicines.update_one(
            {"_id": medicine_id},
            {"$set": doc, "$setOnInsert": {"barcodes": []}},
            upsert=True,
        )
    print(f"Seeded {len(MEDICINES)} medicines")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())

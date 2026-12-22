import asyncio

from app import db
from app.seed_data import MEDICINES
from app.seed_interactions import INTERACTIONS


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
    for item in INTERACTIONS:
        doc = dict(item)
        interaction_id = doc.pop("_id")
        await database.interactions.update_one(
            {"_id": interaction_id}, {"$set": doc}, upsert=True
        )
    print(f"Seeded {len(MEDICINES)} medicines and {len(INTERACTIONS)} interaction records")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())

"""
Module: scripts.seed_categories
Purpose: Seed the categories table with the standard ElectroMart product taxonomy
Part of: scripts

Run: python scripts/seed_categories.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import select

from shared.models.component import Category

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://em_user:devpassword@localhost:5432/electromart"
)

CATEGORIES = [
    # (slug, name, parent_slug, sort_order)
    ("microcontrollers", "Microcontrollers", None, 1),
    ("arduino", "Arduino Compatible", "microcontrollers", 1),
    ("esp", "ESP Series (WiFi/BT)", "microcontrollers", 2),
    ("raspberry-pi", "Raspberry Pi", "microcontrollers", 3),
    ("sensors", "Sensors", None, 2),
    ("distance-sensors", "Distance Sensors", "sensors", 1),
    ("temperature-sensors", "Temperature & Humidity", "sensors", 2),
    ("motion-sensors", "Motion & Gesture", "sensors", 3),
    ("gas-sensors", "Gas & Air Quality", "sensors", 4),
    ("motors-drivers", "Motors & Drivers", None, 3),
    ("dc-motors", "DC Motors", "motors-drivers", 1),
    ("servo-motors", "Servo Motors", "motors-drivers", 2),
    ("stepper-motors", "Stepper Motors", "motors-drivers", 3),
    ("motor-drivers", "Motor Driver Modules", "motors-drivers", 4),
    ("displays", "Displays", None, 4),
    ("lcd-displays", "LCD Displays", "displays", 1),
    ("oled-displays", "OLED Displays", "displays", 2),
    ("communication", "Communication Modules", None, 5),
    ("bluetooth", "Bluetooth", "communication", 1),
    ("wifi", "WiFi Modules", "communication", 2),
    ("rf-modules", "RF / LoRa", "communication", 3),
    ("power", "Power Supplies & Batteries", None, 6),
    ("development-tools", "Development Tools", None, 7),
    ("jumper-wires", "Jumper Wires & Breadboards", "development-tools", 1),
    ("resistors-caps", "Resistors, Capacitors & LEDs", "development-tools", 2),
]


async def seed():
    engine = create_async_engine(DATABASE_URL, echo=False)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with SessionLocal() as db:
        # Build slug → id map for parent lookup
        slug_to_id: dict[str, str] = {}

        for slug, name, parent_slug, sort_order in CATEGORIES:
            # Skip if already exists
            result = await db.execute(select(Category).where(Category.slug == slug))
            existing = result.scalar_one_or_none()
            if existing:
                slug_to_id[slug] = str(existing.id)
                print(f"  skip (exists): {slug}")
                continue

            parent_id = slug_to_id.get(parent_slug) if parent_slug else None
            cat = Category(
                slug=slug,
                name=name,
                parent_id=parent_id,
                sort_order=sort_order,
            )
            db.add(cat)
            await db.flush()
            slug_to_id[slug] = str(cat.id)
            print(f"  created: {slug}")

        await db.commit()
        print(f"\nDone. {len(CATEGORIES)} categories processed.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())

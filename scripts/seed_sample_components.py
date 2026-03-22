"""
Module: scripts.seed_sample_components
Purpose: Seed 10 real components as test/demo data for local development
Part of: scripts

Run: python scripts/seed_sample_components.py
Prerequisite: Run seed_categories.py first
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import select

from shared.models.component import Category, Component, ComponentSpec

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://em_user:devpassword@localhost:5432/electromart"
)

COMPONENTS = [
    {
        "sku": "ARD-UNO-R3",
        "name": "Arduino UNO R3",
        "category_slug": "arduino",
        "brand": "Arduino",
        "short_desc": "The classic 8-bit AVR microcontroller board — perfect for beginners.",
        "unit_price_vnd": 145000,
        "stock_qty": 50,
        "low_stock_threshold": 10,
        "tags": ["arduino", "avr", "atmega328p", "beginner"],
        "specs": [
            ("microcontroller", "ATmega328P", None),
            ("operating_voltage", "5V", "V"),
            ("digital_pins", "14", "pins"),
            ("analog_pins", "6", "pins"),
            ("flash_memory", "32", "KB"),
            ("clock_speed", "16", "MHz"),
        ]
    },
    {
        "sku": "ESP32-DEVKIT-V1",
        "name": "ESP32 Development Kit V1",
        "category_slug": "esp",
        "brand": "Espressif",
        "short_desc": "Dual-core 240MHz WiFi+Bluetooth MCU board — the workhorse of IoT projects.",
        "unit_price_vnd": 185000,
        "stock_qty": 47,
        "low_stock_threshold": 10,
        "tags": ["esp32", "wifi", "bluetooth", "iot", "dual-core"],
        "specs": [
            ("cpu", "Xtensa LX6 dual-core 240MHz", None),
            ("flash", "4", "MB"),
            ("sram", "520", "KB"),
            ("wifi", "802.11 b/g/n 2.4GHz", None),
            ("bluetooth", "BT 4.2 + BLE", None),
            ("gpio_pins", "30", "pins"),
        ]
    },
    {
        "sku": "HC-SR04",
        "name": "HC-SR04 Ultrasonic Distance Sensor",
        "category_slug": "distance-sensors",
        "brand": "Generic",
        "short_desc": "Non-contact distance measurement 2cm–400cm using ultrasonic sound.",
        "unit_price_vnd": 45000,
        "stock_qty": 3,
        "low_stock_threshold": 10,
        "tags": ["ultrasonic", "distance", "sensor", "arduino-compatible"],
        "specs": [
            ("supply_voltage", "5V", "V"),
            ("range", "2–400", "cm"),
            ("accuracy", "±3", "mm"),
            ("frequency", "40", "kHz"),
            ("trigger_pin", "10µs pulse", None),
        ]
    },
    {
        "sku": "L298N-MOD",
        "name": "L298N Motor Driver Module",
        "category_slug": "motor-drivers",
        "brand": "Generic",
        "short_desc": "Dual H-bridge motor driver for 2 DC motors or 1 stepper — up to 2A/channel.",
        "unit_price_vnd": 55000,
        "stock_qty": 1,
        "low_stock_threshold": 5,
        "tags": ["motor-driver", "l298n", "h-bridge", "dc-motor", "stepper"],
        "specs": [
            ("driver_ic", "L298N", None),
            ("max_voltage", "46", "V"),
            ("max_current", "2", "A/channel"),
            ("logic_voltage", "5V", "V"),
            ("channels", "2", None),
        ]
    },
    {
        "sku": "DHT22-MOD",
        "name": "DHT22 Temperature & Humidity Sensor Module",
        "category_slug": "temperature-sensors",
        "brand": "Generic",
        "short_desc": "Accurate digital temperature (-40 to 80°C) and humidity (0–100% RH) sensor.",
        "unit_price_vnd": 65000,
        "stock_qty": 25,
        "low_stock_threshold": 5,
        "tags": ["dht22", "temperature", "humidity", "sensor"],
        "specs": [
            ("supply_voltage", "3.3–5V", "V"),
            ("temperature_range", "-40 to 80", "°C"),
            ("humidity_range", "0–100", "% RH"),
            ("accuracy_temp", "±0.5", "°C"),
            ("accuracy_hum", "±2–5", "% RH"),
            ("interface", "Single-wire digital", None),
        ]
    },
    {
        "sku": "OLED-096-I2C",
        "name": "0.96\" OLED Display Module (I2C, 128x64)",
        "category_slug": "oled-displays",
        "brand": "Generic",
        "short_desc": "Compact 128x64 monochrome OLED display over I2C — great for Arduino projects.",
        "unit_price_vnd": 75000,
        "stock_qty": 30,
        "low_stock_threshold": 8,
        "tags": ["oled", "display", "i2c", "128x64", "ssd1306"],
        "specs": [
            ("driver", "SSD1306", None),
            ("resolution", "128x64", "px"),
            ("interface", "I2C (addr 0x3C)", None),
            ("supply_voltage", "3.3–5V", "V"),
            ("display_size", "0.96", "inches"),
        ]
    },
    {
        "sku": "TCRT5000-MOD",
        "name": "TCRT5000 IR Line Sensor Module",
        "category_slug": "distance-sensors",
        "brand": "Generic",
        "short_desc": "Reflective IR sensor for line-following robots. Digital + analog output.",
        "unit_price_vnd": 18000,
        "stock_qty": 80,
        "low_stock_threshold": 15,
        "tags": ["ir-sensor", "line-sensor", "tcrt5000", "robot"],
        "specs": [
            ("supply_voltage", "3.3–5V", "V"),
            ("detection_range", "1–25", "mm"),
            ("output", "Digital + Analog", None),
            ("wavelength", "950", "nm"),
        ]
    },
    {
        "sku": "SG90-SERVO",
        "name": "SG90 Mini Servo Motor",
        "category_slug": "servo-motors",
        "brand": "Tower Pro",
        "short_desc": "9g micro servo with 180° rotation — perfect for arms, grippers, and camera gimbals.",
        "unit_price_vnd": 35000,
        "stock_qty": 40,
        "low_stock_threshold": 10,
        "tags": ["servo", "sg90", "9g", "micro-servo"],
        "specs": [
            ("torque", "1.8", "kg·cm"),
            ("speed", "0.1s/60°", None),
            ("supply_voltage", "4.8–6V", "V"),
            ("rotation", "0–180", "degrees"),
            ("weight", "9", "g"),
        ]
    },
    {
        "sku": "RPI-PICO",
        "name": "Raspberry Pi Pico",
        "category_slug": "raspberry-pi",
        "brand": "Raspberry Pi Foundation",
        "short_desc": "RP2040 microcontroller board — MicroPython or C++ — $4 in the US, priced for VN market.",
        "unit_price_vnd": 95000,
        "stock_qty": 20,
        "low_stock_threshold": 8,
        "tags": ["raspberry-pi", "rp2040", "micropython", "pico"],
        "specs": [
            ("microcontroller", "RP2040 dual-core ARM Cortex M0+", None),
            ("clock_speed", "133", "MHz"),
            ("flash", "2", "MB"),
            ("sram", "264", "KB"),
            ("gpio_pins", "26", "pins"),
            ("adc", "3 x 12-bit", None),
        ]
    },
    {
        "sku": "NEO6M-GPS",
        "name": "NEO-6M GPS Module",
        "category_slug": "communication",
        "brand": "u-blox",
        "short_desc": "GPS receiver with ceramic antenna — UART interface, 1Hz update rate.",
        "unit_price_vnd": 125000,
        "stock_qty": 15,
        "low_stock_threshold": 5,
        "tags": ["gps", "neo-6m", "uart", "navigation", "location"],
        "specs": [
            ("receiver", "u-blox NEO-6M", None),
            ("channels", "50", None),
            ("update_rate", "1", "Hz"),
            ("supply_voltage", "3.3–5V", "V"),
            ("interface", "UART TTL 9600 baud", None),
            ("accuracy", "2.5m", "CEP"),
        ]
    },
]


async def seed():
    engine = create_async_engine(DATABASE_URL, echo=False)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with SessionLocal() as db:
        # Build category slug → id map
        result = await db.execute(select(Category))
        categories = {c.slug: c.id for c in result.scalars().all()}

        for comp_data in COMPONENTS:
            # Check if already exists
            result = await db.execute(
                select(Component).where(Component.sku == comp_data["sku"])
            )
            if result.scalar_one_or_none():
                print(f"  skip (exists): {comp_data['sku']}")
                continue

            category_id = categories.get(comp_data["category_slug"])
            if not category_id:
                print(f"  ERROR: category '{comp_data['category_slug']}' not found for {comp_data['sku']}")
                continue

            component = Component(
                sku=comp_data["sku"],
                name=comp_data["name"],
                category_id=category_id,
                brand=comp_data.get("brand"),
                short_desc=comp_data.get("short_desc"),
                unit_price_vnd=comp_data["unit_price_vnd"],
                stock_qty=comp_data["stock_qty"],
                low_stock_threshold=comp_data["low_stock_threshold"],
                tags=comp_data.get("tags", []),
                is_active=True,
            )
            db.add(component)
            await db.flush()

            for spec_key, spec_value, unit in comp_data.get("specs", []):
                spec = ComponentSpec(
                    component_id=component.id,
                    spec_key=spec_key,
                    spec_value=spec_value,
                    unit=unit,
                )
                db.add(spec)

            print(f"  created: {comp_data['sku']} — {comp_data['name']}")

        await db.commit()
        print(f"\nDone. {len(COMPONENTS)} components processed.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())

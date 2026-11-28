"""Relational SQLite warehouse (supply_chain.db) seeder for Supply Chain Inventory Studio."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import List, Tuple

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "supply_chain.db"

SUPPLIERS: List[Tuple[str, str, str, int, float, float, float]] = [
    ("SUP-01", "Apex Semiconductor", "APAC", 10, 12.4, 2.8, 0.91),
    ("SUP-02", "Nordic Precision Logistics", "EMEA", 14, 17.5, 4.2, 0.84),
    ("SUP-03", "Pacific Packaging Corp", "NA", 6, 6.8, 1.1, 0.97),
    ("SUP-04", "CryoTech Cold-Chain", "EMEA", 12, 16.2, 3.9, 0.82),
    ("SUP-05", "Bharat Industrial Components", "India", 8, 9.5, 2.0, 0.93),
]

# (sku_id, sku_code, sku_name, category, unit_cost, unit_price, holding_rate, supplier_id, base_demand, cv_profile, stock_profile)
SKU_CATALOG: List[Tuple[str, str, str, str, float, float, float, str, float, str, str]] = [
    # Class A — High revenue, steady (AX) & volatile (AZ)
    ("SKU-001", "EL-901", "AI Edge Compute Module", "Electronics", 420.0, 690.0, 0.24, "SUP-01", 48.0, "X", "healthy"),
    ("SKU-002", "EL-902", "NVMe Enterprise Array", "Electronics", 310.0, 520.0, 0.22, "SUP-01", 55.0, "X", "stockout_risk"),
    ("SKU-003", "CC-401", "Cryo Sensor Telemetry Unit", "Cold-Chain Modules", 540.0, 880.0, 0.28, "SUP-04", 26.0, "Z", "stockout_risk"),
    ("SKU-004", "IS-301", "LiDAR Warehouse Scanner", "Industrial Sensors", 380.0, 610.0, 0.23, "SUP-02", 34.0, "Y", "healthy"),
    ("SKU-005", "EL-903", "PoE+ Industrial Switch", "Electronics", 260.0, 440.0, 0.21, "SUP-01", 42.0, "Y", "stockout_risk"),
    ("SKU-006", "CC-402", "Phase-Change Thermal Pack", "Cold-Chain Modules", 185.0, 315.0, 0.26, "SUP-04", 52.0, "Z", "stockout_risk"),
    # Class B — Mid revenue
    ("SKU-007", "IS-302", "RFID Pallet Gate Reader", "Industrial Sensors", 210.0, 355.0, 0.22, "SUP-02", 24.0, "Y", "healthy"),
    ("SKU-008", "IS-303", "Ultrasonic Level Probe", "Industrial Sensors", 145.0, 245.0, 0.20, "SUP-05", 30.0, "X", "healthy"),
    ("SKU-009", "PK-201", "Anti-Static ESD Crate", "Packaging", 42.0, 74.0, 0.18, "SUP-03", 95.0, "X", "healthy"),
    ("SKU-010", "CC-403", "Insulated Bio-Shipper XL", "Cold-Chain Modules", 160.0, 265.0, 0.25, "SUP-04", 22.0, "Z", "dead_stock"),
    ("SKU-011", "EL-904", "LoRaWAN Gateway Pro", "Electronics", 175.0, 295.0, 0.22, "SUP-05", 20.0, "Y", "healthy"),
    ("SKU-012", "PK-202", "Tamper-Evident Smart Seal", "Packaging", 18.0, 34.0, 0.19, "SUP-03", 140.0, "X", "healthy"),
    ("SKU-013", "IS-304", "Vibration Diagnostics Node", "Industrial Sensors", 130.0, 215.0, 0.21, "SUP-02", 18.0, "Z", "dead_stock"),
    ("SKU-014", "EL-905", "DIN-Rail 48V Power Supply", "Electronics", 95.0, 165.0, 0.20, "SUP-05", 25.0, "Y", "healthy"),
    # Class C — Long-tail & dead-stock heavy
    ("SKU-015", "PK-203", "Recycled Kraft Void Fill", "Packaging", 12.0, 22.0, 0.17, "SUP-03", 65.0, "X", "healthy"),
    ("SKU-016", "PK-204", "Moisture Barrier Foil Roll", "Packaging", 28.0, 48.0, 0.20, "SUP-03", 24.0, "Y", "dead_stock"),
    ("SKU-017", "IS-305", "Legacy RS-485 Adapter", "Industrial Sensors", 54.0, 88.0, 0.24, "SUP-02", 8.0, "Z", "dead_stock"),
    ("SKU-018", "CC-404", "Dry-Ice Telemetry Logger", "Cold-Chain Modules", 68.0, 112.0, 0.25, "SUP-04", 9.0, "Z", "dead_stock"),
    ("SKU-019", "EL-906", "Cat6A Armored Patch 10m", "Electronics", 22.0, 39.0, 0.18, "SUP-05", 26.0, "Y", "healthy"),
    ("SKU-020", "PK-205", "Heavy-Duty Pallet Wrap", "Packaging", 19.0, 33.0, 0.18, "SUP-03", 32.0, "X", "healthy"),
    ("SKU-021", "IS-306", "Optical Barcode Mount", "Industrial Sensors", 35.0, 58.0, 0.22, "SUP-05", 10.0, "Z", "dead_stock"),
    ("SKU-022", "CC-405", "Glycol Buffer Cartridge", "Cold-Chain Modules", 44.0, 72.0, 0.24, "SUP-04", 11.0, "Z", "stockout_risk"),
    ("SKU-023", "EL-907", "USB-C Ruggedized Hub", "Electronics", 48.0, 79.0, 0.21, "SUP-01", 12.0, "Y", "dead_stock"),
    ("SKU-024", "PK-206", "Thermal Label Ribbon 4x6", "Packaging", 9.0, 17.0, 0.16, "SUP-03", 40.0, "X", "healthy"),
]


def ensure_warehouse_seeded(db_path: Path = DEFAULT_DB_PATH, seed: int = 42) -> Path:
    """Create and seed supply_chain.db with dim_skus, dim_suppliers, fct_daily_inventory, fct_purchase_orders."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS dim_suppliers (
                supplier_id TEXT PRIMARY KEY,
                supplier_name TEXT NOT NULL,
                region TEXT NOT NULL,
                quoted_lead_time_days INTEGER NOT NULL,
                actual_avg_lead_time_days REAL NOT NULL,
                lead_time_std_days REAL NOT NULL,
                on_time_rate REAL NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS dim_skus (
                sku_id TEXT PRIMARY KEY,
                sku_code TEXT NOT NULL,
                sku_name TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_cost REAL NOT NULL,
                unit_price REAL NOT NULL,
                holding_cost_rate REAL NOT NULL,
                supplier_id TEXT NOT NULL,
                FOREIGN KEY (supplier_id) REFERENCES dim_suppliers(supplier_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS fct_daily_inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_date TEXT NOT NULL,
                sku_id TEXT NOT NULL,
                on_hand_qty INTEGER NOT NULL,
                daily_demand_qty INTEGER NOT NULL,
                stockout_units INTEGER NOT NULL,
                dead_stock_units INTEGER NOT NULL,
                holding_cost_usd REAL NOT NULL,
                lost_margin_usd REAL NOT NULL,
                FOREIGN KEY (sku_id) REFERENCES dim_skus(sku_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS fct_purchase_orders (
                po_id TEXT PRIMARY KEY,
                sku_id TEXT NOT NULL,
                supplier_id TEXT NOT NULL,
                order_date TEXT NOT NULL,
                expected_delivery_date TEXT NOT NULL,
                actual_delivery_date TEXT NOT NULL,
                order_qty INTEGER NOT NULL,
                unit_cost REAL NOT NULL,
                po_status TEXT NOT NULL,
                lead_time_days INTEGER NOT NULL,
                FOREIGN KEY (sku_id) REFERENCES dim_skus(sku_id),
                FOREIGN KEY (supplier_id) REFERENCES dim_suppliers(supplier_id)
            )
            """
        )

        if cur.execute("SELECT COUNT(*) FROM dim_suppliers").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO dim_suppliers VALUES (?, ?, ?, ?, ?, ?, ?)",
                SUPPLIERS,
            )

        if cur.execute("SELECT COUNT(*) FROM dim_skus").fetchone()[0] == 0:
            sku_rows = [
                (s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7])
                for s in SKU_CATALOG
            ]
            cur.executemany(
                "INSERT INTO dim_skus VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                sku_rows,
            )

        if cur.execute("SELECT COUNT(*) FROM fct_daily_inventory").fetchone()[0] == 0:
            rng = np.random.default_rng(seed)
            end_date = date(2026, 11, 28)
            start_date = end_date - timedelta(days=89)
            inv_rows = []

            cv_sigma_map = {"X": 0.15, "Y": 0.38, "Z": 0.72}
            for s in SKU_CATALOG:
                (
                    sku_id, _, _, _, unit_cost, unit_price, holding_rate,
                    _, base_demand, cv_prof, stock_prof,
                ) = s
                unit_margin = unit_price - unit_cost
                daily_hold_rate = holding_rate / 365.0
                sigma = base_demand * cv_sigma_map[cv_prof]

                for day_offset in range(90):
                    snap_date = (start_date + timedelta(days=day_offset)).isoformat()
                    demand = max(1, int(round(rng.normal(base_demand, sigma))))

                    if stock_prof == "stockout_risk":
                        # Lean buffer -> periodic stockouts
                        on_hand = max(0, int(round(base_demand * rng.uniform(2.5, 6.5))))
                        stockout = max(0, int(round(demand * 0.22))) if day_offset % 5 == 0 else 0
                        dead_units = 0
                    elif stock_prof == "dead_stock":
                        # Overstocked slow-mover -> high dead-stock holding cost
                        on_hand = int(round(base_demand * rng.uniform(75.0, 110.0)))
                        stockout = 0
                        dead_units = max(0, int(round(on_hand * 0.65)))
                    else:
                        on_hand = int(round(base_demand * rng.uniform(14.0, 22.0)))
                        stockout = 0
                        dead_units = 0

                    holding_cost = round(on_hand * unit_cost * daily_hold_rate, 2)
                    lost_margin = round(stockout * unit_margin, 2)
                    inv_rows.append(
                        (
                            snap_date,
                            sku_id,
                            on_hand,
                            demand,
                            stockout,
                            dead_units,
                            holding_cost,
                            lost_margin,
                        )
                    )

            cur.executemany(
                """
                INSERT INTO fct_daily_inventory (
                    snapshot_date, sku_id, on_hand_qty, daily_demand_qty,
                    stockout_units, dead_stock_units, holding_cost_usd, lost_margin_usd
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                inv_rows,
            )

        if cur.execute("SELECT COUNT(*) FROM fct_purchase_orders").fetchone()[0] == 0:
            rng = np.random.default_rng(seed + 1)
            sup_map = {sup[0]: sup for sup in SUPPLIERS}
            po_rows = []
            base_po_date = date(2026, 9, 1)
            for idx in range(1, 121):
                sku = SKU_CATALOG[(idx - 1) % len(SKU_CATALOG)]
                sku_id, _, _, _, unit_cost, _, _, sup_id, base_demand, _, _ = sku
                _, _, _, quoted_lt, actual_avg_lt, lt_std, _ = sup_map[sup_id]

                o_date = base_po_date + timedelta(days=(idx * 2) % 85)
                exp_date = o_date + timedelta(days=quoted_lt)
                actual_lt = max(2, int(round(rng.normal(actual_avg_lt, lt_std))))
                act_date = o_date + timedelta(days=actual_lt)
                order_qty = int(round(base_demand * quoted_lt * rng.uniform(0.9, 1.3)))
                status = "Delayed" if actual_lt > quoted_lt else "On-Time"
                po_rows.append(
                    (
                        f"PO-{2026000 + idx}",
                        sku_id,
                        sup_id,
                        o_date.isoformat(),
                        exp_date.isoformat(),
                        act_date.isoformat(),
                        order_qty,
                        unit_cost,
                        status,
                        actual_lt,
                    )
                )

            cur.executemany(
                """
                INSERT INTO fct_purchase_orders (
                    po_id, sku_id, supplier_id, order_date, expected_delivery_date,
                    actual_delivery_date, order_qty, unit_cost, po_status, lead_time_days
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                po_rows,
            )

        conn.commit()
    finally:
        conn.close()
    return db_path

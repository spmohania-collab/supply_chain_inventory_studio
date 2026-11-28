"""Unit & integration tests for Supply Chain & Inventory Optimization Studio."""

from __future__ import annotations

import io
import sqlite3
import sys
import unittest
import zipfile
from pathlib import Path

import openpyxl

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics import (  # noqa: E402
    fetch_abc_xyz_matrix,
    fetch_working_capital_waterfall,
    simulate_safety_stock_and_rop,
)
from src.exporter import build_excel_report_bytes, build_powerbi_star_schema_zip  # noqa: E402
from src.warehouse import DEFAULT_DB_PATH, ensure_warehouse_seeded  # noqa: E402


class TestSupplyChainInventoryStudio(unittest.TestCase):
    def test_warehouse_star_schema_seeded(self) -> None:
        db_path = ensure_warehouse_seeded(DEFAULT_DB_PATH)
        conn = sqlite3.connect(str(db_path))
        try:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            self.assertTrue(
                {"dim_skus", "dim_suppliers", "fct_daily_inventory", "fct_purchase_orders"}.issubset(tables)
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dim_skus").fetchone()[0], 24)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dim_suppliers").fetchone()[0], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fct_daily_inventory").fetchone()[0], 2160)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fct_purchase_orders").fetchone()[0], 120)
        finally:
            conn.close()

    def test_abc_xyz_matrix_sql_window_functions(self) -> None:
        df, sql = fetch_abc_xyz_matrix(DEFAULT_DB_PATH)
        self.assertIn("OVER (", sql)
        self.assertEqual(len(df), 24)
        self.assertTrue(set(df["abc_class"]).issubset({"A", "B", "C"}))
        self.assertTrue(set(df["xyz_class"]).issubset({"X", "Y", "Z"}))
        self.assertTrue((df["cv"] > 0).all())

    def test_safety_stock_rop_simulator_increases_with_delay(self) -> None:
        base_df = simulate_safety_stock_and_rop(
            DEFAULT_DB_PATH, service_level="95%", lead_time_delay_days=0, demand_multiplier=1.0
        )
        delayed_df = simulate_safety_stock_and_rop(
            DEFAULT_DB_PATH, service_level="95%", lead_time_delay_days=7, demand_multiplier=1.0
        )
        self.assertTrue((delayed_df["simulated_rop"] > base_df["simulated_rop"]).all())
        self.assertTrue((delayed_df["simulated_safety_stock"] >= base_df["simulated_safety_stock"]).all())

    def test_working_capital_waterfall_reconciles(self) -> None:
        summary, df = fetch_working_capital_waterfall(DEFAULT_DB_PATH)
        self.assertEqual(len(df), 24)
        expected_net = round(
            summary["gross_inventory_value"]
            - summary["dead_stock_holding_cost"]
            - summary["lost_stockout_margin"],
            2,
        )
        self.assertAlmostEqual(summary["net_effective_value"], expected_net, places=2)
        self.assertGreater(summary["dead_stock_holding_cost"], 0.0)
        self.assertGreater(summary["lost_stockout_margin"], 0.0)

    def test_excel_and_powerbi_exports(self) -> None:
        abc_df, _ = fetch_abc_xyz_matrix(DEFAULT_DB_PATH)
        rop_df = simulate_safety_stock_and_rop(DEFAULT_DB_PATH)
        wc_summary, wc_df = fetch_working_capital_waterfall(DEFAULT_DB_PATH)

        xlsx_bytes = build_excel_report_bytes(abc_df, rop_df, wc_summary, wc_df)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        self.assertEqual(
            wb.sheetnames,
            ["Executive_Summary", "ABC_XYZ_Matrix", "Safety_Stock_ROP", "Working_Capital_Leakage"],
        )

        zip_bytes = build_powerbi_star_schema_zip(abc_df, DEFAULT_DB_PATH)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertEqual(
                names,
                {
                    "dim_skus.csv",
                    "dim_suppliers.csv",
                    "fct_daily_inventory.csv",
                    "fct_purchase_orders.csv",
                    "ABC_XYZ_Summary.csv",
                    "DAX_Measures_Reference.txt",
                },
            )


if __name__ == "__main__":
    unittest.main()

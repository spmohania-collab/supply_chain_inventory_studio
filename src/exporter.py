"""Automated Excel Workbook (openpyxl) & Power BI Star-Schema ZIP Bundle exporter."""

from __future__ import annotations

import io
import sqlite3
import zipfile
from pathlib import Path
from typing import Dict

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from src.warehouse import DEFAULT_DB_PATH, ensure_warehouse_seeded

DAX_MEASURES_TEXT = """// Power BI DAX Measures Reference — Supply Chain Inventory Studio
Total Inventory Value = SUMX(fct_daily_inventory, fct_daily_inventory[on_hand_qty] * RELATED(dim_skus[unit_cost]))
Total Daily Holding Cost = SUM(fct_daily_inventory[holding_cost_usd])
Dead Stock Holding Cost = CALCULATE(SUM(fct_daily_inventory[holding_cost_usd]), fct_daily_inventory[dead_stock_units] > 0)
Lost Stockout Margin = SUM(fct_daily_inventory[lost_margin_usd])
Total Cost Leakage = [Dead Stock Holding Cost] + [Lost Stockout Margin]
Fill Rate % = 1 - DIVIDE(SUM(fct_daily_inventory[stockout_units]), SUM(fct_daily_inventory[daily_demand_qty]) + SUM(fct_daily_inventory[stockout_units]), 0)
Supplier On-Time PO % = DIVIDE(CALCULATE(COUNTROWS(fct_purchase_orders), fct_purchase_orders[po_status] = "On-Time"), COUNTROWS(fct_purchase_orders), 0)
"""


def _write_styled_sheet(ws: openpyxl.worksheet.worksheet.Worksheet, df: pd.DataFrame) -> None:
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="F8FAFC", bold=True)

    headers = list(df.columns)
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row in df.itertuples(index=False, name=None):
        ws.append(list(row))

    for col_idx, col_name in enumerate(headers, start=1):
        max_len = max([len(str(col_name))] + [len(str(v)) for v in df.iloc[:, col_idx - 1].head(50)])
        ws.column_dimensions[get_column_letter(col_idx)].width = min(38, max(12, max_len + 4))


def build_excel_report_bytes(
    abc_df: pd.DataFrame,
    rop_df: pd.DataFrame,
    wc_summary: Dict[str, float],
    wc_df: pd.DataFrame,
) -> bytes:
    """Build a 4-tab formatted openpyxl Executive Supply Chain Workbook in memory."""
    wb = openpyxl.Workbook()

    ws_exec = wb.active
    ws_exec.title = "Executive_Summary"
    exec_df = pd.DataFrame(
        [
            {"Metric": "Gross Inventory Value ($)", "Value": wc_summary["gross_inventory_value"]},
            {"Metric": "Dead-Stock Capital Tied Up ($)", "Value": wc_summary["dead_stock_capital"]},
            {"Metric": "Dead-Stock Holding Cost (90d $)", "Value": wc_summary["dead_stock_holding_cost"]},
            {"Metric": "Lost Stockout Margin (90d $)", "Value": wc_summary["lost_stockout_margin"]},
            {"Metric": "Total Cost Leakage ($)", "Value": wc_summary["total_cost_leakage"]},
            {"Metric": "Net Effective Inventory Value ($)", "Value": wc_summary["net_effective_value"]},
            {"Metric": "SKUs at Stockout Risk", "Value": int((rop_df["status"] == "STOCKOUT RISK").sum())},
        ]
    )
    _write_styled_sheet(ws_exec, exec_df)

    ws_abc = wb.create_sheet("ABC_XYZ_Matrix")
    _write_styled_sheet(ws_abc, abc_df)

    ws_rop = wb.create_sheet("Safety_Stock_ROP")
    _write_styled_sheet(ws_rop, rop_df)

    ws_wc = wb.create_sheet("Working_Capital_Leakage")
    _write_styled_sheet(ws_wc, wc_df)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def build_powerbi_star_schema_zip(
    abc_df: pd.DataFrame,
    db_path: Path = DEFAULT_DB_PATH,
) -> bytes:
    """Export all 4 Star-Schema tables + ABC-XYZ summary + DAX Measures as a ZIP bundle."""
    ensure_warehouse_seeded(db_path)
    ro_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        tables = {
            "dim_skus.csv": pd.read_sql_query("SELECT * FROM dim_skus", conn),
            "dim_suppliers.csv": pd.read_sql_query("SELECT * FROM dim_suppliers", conn),
            "fct_daily_inventory.csv": pd.read_sql_query("SELECT * FROM fct_daily_inventory", conn),
            "fct_purchase_orders.csv": pd.read_sql_query("SELECT * FROM fct_purchase_orders", conn),
        }
    finally:
        conn.close()

    tables["ABC_XYZ_Summary.csv"] = abc_df

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, df in tables.items():
            zf.writestr(fname, df.to_csv(index=False))
        zf.writestr("DAX_Measures_Reference.txt", DAX_MEASURES_TEXT)
    buf.seek(0)
    return buf.getvalue()

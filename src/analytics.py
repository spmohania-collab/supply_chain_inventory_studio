"""SQL analytics engine for ABC-XYZ Matrix, Safety Stock & ROP Simulator, and Working Capital Waterfall."""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Dict, Tuple

import pandas as pd

from src.warehouse import DEFAULT_DB_PATH, ensure_warehouse_seeded

SERVICE_LEVEL_Z: Dict[str, float] = {
    "90%": 1.2816,
    "95%": 1.6449,
    "98%": 2.0537,
    "99%": 2.3263,
}


def fetch_abc_xyz_matrix(db_path: Path = DEFAULT_DB_PATH) -> Tuple[pd.DataFrame, str]:
    """
    Compute ABC-XYZ inventory classification using SQL window functions and
    Coefficient of Variation (CV = stddev_demand / avg_demand).
    """
    ensure_warehouse_seeded(db_path)
    sql = """
    WITH sku_stats AS (
        SELECT
            s.sku_id,
            s.sku_code,
            s.sku_name,
            s.category,
            s.unit_cost,
            s.unit_price,
            sup.supplier_name,
            AVG(f.daily_demand_qty) AS avg_daily_demand,
            SQRT(
                MAX(0.0, AVG(f.daily_demand_qty * f.daily_demand_qty) - AVG(f.daily_demand_qty) * AVG(f.daily_demand_qty))
            ) AS std_daily_demand,
            SUM(f.daily_demand_qty) * s.unit_price AS revenue_90d,
            AVG(f.on_hand_qty) AS avg_on_hand_qty,
            AVG(f.on_hand_qty) * s.unit_cost AS avg_inventory_value
        FROM fct_daily_inventory f
        INNER JOIN dim_skus s ON f.sku_id = s.sku_id
        INNER JOIN dim_suppliers sup ON s.supplier_id = sup.supplier_id
        GROUP BY s.sku_id, s.sku_code, s.sku_name, s.category, s.unit_cost, s.unit_price, sup.supplier_name
    ),
    pareto AS (
        SELECT
            *,
            std_daily_demand / NULLIF(avg_daily_demand, 0) AS cv,
            SUM(revenue_90d) OVER () AS total_revenue_90d,
            SUM(revenue_90d) OVER (
                ORDER BY revenue_90d DESC
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS cum_revenue_90d
        FROM sku_stats
    )
    SELECT
        sku_id,
        sku_code,
        sku_name,
        category,
        supplier_name,
        ROUND(avg_daily_demand, 2) AS avg_daily_demand,
        ROUND(std_daily_demand, 2) AS std_daily_demand,
        ROUND(cv, 3) AS cv,
        ROUND(revenue_90d, 2) AS revenue_90d,
        ROUND(cum_revenue_90d * 100.0 / NULLIF(total_revenue_90d, 0), 2) AS cum_revenue_pct,
        ROUND(avg_on_hand_qty, 1) AS avg_on_hand_qty,
        ROUND(avg_inventory_value, 2) AS avg_inventory_value,
        CASE
            WHEN (cum_revenue_90d * 100.0 / NULLIF(total_revenue_90d, 0)) <= 80.0 THEN 'A'
            WHEN (cum_revenue_90d * 100.0 / NULLIF(total_revenue_90d, 0)) <= 95.0 THEN 'B'
            ELSE 'C'
        END AS abc_class,
        CASE
            WHEN cv <= 0.25 THEN 'X'
            WHEN cv <= 0.55 THEN 'Y'
            ELSE 'Z'
        END AS xyz_class
    FROM pareto
    ORDER BY revenue_90d DESC
    """
    ro_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        df = pd.read_sql_query(sql, conn)
    finally:
        conn.close()
    df["abc_xyz"] = df["abc_class"] + df["xyz_class"]
    return df, sql


def simulate_safety_stock_and_rop(
    db_path: Path = DEFAULT_DB_PATH,
    service_level: str = "95%",
    lead_time_delay_days: int = 4,
    demand_multiplier: float = 1.0,
) -> pd.DataFrame:
    """
    Calculate optimal Safety Stock & Reorder Point (ROP) under supplier lead-time delays
    and demand variability:
      sigma_combined = sqrt(L_delayed * sigma_D^2 + D_bar^2 * sigma_L^2)
      Safety Stock   = z * sigma_combined
      ROP            = D_bar * L_delayed + Safety Stock
    """
    ensure_warehouse_seeded(db_path)
    z = SERVICE_LEVEL_Z.get(service_level, 1.6449)

    sql = """
    WITH latest_snap AS (
        SELECT MAX(snapshot_date) AS max_date FROM fct_daily_inventory
    ),
    demand_stats AS (
        SELECT
            sku_id,
            AVG(daily_demand_qty) AS avg_demand,
            SQRT(
                MAX(0.0, AVG(daily_demand_qty * daily_demand_qty) - AVG(daily_demand_qty) * AVG(daily_demand_qty))
            ) AS std_demand
        FROM fct_daily_inventory
        GROUP BY sku_id
    ),
    current_oh AS (
        SELECT f.sku_id, f.on_hand_qty AS current_on_hand
        FROM fct_daily_inventory f
        INNER JOIN latest_snap l ON f.snapshot_date = l.max_date
    )
    SELECT
        s.sku_id,
        s.sku_code,
        s.sku_name,
        s.category,
        s.unit_cost,
        sup.supplier_name,
        sup.quoted_lead_time_days,
        sup.actual_avg_lead_time_days,
        sup.lead_time_std_days,
        d.avg_demand,
        d.std_demand,
        c.current_on_hand
    FROM dim_skus s
    INNER JOIN dim_suppliers sup ON s.supplier_id = sup.supplier_id
    INNER JOIN demand_stats d ON s.sku_id = d.sku_id
    INNER JOIN current_oh c ON s.sku_id = c.sku_id
    ORDER BY (d.avg_demand * s.unit_cost) DESC
    """
    ro_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        df = pd.read_sql_query(sql, conn)
    finally:
        conn.close()

    rows = []
    for _, r in df.iterrows():
        d_bar = float(r["avg_demand"]) * demand_multiplier
        d_std = float(r["std_demand"]) * demand_multiplier
        l_base = float(r["actual_avg_lead_time_days"])
        l_delayed = l_base + float(lead_time_delay_days)
        l_std = float(r["lead_time_std_days"])
        unit_cost = float(r["unit_cost"])
        on_hand = int(r["current_on_hand"])

        sigma_base = math.sqrt(l_base * (d_std ** 2) + (d_bar ** 2) * (l_std ** 2))
        ss_base = math.ceil(z * sigma_base)
        rop_base = math.ceil(d_bar * l_base + ss_base)

        sigma_sim = math.sqrt(l_delayed * (d_std ** 2) + (d_bar ** 2) * (l_std ** 2))
        ss_sim = math.ceil(z * sigma_sim)
        rop_sim = math.ceil(d_bar * l_delayed + ss_sim)

        order_gap = max(0, rop_sim - on_hand)
        status = "STOCKOUT RISK" if on_hand < rop_sim else "HEALTHY"

        rows.append(
            {
                "sku_id": r["sku_id"],
                "sku_code": r["sku_code"],
                "sku_name": r["sku_name"],
                "category": r["category"],
                "supplier_name": r["supplier_name"],
                "avg_daily_demand": round(d_bar, 1),
                "baseline_lt_days": round(l_base, 1),
                "delayed_lt_days": round(l_delayed, 1),
                "current_on_hand": on_hand,
                "baseline_safety_stock": ss_base,
                "simulated_safety_stock": ss_sim,
                "baseline_rop": rop_base,
                "simulated_rop": rop_sim,
                "reorder_qty_needed": order_gap,
                "buffer_capital_usd": round(ss_sim * unit_cost, 2),
                "status": status,
            }
        )

    return pd.DataFrame(rows)


def fetch_working_capital_waterfall(db_path: Path = DEFAULT_DB_PATH) -> Tuple[Dict[str, float], pd.DataFrame]:
    """
    Quantify Gross Inventory Value, Dead-Stock Holding Cost, Lost Stockout Margin,
    and Net Effective Value from fct_daily_inventory + dim_skus.
    """
    ensure_warehouse_seeded(db_path)
    sql = """
    WITH latest_snap AS (
        SELECT MAX(snapshot_date) AS max_date FROM fct_daily_inventory
    ),
    current_val AS (
        SELECT
            f.sku_id,
            f.on_hand_qty * s.unit_cost AS current_inventory_value,
            f.dead_stock_units * s.unit_cost AS dead_stock_capital
        FROM fct_daily_inventory f
        INNER JOIN latest_snap l ON f.snapshot_date = l.max_date
        INNER JOIN dim_skus s ON f.sku_id = s.sku_id
    ),
    period_leakage AS (
        SELECT
            f.sku_id,
            SUM(CASE WHEN f.dead_stock_units > 0 THEN f.holding_cost_usd ELSE 0.0 END) AS dead_stock_holding_cost,
            SUM(f.holding_cost_usd) AS total_holding_cost,
            SUM(f.lost_margin_usd) AS lost_stockout_margin,
            SUM(f.stockout_units) AS total_stockout_units
        FROM fct_daily_inventory f
        GROUP BY f.sku_id
    )
    SELECT
        s.sku_id,
        s.sku_code,
        s.sku_name,
        s.category,
        ROUND(cv.current_inventory_value, 2) AS current_inventory_value,
        ROUND(cv.dead_stock_capital, 2) AS dead_stock_capital,
        ROUND(pl.dead_stock_holding_cost, 2) AS dead_stock_holding_cost,
        ROUND(pl.total_holding_cost, 2) AS total_holding_cost,
        ROUND(pl.lost_stockout_margin, 2) AS lost_stockout_margin,
        pl.total_stockout_units,
        ROUND(pl.dead_stock_holding_cost + pl.lost_stockout_margin, 2) AS total_cost_leakage
    FROM dim_skus s
    INNER JOIN current_val cv ON s.sku_id = cv.sku_id
    INNER JOIN period_leakage pl ON s.sku_id = pl.sku_id
    ORDER BY total_cost_leakage DESC
    """
    ro_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        sku_df = pd.read_sql_query(sql, conn)
    finally:
        conn.close()

    gross_inv = float(sku_df["current_inventory_value"].sum())
    dead_hold = float(sku_df["dead_stock_holding_cost"].sum())
    lost_margin = float(sku_df["lost_stockout_margin"].sum())
    dead_capital = float(sku_df["dead_stock_capital"].sum())
    net_effective = gross_inv - dead_hold - lost_margin

    summary = {
        "gross_inventory_value": round(gross_inv, 2),
        "dead_stock_capital": round(dead_capital, 2),
        "dead_stock_holding_cost": round(dead_hold, 2),
        "lost_stockout_margin": round(lost_margin, 2),
        "total_cost_leakage": round(dead_hold + lost_margin, 2),
        "net_effective_value": round(net_effective, 2),
    }
    return summary, sku_df

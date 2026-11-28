"""Supply Chain & Inventory Optimization Studio — Streamlit Application (Port 8517)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    SERVICE_LEVEL_Z,
    fetch_abc_xyz_matrix,
    fetch_working_capital_waterfall,
    simulate_safety_stock_and_rop,
)
from src.exporter import build_excel_report_bytes, build_powerbi_star_schema_zip
from src.warehouse import DEFAULT_DB_PATH, ensure_warehouse_seeded

st.set_page_config(
    page_title="Supply Chain & Inventory Optimization Studio",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _fmt_currency(val: float) -> str:
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1_000_000:
        return f"{sign}${abs_v / 1_000_000:,.2f}M"
    if abs_v >= 1_000:
        return f"{sign}${abs_v / 1_000:,.1f}K"
    return f"{sign}${abs_v:,.0f}"


def main() -> None:
    ensure_warehouse_seeded(DEFAULT_DB_PATH)

    abc_df, abc_sql = fetch_abc_xyz_matrix(DEFAULT_DB_PATH)
    wc_summary, wc_df = fetch_working_capital_waterfall(DEFAULT_DB_PATH)

    with st.sidebar:
        st.title("📦 Supply Chain Controls")
        st.caption(f"Warehouse: `{DEFAULT_DB_PATH.name}` (24 SKUs · 5 Suppliers · 90d)")

        st.subheader("1. ROP & Safety Stock Simulator")
        service_level = st.select_slider(
            "Target Service Level (z-score)",
            options=list(SERVICE_LEVEL_Z.keys()),
            value="95%",
        )
        lead_time_delay = st.slider(
            "Supplier Lead-Time Delay Shock (Days)",
            min_value=0,
            max_value=14,
            value=4,
        )
        demand_mult = st.slider(
            "Demand Surge Multiplier",
            min_value=0.8,
            max_value=1.5,
            value=1.0,
            step=0.05,
        )

        rop_df = simulate_safety_stock_and_rop(
            db_path=DEFAULT_DB_PATH,
            service_level=service_level,
            lead_time_delay_days=lead_time_delay,
            demand_multiplier=demand_mult,
        )

        st.divider()
        st.subheader("2. Automated BI Exports")
        excel_bytes = build_excel_report_bytes(abc_df, rop_df, wc_summary, wc_df)
        pbi_zip_bytes = build_powerbi_star_schema_zip(abc_df, DEFAULT_DB_PATH)

        st.download_button(
            label="📥 Export Executive Excel (.xlsx)",
            data=excel_bytes,
            file_name="Supply_Chain_Executive_Report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        st.download_button(
            label="📊 Export Power BI Star-Schema (.zip)",
            data=pbi_zip_bytes,
            file_name="PowerBI_Star_Schema_Bundle.zip",
            mime="application/zip",
            use_container_width=True,
        )

    st.title("Supply Chain & Inventory Optimization Studio")
    st.caption(
        "Relational SQLite Warehouse (`dim_skus`, `dim_suppliers`, `fct_daily_inventory`, `fct_purchase_orders`) | Port 8517"
    )

    risk_count = int((rop_df["status"] == "STOCKOUT RISK").sum())
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Gross Inventory Value", _fmt_currency(wc_summary["gross_inventory_value"]))
    c2.metric("Dead-Stock Holding Cost (90d)", _fmt_currency(wc_summary["dead_stock_holding_cost"]))
    c3.metric("Lost Stockout Margin (90d)", _fmt_currency(wc_summary["lost_stockout_margin"]))
    c4.metric("Net Effective Value", _fmt_currency(wc_summary["net_effective_value"]))
    c5.metric(
        "SKUs at Stockout Risk",
        f"{risk_count} / {len(rop_df)}",
        delta=f"+{lead_time_delay}d LT shock",
        delta_color="inverse" if risk_count > 0 else "normal",
    )

    tab_abc, tab_rop, tab_wc = st.tabs(
        [
            "📊 ABC-XYZ Matrix",
            "🛡️ Safety Stock & Reorder Point Simulator",
            "💧 Working Capital & Stockout Cost Waterfall",
        ]
    )

    with tab_abc:
        st.subheader("ABC-XYZ Inventory Matrix (SQL Window Functions + Coefficient of Variation)")
        col_hm, col_pareto = st.columns(2)

        with col_hm:
            pivot_cnt = (
                abc_df.groupby(["abc_class", "xyz_class"], as_index=False)
                .agg(sku_count=("sku_id", "count"), inv_value=("avg_inventory_value", "sum"))
            )
            grid = pivot_cnt.pivot(index="abc_class", columns="xyz_class", values="sku_count").reindex(
                index=["A", "B", "C"], columns=["X", "Y", "Z"], fill_value=0
            ).fillna(0)
            fig_hm = px.imshow(
                grid,
                text_auto=True,
                color_continuous_scale="Blues",
                title="3×3 ABC-XYZ SKU Distribution (Count)",
                labels=dict(x="Demand Volatility (XYZ)", y="Revenue Tier (ABC)", color="SKUs"),
            )
            fig_hm.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                height=390,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_hm, use_container_width=True)

        with col_pareto:
            fig_pareto = go.Figure()
            fig_pareto.add_bar(
                x=abc_df["sku_code"],
                y=abc_df["revenue_90d"],
                name="90d Revenue ($)",
                marker_color="#38BDF8",
            )
            fig_pareto.add_scatter(
                x=abc_df["sku_code"],
                y=abc_df["cum_revenue_pct"],
                name="Cumulative %",
                yaxis="y2",
                line=dict(color="#F59E0B", width=2.5),
                mode="lines+markers",
            )
            fig_pareto.update_layout(
                title="ABC Pareto Revenue Concentration",
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                yaxis=dict(title="90d Revenue ($)"),
                yaxis2=dict(title="Cumulative %", overlaying="y", side="right", range=[0, 105]),
                height=390,
                margin=dict(l=20, r=20, t=50, b=20),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_pareto, use_container_width=True)

        st.dataframe(
            abc_df[
                [
                    "sku_code",
                    "sku_name",
                    "category",
                    "abc_xyz",
                    "revenue_90d",
                    "cum_revenue_pct",
                    "avg_daily_demand",
                    "cv",
                    "avg_inventory_value",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

        with st.expander("🔍 Audited SQL Window Function Query"):
            st.code(abc_sql, language="sql")

    with tab_rop:
        st.subheader(
            f"Safety Stock & Reorder Point Simulator (Service Level: {service_level} | Delay: +{lead_time_delay}d | Demand: {demand_mult:.2f}x)"
        )
        top_rop = rop_df.head(12)
        fig_rop = go.Figure()
        fig_rop.add_bar(
            x=top_rop["sku_code"],
            y=top_rop["current_on_hand"],
            name="Current On-Hand",
            marker_color="#10B981",
        )
        fig_rop.add_bar(
            x=top_rop["sku_code"],
            y=top_rop["baseline_rop"],
            name="Baseline ROP",
            marker_color="#64748B",
        )
        fig_rop.add_bar(
            x=top_rop["sku_code"],
            y=top_rop["simulated_rop"],
            name=f"Delayed ROP (+{lead_time_delay}d)",
            marker_color="#EF4444",
        )
        fig_rop.update_layout(
            barmode="group",
            title="Current On-Hand vs. Baseline & Delayed Reorder Points (Top 12 SKUs)",
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.45)",
            yaxis_title="Units",
            height=410,
            margin=dict(l=20, r=20, t=50, b=20),
        )
        st.plotly_chart(fig_rop, use_container_width=True)

        st.dataframe(
            rop_df[
                [
                    "sku_code",
                    "sku_name",
                    "supplier_name",
                    "delayed_lt_days",
                    "current_on_hand",
                    "baseline_safety_stock",
                    "simulated_safety_stock",
                    "baseline_rop",
                    "simulated_rop",
                    "reorder_qty_needed",
                    "buffer_capital_usd",
                    "status",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    with tab_wc:
        st.subheader("Working Capital & Stockout Cost Waterfall (90-Day Leakage)")
        col_wf, col_cat = st.columns([1.15, 1.0])

        with col_wf:
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["absolute", "relative", "relative", "total"],
                    x=[
                        "Gross Inventory Value",
                        "Dead-Stock Holding Cost",
                        "Lost Stockout Margin",
                        "Net Effective Value",
                    ],
                    y=[
                        wc_summary["gross_inventory_value"],
                        -wc_summary["dead_stock_holding_cost"],
                        -wc_summary["lost_stockout_margin"],
                        wc_summary["net_effective_value"],
                    ],
                    text=[
                        _fmt_currency(wc_summary["gross_inventory_value"]),
                        f"-{_fmt_currency(wc_summary['dead_stock_holding_cost'])}",
                        f"-{_fmt_currency(wc_summary['lost_stockout_margin'])}",
                        _fmt_currency(wc_summary["net_effective_value"]),
                    ],
                    textposition="outside",
                    increasing={"marker": {"color": "#10B981"}},
                    decreasing={"marker": {"color": "#EF4444"}},
                    totals={"marker": {"color": "#38BDF8"}},
                )
            )
            fig_wf.update_layout(
                title="Working Capital & Margin Leakage Bridge",
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                yaxis_title="USD ($)",
                height=410,
                margin=dict(l=20, r=20, t=50, b=20),
                showlegend=False,
            )
            st.plotly_chart(fig_wf, use_container_width=True)

        with col_cat:
            cat_leak = (
                wc_df.groupby("category", as_index=False)[
                    ["dead_stock_holding_cost", "lost_stockout_margin"]
                ]
                .sum()
                .melt(
                    id_vars="category",
                    value_vars=["dead_stock_holding_cost", "lost_stockout_margin"],
                    var_name="Leakage Type",
                    value_name="Cost ($)",
                )
            )
            cat_leak["Leakage Type"] = cat_leak["Leakage Type"].replace(
                {
                    "dead_stock_holding_cost": "Dead-Stock Holding Cost",
                    "lost_stockout_margin": "Lost Stockout Margin",
                }
            )
            fig_cat = px.bar(
                cat_leak,
                x="category",
                y="Cost ($)",
                color="Leakage Type",
                barmode="stack",
                title="Cost Leakage by Product Category",
                color_discrete_map={
                    "Dead-Stock Holding Cost": "#F59E0B",
                    "Lost Stockout Margin": "#EF4444",
                },
            )
            fig_cat.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=410,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_cat, use_container_width=True)

        st.subheader("Top Cost-Leakage SKUs (Dead-Stock vs. Stockouts)")
        st.dataframe(wc_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()

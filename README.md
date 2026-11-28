# Supply Chain & Inventory Optimization Studio

An interactive **SQLite Star-Schema + Python + Plotly + openpyxl + Streamlit** supply chain analytics platform (Port `8517`) designed to optimize working capital, eliminate stockouts, and export BI-ready Star-Schema deliverables.

---

## Business Problem
Supply chain and inventory teams frequently suffer from simultaneous **dead-stock holding cost** on slow-moving SKUs and **lost gross margin from stockouts** on high-velocity SKUs—exacerbated by supplier lead-time delays and unsegmented reorder policies.

## Architecture
- **Relational SQLite Warehouse (`src/warehouse.py` → `data/supply_chain.db`)**:
  - `dim_skus` (24 SKUs across 4 categories)
  - `dim_suppliers` (5 suppliers with quoted vs. actual lead-time mean & std dev)
  - `fct_daily_inventory` (90 days × 24 SKUs = 2,160 daily snapshots)
  - `fct_purchase_orders` (120 purchase orders with on-time/delayed status)
- **3 Analytical Modules (`src/analytics.py`)**:
  1. **ABC-XYZ Matrix**: SQL window functions (`SUM() OVER ()`) for Pareto revenue tiers (`A/B/C`) + SQL Coefficient of Variation ($CV = \sigma_D / \mu_D$) for demand volatility (`X/Y/Z`).
  2. **Safety Stock & Reorder Point Simulator**: Dynamic buffer stock & ROP calculation under supplier lead-time delay shocks and demand surges.
  3. **Working Capital & Stockout Cost Waterfall**: Quantifies `Gross Inventory Value` → `-Dead-Stock Holding Cost` → `-Lost Stockout Margin` → `Net Effective Value`.
- **Automated BI Exporter (`src/exporter.py`)**:
  - 4-tab formatted `openpyxl` Executive Excel Workbook (`Supply_Chain_Executive_Report.xlsx`)
  - Power BI Star-Schema ZIP Bundle (`dim_skus.csv`, `dim_suppliers.csv`, `fct_daily_inventory.csv`, `fct_purchase_orders.csv`, `ABC_XYZ_Summary.csv`, `DAX_Measures_Reference.txt`)

## Key KPI Outcomes
- **ABC-XYZ Revenue & Volatility Segmentation**
- **Optimal Safety Stock & Delayed Reorder Point (ROP)**
- **90-Day Dead-Stock Holding Cost vs. Lost Stockout Margin**

## Setup & Run
```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py --server.port 8517
```

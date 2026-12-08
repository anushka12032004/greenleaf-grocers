"""Analytics with pandas: revenue, top products, category share, slow movers, alerts, KPIs, forecast."""
import json
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go

GREEN, TEAL, ORANGE = "#2e7d4f", "#2a9d8f", "#f28c28"
PALETTE = ["#2e7d4f", "#2a9d8f", "#f2b84b", "#f28c28", "#d64545", "#6b7b8c", "#8e6bbf", "#4f86c6", "#c0a16b", "#7fb069"]


def sales_frame(db, start=None, end=None):
    """One row per sold line with net revenue (bill discount shared across its lines)."""
    sql = ("SELECT s.sale_id, s.sale_date, s.sale_time, s.discount_percent, si.product_id, p.name, p.category, si.quantity, si.price "
           "FROM sale_items si JOIN sales s ON s.sale_id = si.sale_id JOIN products p ON p.product_id = si.product_id WHERE 1=1")
    args = []
    if start:
        sql += " AND s.sale_date >= ?"
        args.append(start)
    if end:
        sql += " AND s.sale_date <= ?"
        args.append(end)
    df = pd.read_sql_query(sql, db, params=args)
    if df.empty:
        return df.assign(line_revenue=pd.Series(dtype=float), month=pd.Series(dtype=str))
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["line_revenue"] = df["quantity"] * df["price"] * (1 - df["discount_percent"] / 100)
    df["month"] = df["sale_date"].dt.strftime("%Y-%m")
    return df


def daily_report(df):
    if df.empty:
        return pd.DataFrame(columns=["date", "revenue", "bills", "units"])
    g = df.groupby("sale_date").agg(revenue=("line_revenue", "sum"), bills=("sale_id", "nunique"), units=("quantity", "sum")).reset_index()
    g = g.rename(columns={"sale_date": "date"})
    g["revenue"] = g["revenue"].round(2)
    return g


def monthly_report(df):
    if df.empty:
        return pd.DataFrame(columns=["month", "revenue", "bills", "units"])
    g = df.groupby("month").agg(revenue=("line_revenue", "sum"), bills=("sale_id", "nunique"), units=("quantity", "sum")).reset_index()
    g["revenue"] = g["revenue"].round(2)
    return g


def top_products(df, n=10, by="revenue"):
    if df.empty:
        return pd.DataFrame(columns=["name", "category", "revenue", "units"])
    g = df.groupby(["name", "category"]).agg(revenue=("line_revenue", "sum"), units=("quantity", "sum")).reset_index()
    g["revenue"] = g["revenue"].round(2)
    return g.sort_values("units" if by == "quantity" else "revenue", ascending=False).head(n).reset_index(drop=True)


def category_share(df):
    if df.empty:
        return pd.DataFrame(columns=["category", "revenue", "units", "share_pct"])
    g = df.groupby("category").agg(revenue=("line_revenue", "sum"), units=("quantity", "sum")).reset_index()
    g["share_pct"] = (g["revenue"] / g["revenue"].sum() * 100).round(1)
    g["revenue"] = g["revenue"].round(2)
    return g.sort_values("revenue", ascending=False).reset_index(drop=True)


def slow_moving(db, days=30, today=None):
    """Products with no sales in the last `days` days."""
    since = ((today or date.today()) - timedelta(days=days)).isoformat()
    return pd.read_sql_query(
        "SELECT p.product_id, p.name, p.category, p.stock_qty, p.unit_price, "
        "COALESCE((SELECT SUM(si.quantity) FROM sale_items si JOIN sales s ON s.sale_id = si.sale_id "
        "WHERE si.product_id = p.product_id AND s.sale_date >= ?), 0) AS units_sold "
        "FROM products p ORDER BY p.name", db, params=[since]).query("units_sold == 0").reset_index(drop=True)


def low_stock(db):
    return pd.read_sql_query("SELECT product_id, name, category, stock_qty, reorder_level FROM products "
                             "WHERE stock_qty <= reorder_level ORDER BY stock_qty, name", db)


def expiring(db, days=15, today=None):
    today = today or date.today()
    return pd.read_sql_query(
        "SELECT product_id, name, category, stock_qty, expiry_date FROM products "
        "WHERE expiry_date IS NOT NULL AND expiry_date <= ? ORDER BY expiry_date", db,
        params=[(today + timedelta(days=days)).isoformat()])


def kpis(db, df):
    revenue = float(df["line_revenue"].sum()) if not df.empty else 0.0
    bills = int(df["sale_id"].nunique()) if not df.empty else 0
    units = int(df["quantity"].sum()) if not df.empty else 0
    stock_units = db.execute("SELECT COALESCE(SUM(stock_qty), 0) FROM products").fetchone()[0]
    cats = category_share(df)
    return {
        "Total revenue": round(revenue, 2),
        "Bills": bills,
        "Average bill value": round(revenue / bills, 2) if bills else 0.0,
        "Stock turnover": round(units / stock_units, 2) if stock_units else 0.0,
        "Low-stock items": int(db.execute("SELECT COUNT(*) FROM products WHERE stock_qty <= reorder_level").fetchone()[0]),
        "Top category share (%)": float(cats.loc[0, "share_pct"]) if not cats.empty else 0.0,
        "Top category": str(cats.loc[0, "category"]) if not cats.empty else "-"}


def forecast_next_7_days(daily, today=None):
    """Bonus: average revenue per weekday over the last 8 weeks, projected for the next 7 days."""
    today = pd.Timestamp(today or date.today())
    if daily.empty:
        return pd.DataFrame(columns=["date", "forecast_revenue"])
    d = daily.copy()
    d["date"] = pd.to_datetime(d["date"])
    recent = d[d["date"] >= today - pd.Timedelta(days=56)]
    if recent.empty:
        recent = d
    avg = recent.groupby(recent["date"].dt.weekday)["revenue"].mean()
    overall = float(recent["revenue"].mean())
    rows = []
    for i in range(1, 8):
        day = today + pd.Timedelta(days=i)
        rows.append({"date": day.date().isoformat(), "forecast_revenue": round(float(avg.get(day.weekday(), overall)), 2)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- charts (plotly -> JSON)
def _fig_json(fig):
    fig.update_layout(margin=dict(l=40, r=20, t=50, b=40), font=dict(family="Segoe UI, Arial", size=13), legend=dict(orientation="h", y=-0.2))
    return json.loads(fig.to_json())


def chart_daily(daily, metric="revenue"):
    col = "units" if metric == "quantity" else "revenue"
    fig = go.Figure(go.Scatter(x=daily["date"], y=daily[col], mode="lines", line=dict(color=GREEN, width=2), fill="tozeroy", fillcolor="rgba(46,125,79,0.12)"))
    fig.update_layout(title=f"Daily {'quantity sold' if metric == 'quantity' else 'revenue'}")
    return _fig_json(fig)


def chart_monthly(monthly, metric="revenue"):
    col = "units" if metric == "quantity" else "revenue"
    fig = go.Figure(go.Bar(x=monthly["month"], y=monthly[col], marker_color=TEAL))
    fig.update_layout(title=f"Monthly {'quantity sold' if metric == 'quantity' else 'revenue'}")
    fig.update_xaxes(type="category")
    return _fig_json(fig)


def chart_top(top, metric="revenue"):
    col = "units" if metric == "quantity" else "revenue"
    t = top.iloc[::-1]
    fig = go.Figure(go.Bar(x=t[col], y=t["name"], orientation="h", marker_color=ORANGE))
    fig.update_layout(title=f"Top {len(top)} products by {'quantity' if metric == 'quantity' else 'revenue'}", margin=dict(l=150))
    return _fig_json(fig)


def chart_category(cats, metric="revenue"):
    col = "units" if metric == "quantity" else "revenue"
    fig = go.Figure(go.Pie(labels=cats["category"], values=cats[col], hole=0.5, marker=dict(colors=PALETTE)))
    fig.update_layout(title="Category-wise sales share")
    return _fig_json(fig)


def chart_forecast(daily, fc):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily["date"].tail(30), y=daily["revenue"].tail(30), name="Last 30 days", line=dict(color=GREEN)))
    fig.add_trace(go.Scatter(x=fc["date"], y=fc["forecast_revenue"], name="Forecast (next 7 days)", line=dict(color=ORANGE, dash="dash")))
    fig.update_layout(title="Revenue forecast (weekday average of the last 8 weeks)")
    return _fig_json(fig)

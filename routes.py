"""Flask blueprints: auth, dashboard, products, billing, reports."""
from datetime import date, timedelta

import pandas as pd
from flask import (Blueprint, Response, abort, current_app, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

import models
import reports as rpt
from database import get_db
from utils import ValidationError, admin_required, bill_csv, bill_pdf, login_required, parse_date

auth = Blueprint("auth", __name__)
main = Blueprint("main", __name__)
products = Blueprint("products", __name__, url_prefix="/products")
billing = Blueprint("billing", __name__)
reports = Blueprint("reports", __name__, url_prefix="/reports")


def csv_response(text, filename):
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})


# ------------------------------------------------------------------ auth
@auth.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        user = models.authenticate(get_db(), request.form.get("username"), request.form.get("password"))
        if user is None:
            flash("Wrong username or password.", "danger")
        else:
            session.clear()
            session["user_id"] = user["user_id"]
            flash(f"Welcome, {user['username']}!", "success")
            return redirect(url_for("main.dashboard"))
    return render_template("login.html")


@auth.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


# ------------------------------------------------------------------ dashboard
@main.route("/")
@login_required
def dashboard():
    db = get_db()
    if g.user["role"] != "admin":
        return render_template("dashboard.html", cashier=True, bills=models.recent_sales(db, g.user["user_id"], 10))
    today = date.today()
    df = rpt.sales_frame(db, (today - timedelta(days=29)).isoformat(), today.isoformat())
    daily = rpt.daily_report(df)
    today_row = daily[daily["date"] == pd.Timestamp(today)]
    return render_template(
        "dashboard.html", cashier=False, kpis=rpt.kpis(db, df),
        today_revenue=float(today_row["revenue"].sum()), today_bills=int(today_row["bills"].sum()),
        low=rpt.low_stock(db).head(8).to_dict("records"), expiring=rpt.expiring(db).head(8).to_dict("records"),
        chart=rpt.chart_daily(daily) if not daily.empty else None, bills=models.recent_sales(db, None, 8))


@main.route("/plotly.min.js")
def plotly_js():
    from plotly.offline import get_plotlyjs
    return Response(get_plotlyjs(), mimetype="application/javascript", headers={"Cache-Control": "public, max-age=86400"})


# ------------------------------------------------------------------ products (admin)
@products.route("/")
@admin_required
def index():
    db = get_db()
    q, cat, low = request.args.get("q", "").strip(), request.args.get("category", ""), request.args.get("low") == "1"
    return render_template("products.html", items=models.list_products(db, q, cat, low), categories=models.list_categories(db), q=q, category=cat, low=low)


@products.route("/new", methods=["GET", "POST"])
@admin_required
def new():
    db = get_db()
    if request.method == "POST":
        try:
            models.add_product(db, request.form)
            flash("Product added.", "success")
            return redirect(url_for("products.index"))
        except ValidationError as exc:
            flash(str(exc), "danger")
    return render_template("product_form.html", product=request.form, suppliers=models.list_suppliers(db), editing=False)


@products.route("/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit(product_id):
    db = get_db()
    product = models.get_product(db, product_id)
    if product is None:
        abort(404)
    if request.method == "POST":
        try:
            models.update_product(db, product_id, request.form)
            flash("Product updated.", "success")
            return redirect(url_for("products.index"))
        except ValidationError as exc:
            flash(str(exc), "danger")
            product = request.form
    return render_template("product_form.html", product=product, suppliers=models.list_suppliers(db), editing=True, product_id=product_id)


@products.route("/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete(product_id):
    try:
        models.delete_product(get_db(), product_id)
        flash("Product deleted.", "success")
    except ValidationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("products.index"))


@products.route("/import", methods=["POST"])
@admin_required
def import_csv():
    f = request.files.get("file")
    if not f or not f.filename:
        flash("Choose a CSV file first.", "danger")
        return redirect(url_for("products.index"))
    try:
        text = f.read().decode("utf-8-sig")
        added, errors = models.import_products_csv(get_db(), text)
    except UnicodeDecodeError:
        flash("That file is not a valid UTF-8 CSV.", "danger")
        return redirect(url_for("products.index"))
    except ValidationError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("products.index"))
    flash(f"Imported {added} product(s).", "success")
    for e in errors[:5]:
        flash(e, "warning")
    if len(errors) > 5:
        flash(f"...and {len(errors) - 5} more rows were skipped.", "warning")
    return redirect(url_for("products.index"))


@products.route("/export")
@admin_required
def export_csv():
    return csv_response(models.export_products_csv(get_db()), "products.csv")


@products.route("/suppliers", methods=["GET", "POST"])
@admin_required
def suppliers():
    db = get_db()
    if request.method == "POST":
        try:
            models.add_supplier(db, request.form)
            flash("Supplier added.", "success")
            return redirect(url_for("products.suppliers"))
        except ValidationError as exc:
            flash(str(exc), "danger")
    return render_template("suppliers.html", suppliers=models.list_suppliers(db))


# ------------------------------------------------------------------ billing
@billing.route("/billing", methods=["GET", "POST"])
@login_required
def new_bill():
    db = get_db()
    posted = {"ids": [], "qtys": [], "discount": "0"}
    if request.method == "POST":
        posted = {"ids": request.form.getlist("product_id"), "qtys": request.form.getlist("quantity"),
                  "discount": request.form.get("discount", "0")}
        try:
            items = [(i, q) for i, q in zip(posted["ids"], posted["qtys"]) if str(i).strip()]
            sale_id = models.create_sale(db, g.user["user_id"], items, posted["discount"])
            flash("Bill created and stock updated.", "success")
            return redirect(url_for("billing.view_bill", sale_id=sale_id))
        except ValidationError as exc:
            flash(str(exc), "danger")
    rows = db.execute("SELECT product_id, name, category, unit_price, stock_qty FROM products ORDER BY name").fetchall()
    return render_template("billing.html", products=[dict(r) for r in rows], posted=posted)


def _load_bill(sale_id):
    sale, items = models.get_sale(get_db(), sale_id)
    if sale is None:
        abort(404)
    if g.user["role"] != "admin" and sale["user_id"] != g.user["user_id"]:
        abort(403)
    return sale, items


@billing.route("/bills")
@login_required
def list_bills():
    uid = None if g.user["role"] == "admin" else g.user["user_id"]
    return render_template("bills.html", bills=models.recent_sales(get_db(), uid, 100))


@billing.route("/bills/<int:sale_id>")
@login_required
def view_bill(sale_id):
    sale, items = _load_bill(sale_id)
    return render_template("bill.html", sale=sale, items=items)


@billing.route("/bills/<int:sale_id>.pdf")
@login_required
def bill_pdf_download(sale_id):
    sale, items = _load_bill(sale_id)
    return Response(bill_pdf(sale, items), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=bill_{sale_id}.pdf"})


@billing.route("/bills/<int:sale_id>.csv")
@login_required
def bill_csv_download(sale_id):
    sale, items = _load_bill(sale_id)
    return csv_response(bill_csv(sale, items), f"bill_{sale_id}.csv")


@billing.route("/api/products")
@login_required
def api_products():
    q = request.args.get("q", "").strip()
    return jsonify([{"id": p["product_id"], "name": p["name"], "price": p["unit_price"], "stock": p["stock_qty"]}
                    for p in models.list_products(get_db(), q)[:50]])


# ------------------------------------------------------------------ reports (admin)
def _range():
    today = date.today()
    start, end = (today - timedelta(days=29)).isoformat(), today.isoformat()
    try:
        s = parse_date(request.args.get("start"), "Start date")
        e = parse_date(request.args.get("end"), "End date")
        start, end = s or start, e or end
        if start > end:
            raise ValidationError("Start date must not be after the end date.")
    except ValidationError as exc:
        flash(str(exc), "danger")
        start, end = (today - timedelta(days=29)).isoformat(), today.isoformat()
    return start, end


@reports.route("/")
@admin_required
def index():
    db = get_db()
    start, end = _range()
    metric = "quantity" if request.args.get("metric") == "quantity" else "revenue"
    df = rpt.sales_frame(db, start, end)
    daily, monthly = rpt.daily_report(df), rpt.monthly_report(df)
    top, cats = rpt.top_products(df, 10, metric), rpt.category_share(df)
    full_daily = rpt.daily_report(rpt.sales_frame(db))
    fc = rpt.forecast_next_7_days(full_daily)
    charts = {}
    if not df.empty:
        charts = {"daily": rpt.chart_daily(daily, metric), "monthly": rpt.chart_monthly(monthly, metric),
                  "top": rpt.chart_top(top, metric), "category": rpt.chart_category(cats, metric),
                  "forecast": rpt.chart_forecast(full_daily, fc)}
    return render_template(
        "reports.html", start=start, end=end, metric=metric, kpis=rpt.kpis(db, df), charts=charts,
        daily=daily.assign(date=daily["date"].dt.strftime("%Y-%m-%d")).tail(31).to_dict("records") if not daily.empty else [],
        monthly=monthly.to_dict("records"), top=top.to_dict("records"), cats=cats.to_dict("records"),
        low=rpt.low_stock(db).to_dict("records"), expiring=rpt.expiring(db).to_dict("records"),
        slow=rpt.slow_moving(db).to_dict("records"), forecast=fc.to_dict("records"))


@reports.route("/export/<name>.csv")
@admin_required
def export(name):
    db = get_db()
    start, end = _range()
    df = rpt.sales_frame(db, start, end)
    tables = {"daily": lambda: rpt.daily_report(df), "monthly": lambda: rpt.monthly_report(df),
              "top": lambda: rpt.top_products(df, 10), "category": lambda: rpt.category_share(df),
              "low_stock": lambda: rpt.low_stock(db), "expiry": lambda: rpt.expiring(db), "slow_moving": lambda: rpt.slow_moving(db)}
    if name not in tables:
        abort(404)
    return csv_response(tables[name]().to_csv(index=False), f"{name}_report.csv")

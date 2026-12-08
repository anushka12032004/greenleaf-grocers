"""Unit and integration tests: login, billing, stock deduction, validation, reports (18 tests)."""
import io
from datetime import date, datetime, timedelta

import pytest

import models
import reports as rpt
from tests.conftest import login
from utils import ValidationError, parse_date


# ---------------------------------------------------------------- login & roles
def test_admin_login_succeeds(client):
    r = login(client)
    assert r.status_code == 200 and b"Dashboard" in r.data


def test_wrong_password_is_rejected(client):
    r = login(client, "admin", "wrong")
    assert b"Wrong username or password" in r.data


def test_passwords_are_stored_hashed(db):
    row = db.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()
    assert row["password_hash"] != "admin123" and len(row["password_hash"]) > 30


def test_cashier_cannot_open_admin_pages(client):
    login(client, "cashier", "cashier123")
    assert client.get("/products/").status_code == 302       # redirected away
    assert client.get("/reports/").status_code == 302
    assert client.get("/billing").status_code == 200          # but can bill


def test_pages_require_login(client):
    assert client.get("/billing").status_code == 302


# ---------------------------------------------------------------- billing logic
def test_sale_deducts_stock_and_computes_total(db):
    sale_id = models.create_sale(db, 1, [(1, 2), (2, 1)], discount_percent=10)
    sale, items = models.get_sale(db, sale_id)
    assert sale["subtotal"] == 200 and sale["total_amount"] == 180    # (2*50 + 1*100) minus 10%
    assert len(items) == 2
    assert models.get_product(db, 1)["stock_qty"] == 18 and models.get_product(db, 2)["stock_qty"] == 2


def test_cannot_sell_more_than_stock_and_nothing_changes(db):
    with pytest.raises(ValidationError, match="Not enough stock"):
        models.create_sale(db, 1, [(1, 2), (2, 99)])
    assert models.get_product(db, 1)["stock_qty"] == 20           # first line was not deducted
    assert db.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


@pytest.mark.parametrize("qty", [0, -3, "abc", "", "2.5"])
def test_bad_quantities_are_rejected(db, qty):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [(1, qty)])


@pytest.mark.parametrize("discount", [-5, 101, "lots"])
def test_bad_discounts_are_rejected(db, discount):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [(1, 1)], discount)


def test_empty_bill_is_rejected(db):
    with pytest.raises(ValidationError, match="at least one item"):
        models.create_sale(db, 1, [])


def test_same_product_twice_is_merged_and_checked_together(db):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [(2, 2), (2, 2)])               # 4 requested, only 3 in stock
    models.create_sale(db, 1, [(2, 1), (2, 2)])
    assert models.get_product(db, 2)["stock_qty"] == 0


def test_billing_page_shows_friendly_error_not_a_crash(client):
    login(client, "cashier", "cashier123")
    r = client.post("/billing", data={"product_id": ["1"], "quantity": ["500"], "discount": "0"})
    assert r.status_code == 200 and b"Not enough stock" in r.data
    r = client.post("/billing", data={"product_id": ["abc"], "quantity": ["x"], "discount": "??"})
    assert r.status_code == 200 and b"flash danger" in r.data


def test_billing_endpoint_creates_bill_and_updates_stock(client, db):
    login(client, "cashier", "cashier123")
    r = client.post("/billing", data={"product_id": ["1"], "quantity": ["4"], "discount": "0"}, follow_redirects=True)
    assert b"Bill created" in r.data and models.get_product(db, 1)["stock_qty"] == 16
    assert client.get("/bills/1.pdf").data.startswith(b"%PDF")


# ---------------------------------------------------------------- product validation & CSV
def test_product_validation(db):
    ok = {"name": "Tea", "category": "Staples", "unit_price": "10", "stock_qty": "5", "reorder_level": "2", "expiry_date": "2030-01-31"}
    assert models.add_product(db, ok) > 0
    for bad in ({"unit_price": "-1"}, {"unit_price": "0"}, {"stock_qty": "-4"}, {"expiry_date": "2030-02-31"}, {"expiry_date": "tomorrow"}, {"name": " "}):
        with pytest.raises(ValidationError):
            models.add_product(db, {**ok, **bad})


def test_csv_import_adds_good_rows_and_reports_bad_rows(db):
    text = "name,category,unit_price,stock_qty\nSoap,Personal care,30,10\nBroken,Snacks,-5,3\nChips,Snacks,20,x\n"
    added, errors = models.import_products_csv(db, text)
    assert added == 1 and len(errors) == 2
    with pytest.raises(ValidationError):
        models.import_products_csv(db, "foo,bar\n1,2\n")


def test_product_with_sales_history_cannot_be_deleted(db):
    models.create_sale(db, 1, [(1, 1)])
    with pytest.raises(ValidationError, match="sales history"):
        models.delete_product(db, 1)


def test_parse_date():
    assert parse_date("2025-02-28") == "2025-02-28" and parse_date("") is None
    with pytest.raises(ValidationError):
        parse_date("2025-13-01")


# ---------------------------------------------------------------- reports
def test_alert_reports(db):
    low = rpt.low_stock(db)
    assert list(low["name"]) == ["Rice"]                            # 3 <= reorder level 5
    assert list(rpt.expiring(db, 15)["name"]) == ["Milk"]           # Milk expires in 3 days


def test_kpis_top_products_and_forecast(db):
    models.create_sale(db, 1, [(1, 4)], when=datetime.now() - timedelta(days=1))
    models.create_sale(db, 1, [(1, 2), (2, 1)], discount_percent=50)
    df = rpt.sales_frame(db)
    k = rpt.kpis(db, df)
    assert k["Bills"] == 2 and k["Total revenue"] == 200 + 100      # 4*50 + (2*50+100)*0.5
    assert k["Average bill value"] == 150
    top = rpt.top_products(df, 5, "quantity")
    assert top.iloc[0]["name"] == "Milk" and top.iloc[0]["units"] == 6
    assert len(rpt.forecast_next_7_days(rpt.daily_report(df))) == 7
    assert rpt.slow_moving(db).empty            # both products sold within the last 30 days


def test_reports_page_handles_bad_dates(client):
    login(client)
    r = client.get("/reports/?start=2025-99-99&end=oops")
    assert r.status_code == 200 and b"valid date" in r.data

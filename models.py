"""Data-access and business logic: users, products, suppliers, billing."""
import csv
import io
import sqlite3
from datetime import date, datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from utils import ValidationError, parse_date, to_float, to_int

ROLES = ("admin", "cashier")


# ---------------------------------------------------------------- users
def create_user(db, username, password, role):
    username = (username or "").strip()
    if len(username) < 3:
        raise ValidationError("Username must have at least 3 characters.")
    if len(password or "") < 6:
        raise ValidationError("Password must have at least 6 characters.")
    if role not in ROLES:
        raise ValidationError("Role must be admin or cashier.")
    try:
        cur = db.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                         (username, generate_password_hash(password), role))
        db.commit()
    except sqlite3.IntegrityError:
        raise ValidationError("That username already exists.")
    return cur.lastrowid


def authenticate(db, username, password):
    row = db.execute("SELECT * FROM users WHERE username = ?", ((username or "").strip(),)).fetchone()
    if row and check_password_hash(row["password_hash"], password or ""):
        return row
    return None


# ---------------------------------------------------------------- suppliers
def add_supplier(db, form):
    name = (form.get("name") or "").strip()
    if not name:
        raise ValidationError("Supplier name is required.")
    email = (form.get("email") or "").strip()
    if email and "@" not in email:
        raise ValidationError("Supplier email looks invalid.")
    db.execute("INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
               (name, (form.get("phone") or "").strip(), email))
    db.commit()


def list_suppliers(db):
    return db.execute("SELECT * FROM suppliers ORDER BY name").fetchall()


# ---------------------------------------------------------------- products
def _clean_product(db, form):
    name = (form.get("name") or "").strip()
    category = (form.get("category") or "").strip()
    if not name:
        raise ValidationError("Product name is required.")
    if len(name) > 80:
        raise ValidationError("Product name is too long (80 characters maximum).")
    if not category:
        raise ValidationError("Category is required.")
    supplier_id = (form.get("supplier_id") or "").strip()
    if supplier_id:
        supplier_id = to_int(supplier_id, "Supplier", 1)
        if not db.execute("SELECT 1 FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone():
            raise ValidationError("That supplier does not exist.")
    return {
        "name": name, "category": category,
        "unit_price": round(to_float(form.get("unit_price"), "Unit price", 0.01, 1_000_000), 2),
        "stock_qty": to_int(form.get("stock_qty", 0) or 0, "Stock quantity", 0),
        "reorder_level": to_int(form.get("reorder_level", 10) or 0, "Reorder level", 0),
        "expiry_date": parse_date(form.get("expiry_date"), "Expiry date"),
        "supplier_id": supplier_id or None}


def add_product(db, form):
    p = _clean_product(db, form)
    cur = db.execute(
        "INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id) "
        "VALUES (:name, :category, :unit_price, :stock_qty, :reorder_level, :expiry_date, :supplier_id)", p)
    db.commit()
    return cur.lastrowid


def update_product(db, product_id, form):
    p = _clean_product(db, form)
    p["id"] = product_id
    cur = db.execute(
        "UPDATE products SET name=:name, category=:category, unit_price=:unit_price, stock_qty=:stock_qty, "
        "reorder_level=:reorder_level, expiry_date=:expiry_date, supplier_id=:supplier_id WHERE product_id=:id", p)
    db.commit()
    if cur.rowcount == 0:
        raise ValidationError("Product not found.")


def delete_product(db, product_id):
    try:
        cur = db.execute("DELETE FROM products WHERE product_id = ?", (product_id,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise ValidationError("This product has sales history and cannot be deleted. Set its stock to 0 instead.")
    if cur.rowcount == 0:
        raise ValidationError("Product not found.")


def get_product(db, product_id):
    return db.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()


def list_products(db, q="", category="", low_stock=False):
    sql = ("SELECT p.*, s.name AS supplier FROM products p LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id WHERE 1=1")
    args = []
    if q:
        sql += " AND (p.name LIKE ? OR p.category LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND p.category = ?"
        args.append(category)
    if low_stock:
        sql += " AND p.stock_qty <= p.reorder_level"
    return db.execute(sql + " ORDER BY p.name", args).fetchall()


def list_categories(db):
    return [r[0] for r in db.execute("SELECT DISTINCT category FROM products ORDER BY category")]


def import_products_csv(db, text):
    """Import products from CSV text. Returns (number_added, list_of_error_messages)."""
    reader = csv.DictReader(io.StringIO(text))
    needed = {"name", "category", "unit_price"}
    if not reader.fieldnames or not needed.issubset({(c or "").strip().lower() for c in reader.fieldnames}):
        raise ValidationError("CSV must have the columns: name, category, unit_price (optional: stock_qty, reorder_level, expiry_date, supplier).")
    added, errors = 0, []
    for line_no, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        try:
            supplier = row.get("supplier", "")
            if supplier:
                found = db.execute("SELECT supplier_id FROM suppliers WHERE name = ?", (supplier,)).fetchone()
                if found:
                    row["supplier_id"] = found["supplier_id"]
                else:
                    row["supplier_id"] = db.execute("INSERT INTO suppliers (name) VALUES (?)", (supplier,)).lastrowid
            add_product(db, row)
            added += 1
        except ValidationError as exc:
            errors.append(f"Row {line_no}: {exc}")
    return added, errors


def export_products_csv(db):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["product_id", "name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier"])
    for p in list_products(db):
        w.writerow([p["product_id"], p["name"], p["category"], p["unit_price"], p["stock_qty"],
                    p["reorder_level"], p["expiry_date"] or "", p["supplier"] or ""])
    return out.getvalue()


# ---------------------------------------------------------------- billing
def create_sale(db, user_id, items, discount_percent=0, when=None):
    """Create a bill and deduct stock in one transaction.
    items: iterable of (product_id, quantity). Raises ValidationError on any bad input."""
    discount = to_float(discount_percent if discount_percent not in (None, "") else 0, "Discount", 0, 100)
    wanted = {}
    for product_id, qty in items:
        pid = to_int(product_id, "Product", 1)
        wanted[pid] = wanted.get(pid, 0) + to_int(qty, "Quantity", 1)
    if not wanted:
        raise ValidationError("Add at least one item to the bill.")
    lines, subtotal = [], 0.0
    for pid, qty in wanted.items():
        p = get_product(db, pid)
        if p is None:
            raise ValidationError("One of the products does not exist.")
        if qty > 10_000:
            raise ValidationError(f"Quantity for {p['name']} is too large.")
        if qty > p["stock_qty"]:
            raise ValidationError(f"Not enough stock for {p['name']}: {p['stock_qty']} available, {qty} requested.")
        lines.append((pid, qty, p["unit_price"]))
        subtotal += qty * p["unit_price"]
    subtotal = round(subtotal, 2)
    total = round(subtotal * (1 - discount / 100), 2)
    when = when or datetime.now()
    try:
        cur = db.execute("INSERT INTO sales (sale_date, sale_time, user_id, subtotal, discount_percent, total_amount) VALUES (?,?,?,?,?,?)",
                         (when.strftime("%Y-%m-%d"), when.strftime("%H:%M:%S"), user_id, subtotal, discount, total))
        sale_id = cur.lastrowid
        for pid, qty, price in lines:
            moved = db.execute("UPDATE products SET stock_qty = stock_qty - ? WHERE product_id = ? AND stock_qty >= ?", (qty, pid, qty))
            if moved.rowcount != 1:
                raise ValidationError("Stock changed while billing. Please try again.")
            db.execute("INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?,?,?,?)", (sale_id, pid, qty, price))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return sale_id


def get_sale(db, sale_id):
    sale = db.execute("SELECT s.*, u.username AS cashier FROM sales s JOIN users u ON u.user_id = s.user_id WHERE s.sale_id = ?", (sale_id,)).fetchone()
    if sale is None:
        return None, []
    items = db.execute("SELECT si.*, p.name FROM sale_items si JOIN products p ON p.product_id = si.product_id WHERE si.sale_id = ? ORDER BY si.sale_item_id", (sale_id,)).fetchall()
    return sale, items


def recent_sales(db, user_id=None, limit=50):
    sql = "SELECT s.*, u.username AS cashier FROM sales s JOIN users u ON u.user_id = s.user_id"
    args = []
    if user_id is not None:
        sql += " WHERE s.user_id = ?"
        args.append(user_id)
    return db.execute(sql + " ORDER BY s.sale_date DESC, s.sale_time DESC, s.sale_id DESC LIMIT ?", args + [limit]).fetchall()

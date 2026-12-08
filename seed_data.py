"""Generate sample data: 56 products, 8 suppliers, 2 users, ~650 sales over 180 days.
Usage:  python seed_data.py [--db instance/greenleaf.db] [--reset]"""
import argparse
import math
import os
import random
from datetime import date, datetime, timedelta

from werkzeug.security import generate_password_hash

from database import connect, init_db

PRODUCTS = [  # name, category, price
    ("Apples (1 kg)", "Fruits", 120), ("Bananas (dozen)", "Fruits", 60), ("Oranges (1 kg)", "Fruits", 90),
    ("Grapes (500 g)", "Fruits", 80), ("Mangoes (1 kg)", "Fruits", 140), ("Watermelon (each)", "Fruits", 70),
    ("Potatoes (1 kg)", "Vegetables", 35), ("Onions (1 kg)", "Vegetables", 40), ("Tomatoes (1 kg)", "Vegetables", 45),
    ("Carrots (500 g)", "Vegetables", 30), ("Spinach (bunch)", "Vegetables", 20), ("Cauliflower (each)", "Vegetables", 40),
    ("Milk (1 L)", "Dairy", 58), ("Curd (500 g)", "Dairy", 40), ("Butter (100 g)", "Dairy", 56),
    ("Cheese slices (200 g)", "Dairy", 130), ("Paneer (200 g)", "Dairy", 90), ("Eggs (dozen)", "Dairy", 78),
    ("White bread", "Bakery", 40), ("Brown bread", "Bakery", 50), ("Burger buns (6)", "Bakery", 45),
    ("Cake rusk", "Bakery", 60), ("Croissant", "Bakery", 35),
    ("Orange juice (1 L)", "Beverages", 110), ("Cola (2 L)", "Beverages", 95), ("Green tea (25 bags)", "Beverages", 160),
    ("Coffee (200 g)", "Beverages", 320), ("Mineral water (1 L)", "Beverages", 20), ("Energy drink", "Beverages", 125),
    ("Potato chips", "Snacks", 20), ("Salted peanuts", "Snacks", 45), ("Chocolate bar", "Snacks", 40),
    ("Cream biscuits", "Snacks", 30), ("Namkeen mix", "Snacks", 55), ("Popcorn", "Snacks", 35),
    ("Basmati rice (5 kg)", "Staples", 540), ("Wheat flour (5 kg)", "Staples", 240), ("Sugar (1 kg)", "Staples", 48),
    ("Salt (1 kg)", "Staples", 25), ("Toor dal (1 kg)", "Staples", 160), ("Cooking oil (1 L)", "Staples", 150),
    ("Tea leaves (250 g)", "Staples", 130),
    ("Dishwash liquid", "Household", 110), ("Detergent powder (1 kg)", "Household", 125), ("Floor cleaner", "Household", 150),
    ("Tissue rolls (4)", "Household", 90), ("Garbage bags", "Household", 70),
    ("Bath soap", "Personal care", 38), ("Shampoo", "Personal care", 180), ("Toothpaste", "Personal care", 95),
    ("Hand wash", "Personal care", 85), ("Face wash", "Personal care", 160),
    ("Frozen peas", "Frozen", 90), ("Ice cream tub", "Frozen", 220), ("Frozen paratha", "Frozen", 120),
    ("Chicken nuggets", "Frozen", 260)]
SUPPLIERS = [("Fresh Farms Pvt Ltd", "9830011122", "orders@freshfarms.example"), ("Daily Dairy Co", "9830022233", "sales@dailydairy.example"),
             ("Golden Grain Traders", "9830033344", "info@goldengrain.example"), ("Sweet Bakes", "9830044455", "hello@sweetbakes.example"),
             ("Cool Drinks Distributors", "9830055566", "orders@cooldrinks.example"), ("Snack Hub", "9830066677", "sales@snackhub.example"),
             ("CleanCare Supplies", "9830077788", "care@cleancare.example"), ("FrostLine Foods", "9830088899", "orders@frostline.example")]
CATEGORY_SUPPLIER = {"Fruits": 0, "Vegetables": 0, "Dairy": 1, "Staples": 2, "Bakery": 3, "Beverages": 4, "Snacks": 5,
                     "Household": 6, "Personal care": 6, "Frozen": 7}
CATEGORY_POPULARITY = {"Staples": 1.5, "Dairy": 1.7, "Vegetables": 1.5, "Fruits": 1.1, "Bakery": 1.2, "Beverages": 1.0,
                       "Snacks": 1.1, "Household": 0.5, "Personal care": 0.5, "Frozen": 0.45}
PERISHABLE = {"Fruits", "Vegetables", "Dairy", "Bakery"}


def seed(db_path, n_sales=650, days=180, seed_value=42, today=None):
    rng = random.Random(seed_value)
    today = today or date.today()
    init_db(db_path)
    db = connect(db_path)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        db.close()
        return False
    users = {}
    for name, pw, role in [("admin", "admin123", "admin"), ("cashier", "cashier123", "cashier"), ("cashier2", "cashier123", "cashier")]:
        users[name] = db.execute("INSERT INTO users (username, password_hash, role) VALUES (?,?,?)",
                                 (name, generate_password_hash(pw), role)).lastrowid
    sup_ids = [db.execute("INSERT INTO suppliers (name, phone, email) VALUES (?,?,?)", s).lastrowid for s in SUPPLIERS]

    weight, reorder, pids = {}, {}, []
    for name, cat, price in PRODUCTS:
        reorder_level = rng.choice([10, 15, 20, 25, 30])
        if cat in PERISHABLE:
            expiry = today + timedelta(days=rng.randint(3, 25))
        elif cat == "Frozen":
            expiry = today + timedelta(days=rng.randint(60, 200))
        else:
            expiry = today + timedelta(days=rng.randint(90, 400))
        pid = db.execute("INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id) VALUES (?,?,?,?,?,?,?)",
                         (name, cat, price, 0, reorder_level, expiry.isoformat(), sup_ids[CATEGORY_SUPPLIER[cat]])).lastrowid
        pids.append(pid)
        reorder[pid] = reorder_level
        weight[pid] = CATEGORY_POPULARITY[cat] * math.exp(rng.gauss(0, 0.5))
    slow = sorted((p for p in pids if PRODUCTS[p - 1][1] in ("Household", "Personal care", "Frozen")), key=lambda p: weight[p])[:6]

    day_weights = [1.4 if (today - timedelta(days=d)).weekday() >= 5 else 1.0 for d in range(days)]
    offsets = sorted(rng.choices(range(days), day_weights, k=n_sales), reverse=True)  # oldest first
    sold = {p: 0 for p in pids}
    cashiers = [users["cashier"], users["cashier2"]]
    for off in offsets:
        when = datetime.combine(today - timedelta(days=off), datetime.min.time()) + timedelta(
            hours=rng.randint(9, 20), minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
        eligible = [p for p in pids if not (p in slow and off < 40)]
        picks, seen = [], set()
        for p in rng.choices(eligible, [weight[p] for p in eligible], k=rng.choices(range(1, 7), [18, 25, 25, 17, 10, 5])[0]):
            if p not in seen:
                seen.add(p)
                picks.append(p)
        discount = rng.choices([0, 5, 10], [80, 14, 6])[0]
        lines = [(p, rng.choices(range(1, 6), [40, 28, 16, 10, 6])[0], PRODUCTS[p - 1][2]) for p in picks]
        subtotal = float(sum(q * pr for _, q, pr in lines))
        total = round(subtotal * (1 - discount / 100), 2)
        sale_id = db.execute("INSERT INTO sales (sale_date, sale_time, user_id, subtotal, discount_percent, total_amount) VALUES (?,?,?,?,?,?)",
                             (when.strftime("%Y-%m-%d"), when.strftime("%H:%M:%S"), rng.choice(cashiers), subtotal, discount, total)).lastrowid
        for p, q, pr in lines:
            db.execute("INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?,?,?,?)", (sale_id, p, q, pr))
            sold[p] += q

    # current stock after all sales: a few popular products are low or out of stock
    popular = sorted(pids, key=lambda p: -weight[p])[:25]
    low = set(rng.sample(popular, 9))
    for p in pids:
        stock = rng.randint(0, reorder[p] - 1) if p in low else reorder[p] + rng.randint(5, 150)
        db.execute("UPDATE products SET stock_qty = ? WHERE product_id = ?", (stock, p))
    db.commit()
    db.close()
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join("instance", "greenleaf.db"))
    ap.add_argument("--reset", action="store_true", help="delete the database first")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.db) or ".", exist_ok=True)
    if a.reset and os.path.exists(a.db):
        os.remove(a.db)
    print("Seeded." if seed(a.db) else "Database already has data. Use --reset to rebuild.")

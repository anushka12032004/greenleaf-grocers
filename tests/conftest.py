import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database  # noqa: E402
import models  # noqa: E402
from app import create_app  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    """A fresh, empty test database for every test (never touches the real database)."""
    app = create_app({"TESTING": True, "AUTO_SEED": False, "SECRET_KEY": "test", "DATABASE": str(tmp_path / "test.db")})
    with app.app_context():
        db = database.get_db()
        models.create_user(db, "admin", "admin123", "admin")
        models.create_user(db, "cashier", "cashier123", "cashier")
        db.execute("INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date) VALUES ('Milk', 'Dairy', 50, 20, 5, date('now', '+3 day'))")
        db.execute("INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date) VALUES ('Rice', 'Staples', 100, 3, 5, date('now', '+300 day'))")
        db.commit()
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with app.app_context():
        yield database.get_db()


def login(client, user="admin", password="admin123"):
    return client.post("/login", data={"username": user, "password": password}, follow_redirects=True)

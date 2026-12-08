"""GreenLeaf Grocers - Inventory & Sales Management System (Flask + SQLite)."""
import os

from flask import Flask, g, render_template, session

import database
import models
import seed_data
from utils import money


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
        DATABASE=os.environ.get("DATABASE", os.path.join(app.instance_path, "greenleaf.db")),
        AUTO_SEED=True, MAX_CONTENT_LENGTH=2 * 1024 * 1024)
    if test_config:
        app.config.update(test_config)
    os.makedirs(os.path.dirname(app.config["DATABASE"]) or ".", exist_ok=True)

    database.init_db(app.config["DATABASE"])
    if app.config["AUTO_SEED"]:
        seed_data.seed(app.config["DATABASE"])          # only fills an empty database
    database.init_app(app)

    @app.before_request
    def load_user():
        uid = session.get("user_id")
        g.user = database.get_db().execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone() if uid else None

    app.jinja_env.filters["money"] = money

    from routes import auth, billing, main, products, reports
    for bp in (auth, main, products, billing, reports):
        app.register_blueprint(bp)

    def error_page(code, title, text):
        return render_template("error.html", code=code, title=title, text=text), code

    @app.errorhandler(403)
    def forbidden(_e):
        return error_page(403, "Not allowed", "You do not have permission to open this page.")

    @app.errorhandler(404)
    def not_found(_e):
        return error_page(404, "Page not found", "We could not find what you were looking for.")

    @app.errorhandler(413)
    def too_big(_e):
        return error_page(413, "File too large", "Please upload a file smaller than 2 MB.")

    @app.errorhandler(500)
    def server_error(_e):
        return error_page(500, "Something went wrong", "The error was logged. Please go back and try again.")

    return app


if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1")

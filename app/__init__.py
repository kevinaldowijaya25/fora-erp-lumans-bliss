import os
from flask import Flask, jsonify
from .db import init_db, close_db, connect


def create_app(config=None):
    app = Flask(__name__, static_folder="static", static_url_path="")
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
        DATABASE_PATH=os.environ.get("DATABASE_PATH", "data/erp.db"),
        SEED_DEMO=os.environ.get("SEED_DEMO", "1") == "1",
        TOKEN_HOURS=8,
    )
    if config:
        app.config.update(config)
    if app.config["SECRET_KEY"] == "dev-secret-change-me" and not app.config.get("TESTING"):
        app.logger.warning("SECRET_KEY masih default! Ganti di file .env sebelum produksi.")

    db_dir = os.path.dirname(os.path.abspath(app.config["DATABASE_PATH"]))
    os.makedirs(db_dir, exist_ok=True)
    init_db(app.config["DATABASE_PATH"], seed=app.config["SEED_DEMO"])
    app.teardown_appcontext(close_db)

    from .api import bp
    app.register_blueprint(bp)

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/health")
    def health():
        con = connect(app.config["DATABASE_PATH"])
        try:
            con.execute("SELECT 1").fetchone()
        finally:
            con.close()
        return jsonify(status="ok")

    @app.errorhandler(404)
    def not_found(e):
        return jsonify(error="Endpoint tidak ditemukan"), 404

    @app.errorhandler(405)
    def not_allowed(e):
        return jsonify(error="Metode tidak diizinkan"), 405

    @app.errorhandler(500)
    def server_error(e):
        return jsonify(error="Terjadi kesalahan pada server"), 500

    return app

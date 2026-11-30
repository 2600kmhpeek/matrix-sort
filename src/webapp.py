"""Flask-приложение с REST API хранилища (веб-интерфейс добавляется отдельно)."""
import os

from flask import Flask, g

from src import repository
from src.api import api_bp
from src.database import (DEFAULT_DB_URL, init_db, make_engine,
                          make_session_factory)


def create_app(database_url: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "matrix-sort-dev")
    app.config["DATABASE_URL"] = database_url or os.environ.get(
        "MATRIX_DB_URL", DEFAULT_DB_URL)

    engine = make_engine(app.config["DATABASE_URL"])
    init_db(engine)
    app.extensions["db_engine"] = engine
    app.extensions["session_factory"] = make_session_factory(engine)
    app.register_blueprint(api_bp)

    @app.before_request
    def open_session():
        g.db = app.extensions["session_factory"]()
        g.user = repository.get_or_create_user(g.db, "student")
        g.settings = repository.get_settings(g.db, g.user)

    @app.teardown_appcontext
    def close_session(exception=None):
        session = g.pop("db", None)
        if session is not None:
            session.close()

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050)

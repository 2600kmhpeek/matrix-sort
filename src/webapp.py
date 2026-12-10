"""Веб-приложение: интеллектуальный интерфейс и REST API."""
import os

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, url_for)

from src import analytics, expert_system, repository
from src.api import api_bp
from src.database import (DEFAULT_DB_URL, init_db, make_engine,
                          make_session_factory)


def parse_matrix_text(text: str) -> list[list[float]]:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    if not lines:
        raise ValueError("Введите хотя бы одну строку матрицы")
    values = []
    for line_number, line in enumerate(lines, start=1):
        try:
            values.append([float(token.replace(",", "."))
                           for token in line.split()])
        except ValueError:
            raise ValueError(f"Строка {line_number}: все элементы должны быть числами")
    return values


def parse_tags(text: str) -> list[str]:
    return [part.strip().lower() for part in (text or "").split(",") if part.strip()]


def create_app(database_url: str | None = None) -> Flask:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = Flask(__name__, template_folder=os.path.join(base_dir, "templates"),
                static_folder=os.path.join(base_dir, "static"))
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

    @app.get("/")
    def index():
        query = request.args.get("q", "")
        tag = request.args.get("tag", "")
        try:
            page = max(int(request.args.get("page", 1)), 1)
        except ValueError:
            page = 1
        data = repository.list_matrices(
            g.db, g.user, search=query, tag=tag,
            order=g.settings.sort_order, page=page,
            page_size=g.settings.page_size)
        return render_template(
            "index.html", data=data, stats=repository.global_stats(g.db, g.user),
            tags=repository.list_tags(g.db, g.user), query=query, tag=tag,
            settings=g.settings, user=g.user)

    @app.post("/matrices")
    def create_matrix_view():
        title = request.form.get("title", "")
        tags = parse_tags(request.form.get("tags", ""))
        try:
            values = parse_matrix_text(request.form.get("matrix", ""))
            item = repository.create_matrix(g.db, g.user, title, values, tags)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("index"))
        flash("Матрица сохранена", "success")
        return redirect(url_for("matrix_detail", matrix_id=item["id"]))

    @app.get("/matrices/<int:matrix_id>")
    def matrix_detail(matrix_id: int):
        item = repository.get_matrix(g.db, g.user, matrix_id)
        if item is None:
            abort(404)
        analysis = analytics.analyze_matrix(item["matrix"])
        expert = expert_system.analyze_record(item)
        return render_template("matrix_detail.html", item=item,
                               analysis=analysis, expert=expert,
                               settings=g.settings, user=g.user)

    @app.post("/matrices/<int:matrix_id>/delete")
    def delete_matrix_view(matrix_id: int):
        if not repository.delete_matrix(g.db, g.user, matrix_id):
            abort(404)
        flash("Матрица удалена", "success")
        return redirect(url_for("index"))

    @app.post("/settings")
    def settings_view():
        try:
            page_size = int(request.form.get("page_size", g.settings.page_size))
            repository.update_settings(
                g.db, g.user,
                sort_order=request.form.get("sort_order"),
                page_size=page_size,
                theme=request.form.get("theme"))
            flash("Настройки сохранены", "success")
        except (ValueError, TypeError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("index"))

    @app.template_filter("num")
    def num_filter(value):
        return f"{float(value):.3f}"

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050, debug=True)

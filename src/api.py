"""REST API для доступа к хранилищу матриц."""
from flask import Blueprint, g, jsonify, request

from src import analytics, expert_system, repository

API_VERSION = "1.2"
api_bp = Blueprint("api", __name__, url_prefix="/api")


def error(code: str, message: str, status: int = 400):
    return jsonify({"status": "error", "code": code, "message": message}), status


def _paginate_args():
    try:
        page = int(request.args.get("page", 1))
        page_size = int(request.args.get("page_size", 10))
    except ValueError:
        raise ValueError("Параметры page и page_size должны быть целыми")
    return page, page_size


@api_bp.get("/health")
def health():
    return jsonify({"status": "ok", "version": API_VERSION,
                    "database": "sqlite"})


@api_bp.get("/stats")
def stats():
    return jsonify(repository.global_stats(g.db, g.user))


@api_bp.get("/matrices")
def list_matrices():
    try:
        page, page_size = _paginate_args()
    except ValueError as exc:
        return error("INVALID_QUERY", str(exc))
    data = repository.list_matrices(
        g.db, g.user,
        search=request.args.get("q", ""),
        tag=request.args.get("tag", ""),
        order=request.args.get("order", g.settings.sort_order),
        page=page, page_size=page_size,
    )
    return jsonify(data)


@api_bp.post("/matrices")
def create_matrix():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("BAD_JSON", "Тело запроса должно быть JSON-объектом")
    if "matrix" not in body:
        return error("MISSING_FIELD", "Поле 'matrix' обязательно")
    tags = body.get("tags", [])
    if not isinstance(tags, (list, tuple)):
        return error("INVALID_TAGS", "Поле 'tags' должно быть списком")
    try:
        data = repository.create_matrix(
            g.db, g.user, body.get("title", "Без названия"),
            body["matrix"], tags)
    except ValueError as exc:
        return error("INVALID_DATA", str(exc))
    return jsonify(data), 201


@api_bp.get("/matrices/<int:matrix_id>")
def get_matrix(matrix_id: int):
    data = repository.get_matrix(g.db, g.user, matrix_id)
    if data is None:
        return error("NOT_FOUND", "Матрица не найдена", 404)
    return jsonify(data)


@api_bp.put("/matrices/<int:matrix_id>")
def update_matrix(matrix_id: int):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("BAD_JSON", "Тело запроса должно быть JSON-объектом")
    if "title" not in body and "tags" not in body:
        return error("MISSING_FIELD", "Нужно поле 'title' или 'tags'")
    if "tags" in body and not isinstance(body["tags"], (list, tuple)):
        return error("INVALID_TAGS", "Поле 'tags' должно быть списком")
    try:
        data = repository.update_matrix(
            g.db, g.user, matrix_id, body.get("title"), body.get("tags"))
    except ValueError as exc:
        return error("INVALID_DATA", str(exc))
    if data is None:
        return error("NOT_FOUND", "Матрица не найдена", 404)
    return jsonify(data)


@api_bp.delete("/matrices/<int:matrix_id>")
def delete_matrix(matrix_id: int):
    if not repository.delete_matrix(g.db, g.user, matrix_id):
        return error("NOT_FOUND", "Матрица не найдена", 404)
    return "", 204


@api_bp.get("/matrices/<int:matrix_id>/analysis")
def analysis(matrix_id: int):
    data = repository.get_matrix(g.db, g.user, matrix_id)
    if data is None:
        return error("NOT_FOUND", "Матрица не найдена", 404)
    steps = request.args.get("steps", 3)
    try:
        steps = max(1, min(int(steps), 10))
    except ValueError:
        return error("INVALID_QUERY", "Параметр steps должен быть целым")
    result = analytics.analyze_matrix(data["matrix"], steps)
    return jsonify({"matrix_id": matrix_id, **result})


@api_bp.get("/matrices/<int:matrix_id>/expert")
def expert(matrix_id: int):
    data = repository.get_matrix(g.db, g.user, matrix_id)
    if data is None:
        return error("NOT_FOUND", "Матрица не найдена", 404)
    result = expert_system.analyze_record(data)
    return jsonify({
        "matrix_id": matrix_id,
        "recommendations": result["recommendations"],
        "applied_rules": result["applied_rules"],
        "facts": result["facts"],
    })

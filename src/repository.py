"""Слой доступа к данным: матрицы, теги, настройки, статистика."""
from math import ceil
from time import perf_counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from src.models import (Matrix, MatrixElement, ResultElement, SortRun, Tag,
                        User, UserSettings)
from src.service import validate_matrix

MAX_TITLE = 120
MAX_TAG = 40
SORT_ORDERS = {"asc", "desc"}
THEMES = {"light", "dark"}


def get_or_create_user(session: Session, username: str = "student") -> User:
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(username=username, display_name="Студент")
        user.settings = UserSettings()
        session.add(user)
        session.commit()
    return user


def get_settings(session: Session, user: User) -> UserSettings:
    if user.settings is None:
        user.settings = UserSettings()
        session.commit()
    return user.settings


def update_settings(session: Session, user: User, sort_order: str | None = None,
                    page_size: int | None = None,
                    theme: str | None = None) -> UserSettings:
    settings = get_settings(session, user)
    if sort_order is not None:
        if sort_order not in SORT_ORDERS:
            raise ValueError("Порядок сортировки: asc или desc")
        settings.sort_order = sort_order
    if page_size is not None:
        if not 1 <= page_size <= 50:
            raise ValueError("Размер страницы должен быть от 1 до 50")
        settings.page_size = page_size
    if theme is not None:
        if theme not in THEMES:
            raise ValueError("Тема: light или dark")
        settings.theme = theme
    session.commit()
    return settings


def _normalize_tags(tags) -> list[str]:
    if not tags:
        return []
    result = []
    for raw in tags:
        name = str(raw).strip().lower()
        if not name:
            continue
        if len(name) > MAX_TAG:
            raise ValueError(f"Метка длиннее {MAX_TAG} символов")
        if name not in result:
            result.append(name)
    return result


def _get_or_create_tag(session: Session, name: str) -> Tag:
    tag = session.scalar(select(Tag).where(Tag.name == name))
    if tag is None:
        tag = Tag(name=name)
        session.add(tag)
    return tag


def _matrix_summary(matrix: Matrix) -> dict:
    values = [element.value for element in matrix.elements]
    return {
        "id": matrix.id,
        "title": matrix.title,
        "rows": matrix.rows,
        "cols": matrix.cols,
        "mean": round(sum(values) / len(values), 4) if values else 0.0,
        "max": max(values) if values else 0.0,
        "created_at": matrix.created_at.isoformat(timespec="seconds"),
        "tags": sorted(tag.name for tag in matrix.tags),
    }


def matrix_to_dict(matrix: Matrix) -> dict:
    run = matrix.runs[0] if matrix.runs else None
    data = _matrix_summary(matrix)
    data.update({
        "matrix": matrix.values,
        "sorted": [item.value for item in run.results] if run else [],
        "run": {
            "id": run.id,
            "order": run.order,
            "duration_ms": round(run.duration_ms, 4),
            "created_at": run.created_at.isoformat(timespec="seconds"),
        } if run else None,
    })
    return data


def create_matrix(session: Session, user: User, title: str, values,
                  tags=None) -> dict:
    matrix_values, problem = validate_matrix({"matrix": values})
    if problem:
        raise ValueError(problem[1])
    title = (title or "").strip() or "Без названия"
    if len(title) > MAX_TITLE:
        raise ValueError(f"Название длиннее {MAX_TITLE} символов")

    matrix = Matrix(owner=user, title=title)
    session.add(matrix)
    for row_idx, row in enumerate(matrix_values):
        for col_idx, value in enumerate(row):
            matrix.elements.append(MatrixElement(
                row_idx=row_idx, col_idx=col_idx, value=float(value)))
    matrix.tags = [_get_or_create_tag(session, name)
                   for name in _normalize_tags(tags)]

    started = perf_counter()
    flat = sorted((element.value for element in matrix.elements), reverse=True)
    duration = (perf_counter() - started) * 1000
    run = SortRun(order="desc", duration_ms=duration)
    run.results = [ResultElement(position=index, value=value)
                   for index, value in enumerate(flat)]
    matrix.runs.append(run)

    session.commit()
    return matrix_to_dict(matrix)


def list_matrices(session: Session, user: User, search: str = "",
                  tag: str = "", order: str = "desc", page: int = 1,
                  page_size: int = 10) -> dict:
    order = order if order in SORT_ORDERS else "desc"
    page = max(int(page or 1), 1)
    page_size = min(max(int(page_size or 10), 1), 50)

    query = select(Matrix).where(Matrix.owner_id == user.id)
    if tag:
        query = query.join(Matrix.tags).where(Tag.name == tag.strip().lower())
    query = query.options(selectinload(Matrix.elements),
                          selectinload(Matrix.tags))

    items = list(session.scalars(query).unique().all())
    if search:
        needle = search.strip().lower()
        items = [matrix for matrix in items if needle in matrix.title.lower()]
    items.sort(key=lambda matrix: (matrix.created_at, matrix.id),
               reverse=(order == "desc"))
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start:start + page_size]
    return {
        "items": [_matrix_summary(matrix) for matrix in page_items],
        "total": total,
        "page": page,
        "pages": max(ceil(total / page_size), 1),
        "page_size": page_size,
    }


def get_matrix(session: Session, user: User, matrix_id: int) -> dict | None:
    matrix = session.scalar(
        select(Matrix)
        .where(Matrix.id == matrix_id, Matrix.owner_id == user.id)
        .options(selectinload(Matrix.elements), selectinload(Matrix.tags),
                 selectinload(Matrix.runs).selectinload(SortRun.results)))
    return matrix_to_dict(matrix) if matrix else None


def update_matrix(session: Session, user: User, matrix_id: int,
                  title: str | None = None, tags=None) -> dict | None:
    matrix = session.scalar(
        select(Matrix)
        .where(Matrix.id == matrix_id, Matrix.owner_id == user.id)
        .options(selectinload(Matrix.elements), selectinload(Matrix.tags),
                 selectinload(Matrix.runs).selectinload(SortRun.results)))
    if matrix is None:
        return None
    if title is not None:
        title = title.strip()
        if not title:
            raise ValueError("Название не может быть пустым")
        if len(title) > MAX_TITLE:
            raise ValueError(f"Название длиннее {MAX_TITLE} символов")
        matrix.title = title
    if tags is not None:
        matrix.tags = [_get_or_create_tag(session, name)
                       for name in _normalize_tags(tags)]
    session.commit()
    return matrix_to_dict(matrix)


def delete_matrix(session: Session, user: User, matrix_id: int) -> bool:
    matrix = session.scalar(
        select(Matrix).where(Matrix.id == matrix_id,
                             Matrix.owner_id == user.id))
    if matrix is None:
        return False
    session.delete(matrix)
    session.commit()
    return True


def list_tags(session: Session, user: User) -> list[str]:
    rows = session.scalars(
        select(Tag.name).join(Tag.matrices)
        .where(Matrix.owner_id == user.id).distinct().order_by(Tag.name)).all()
    return list(rows)


def global_stats(session: Session, user: User) -> dict:
    matrices = session.scalar(
        select(func.count(Matrix.id)).where(Matrix.owner_id == user.id)) or 0
    elements = session.scalar(
        select(func.count(MatrixElement.matrix_id))
        .join(Matrix, Matrix.id == MatrixElement.matrix_id)
        .where(Matrix.owner_id == user.id)) or 0
    avg_duration = session.scalar(
        select(func.avg(SortRun.duration_ms))
        .join(Matrix, Matrix.id == SortRun.matrix_id)
        .where(Matrix.owner_id == user.id))
    return {
        "matrices": matrices,
        "elements": elements,
        "avg_sort_ms": round(float(avg_duration), 4) if avg_duration else 0.0,
    }

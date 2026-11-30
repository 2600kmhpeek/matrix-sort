"""Тесты хранилища: модели, CRUD, связи, настройки, статистика."""
import pytest
from sqlalchemy import func, select

from src.database import init_db, make_engine, make_session_factory
from src.models import Matrix, MatrixElement, SortRun, User
from src.repository import (create_matrix, delete_matrix, get_matrix,
                            get_or_create_user, get_settings, global_stats,
                            list_matrices, list_tags, update_matrix,
                            update_settings)


@pytest.fixture
def session(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(engine)
    session = make_session_factory(engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def user(session):
    return get_or_create_user(session, "student")


def test_user_and_default_settings(session, user):
    settings = get_settings(session, user)
    assert user.username == "student"
    assert settings.sort_order == "desc"
    assert settings.page_size == 10
    assert settings.theme == "light"


def test_settings_update(session, user):
    settings = update_settings(session, user, sort_order="asc", page_size=5,
                               theme="dark")
    assert (settings.sort_order, settings.page_size, settings.theme) == (
        "asc", 5, "dark")


@pytest.mark.parametrize("field,value", [
    ("sort_order", "up"), ("page_size", 0), ("page_size", 51),
    ("theme", "blue"),
])
def test_settings_validation(session, user, field, value):
    with pytest.raises(ValueError):
        update_settings(session, user, **{field: value})


def test_create_matrix_and_relations(session, user):
    data = create_matrix(session, user, "Пример", [[1, 2], [3, 4]],
                         ["Демо", "демо", "тест"])
    assert data["rows"] == 2 and data["cols"] == 2
    assert data["matrix"] == [[1.0, 2.0], [3.0, 4.0]]
    assert data["sorted"] == [4.0, 3.0, 2.0, 1.0]
    assert data["tags"] == ["демо", "тест"]
    assert data["run"]["order"] == "desc"
    matrix = session.get(Matrix, data["id"])
    assert len(matrix.elements) == 4
    assert len(matrix.runs) == 1
    assert len(matrix.runs[0].results) == 4


def test_validation_rejects_bad_matrix(session, user):
    with pytest.raises(ValueError):
        create_matrix(session, user, "Плохо", [])
    with pytest.raises(ValueError):
        create_matrix(session, user, "Плохо", [[1, 2], [3]])
    with pytest.raises(ValueError):
        create_matrix(session, user, "Плохо", [[1, "a"]])


def test_list_search_tag_and_order(session, user):
    create_matrix(session, user, "Альфа", [[1]], ["one"])
    create_matrix(session, user, "Бета", [[2]], ["two"])
    assert list_matrices(session, user)["total"] == 2
    assert list_matrices(session, user, search="аль")["total"] == 1
    assert list_matrices(session, user, tag="two")["total"] == 1
    assert list_matrices(session, user, order="asc")["items"][0]["title"] == "Альфа"
    page = list_matrices(session, user, page=2, page_size=1)
    assert page["page"] == 2 and page["pages"] == 2


def test_get_update_delete(session, user):
    data = create_matrix(session, user, "Старое", [[1, 2]], ["old"])
    updated = update_matrix(session, user, data["id"], "Новое", ["new"])
    assert updated["title"] == "Новое"
    assert updated["tags"] == ["new"]
    assert get_matrix(session, user, data["id"])["title"] == "Новое"
    assert delete_matrix(session, user, data["id"]) is True
    assert get_matrix(session, user, data["id"]) is None
    assert delete_matrix(session, user, data["id"]) is False


def test_cascade_delete_elements_and_runs(session, user):
    data = create_matrix(session, user, "Удалить", [[1, 2]], ["x"])
    assert delete_matrix(session, user, data["id"])
    assert session.scalar(select(func.count(MatrixElement.matrix_id))) == 0
    assert session.scalar(select(func.count(SortRun.id))) == 0
    assert session.scalar(select(func.count(Matrix.id))) == 0


def test_tags_and_global_stats(session, user):
    create_matrix(session, user, "A", [[1, 2]], ["a", "b"])
    create_matrix(session, user, "B", [[3]], ["b"])
    assert list_tags(session, user) == ["a", "b"]
    stats = global_stats(session, user)
    assert stats["matrices"] == 2
    assert stats["elements"] == 3
    assert stats["avg_sort_ms"] >= 0


def test_users_are_isolated(session, user):
    other = get_or_create_user(session, "other")
    create_matrix(session, user, "Моя", [[1]], ["mine"])
    assert list_matrices(session, other)["total"] == 0
    assert list_matrices(session, user)["total"] == 1
    assert session.scalar(select(func.count(User.id))) == 2

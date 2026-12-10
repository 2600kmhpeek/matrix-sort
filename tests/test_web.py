"""Тесты веб-интерфейса и сохранения пользовательских настроек."""
import pytest

from src.database import make_session_factory
from src.models import UserSettings
from src.webapp import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'web.db'}")
    app.config.update(TESTING=True)
    yield app
    app.extensions["db_engine"].dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def test_index_empty(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Пока нет сохранённых матриц" in response.get_data(as_text=True)


def test_create_matrix_through_form(client):
    response = client.post("/matrices", data={
        "title": "Из формы",
        "matrix": "1 2\n3 4",
        "tags": "форма, демо",
    }, follow_redirects=True)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Из формы" in page
    assert "Элементы по убыванию" in page
    assert "Анализ и прогноз" in page
    assert "Экспертная система" in page


def test_invalid_form_shows_error(client):
    response = client.post("/matrices", data={
        "title": "Плохо", "matrix": "1 2\n3", "tags": "",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Строки матрицы имеют разную длину" in response.get_data(as_text=True)


def test_settings_saved_to_database(client, app):
    response = client.post("/settings", data={
        "sort_order": "asc", "page_size": "5", "theme": "dark",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "theme-dark" in response.get_data(as_text=True)
    engine = app.extensions["db_engine"]
    session = make_session_factory(engine)()
    try:
        settings = session.query(UserSettings).filter_by(user_id=1).one()
        assert (settings.sort_order, settings.page_size, settings.theme) == (
            "asc", 5, "dark")
    finally:
        session.close()


def test_delete_from_web(client):
    client.post("/matrices", data={"title": "Удалить", "matrix": "1", "tags": ""})
    response = client.post("/matrices/1/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "Пока нет сохранённых матриц" in response.get_data(as_text=True)


def test_detail_not_found(client):
    assert client.get("/matrices/999").status_code == 404

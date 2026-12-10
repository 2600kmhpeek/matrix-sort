"""Тесты REST API: CRUD, фильтры, анализ, ошибки."""
import pytest

from src.webapp import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'api.db'}")
    app.config.update(TESTING=True)
    yield app
    app.extensions["db_engine"].dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def create(client, title="Тест", matrix=None, tags=None):
    return client.post("/api/matrices", json={
        "title": title,
        "matrix": matrix if matrix is not None else [[1, 2], [3, 4]],
        "tags": tags or [],
    })


def test_health_and_stats(client):
    assert client.get("/api/health").get_json()["status"] == "ok"
    stats = client.get("/api/stats").get_json()
    assert stats["matrices"] == 0


def test_create_and_get(client):
    response = create(client, "Матрица", [[3, 1], [2, 4]], ["api"])
    assert response.status_code == 201
    body = response.get_json()
    assert body["sorted"] == [4.0, 3.0, 2.0, 1.0]
    matrix_id = body["id"]
    fetched = client.get(f"/api/matrices/{matrix_id}")
    assert fetched.status_code == 200
    assert fetched.get_json()["matrix"] == [[3.0, 1.0], [2.0, 4.0]]


def test_list_filters_and_pagination(client):
    create(client, "Альфа", [[1]], ["one"])
    create(client, "Бета", [[2]], ["two"])
    data = client.get("/api/matrices?q=аль").get_json()
    assert data["total"] == 1
    assert client.get("/api/matrices?tag=two").get_json()["total"] == 1
    page = client.get("/api/matrices?page=2&page_size=1").get_json()
    assert page["page"] == 2 and page["pages"] == 2


def test_update_and_delete(client):
    matrix_id = create(client).get_json()["id"]
    updated = client.put(f"/api/matrices/{matrix_id}",
                         json={"title": "Новое", "tags": ["new"]})
    assert updated.status_code == 200
    assert updated.get_json()["title"] == "Новое"
    assert updated.get_json()["tags"] == ["new"]
    assert client.delete(f"/api/matrices/{matrix_id}").status_code == 204
    assert client.get(f"/api/matrices/{matrix_id}").status_code == 404


def test_analysis_endpoint(client):
    matrix_id = create(client, matrix=[[1, 2, 3]]).get_json()["id"]
    data = client.get(f"/api/matrices/{matrix_id}/analysis?steps=2").get_json()
    assert data["stats"]["count"] == 3
    assert len(data["forecast"]) == 2
    assert data["sorted"] == [3.0, 2.0, 1.0]


@pytest.mark.parametrize("payload,code", [
    ({"title": "x"}, "MISSING_FIELD"),
    ({"matrix": []}, "INVALID_DATA"),
    ({"matrix": [[1], [2, 3]]}, "INVALID_DATA"),
    ({"matrix": [[1, "a"]]}, "INVALID_DATA"),
    ({"matrix": [[1]], "tags": "api"}, "INVALID_TAGS"),
])
def test_create_validation(client, payload, code):
    response = client.post("/api/matrices", json=payload)
    assert response.status_code == 400
    assert response.get_json()["code"] == code


def test_bad_json(client):
    response = client.post("/api/matrices", data="not json",
                           content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["code"] == "BAD_JSON"


def test_not_found(client):
    assert client.get("/api/matrices/999").status_code == 404
    assert client.put("/api/matrices/999", json={"title": "x"}).status_code == 404
    assert client.delete("/api/matrices/999").status_code == 404
    assert client.get("/api/matrices/999/analysis").status_code == 404


def test_invalid_query(client):
    assert client.get("/api/matrices?page=x").status_code == 400
    create(client)
    assert client.get("/api/matrices/1/analysis?steps=x").status_code == 400


def test_expert_endpoint(client):
    matrix_id = create(client, "ЭС", [[1, 2], [3, 4]], ["expert"]).get_json()["id"]
    data = client.get(f"/api/matrices/{matrix_id}/expert").get_json()
    assert data["matrix_id"] == matrix_id
    assert data["recommendations"]
    assert data["applied_rules"]
    assert data["facts"]["size"] == 4
    assert client.get("/api/matrices/999/expert").status_code == 404

"""Тесты CRM-адаптера с имитацией ответов сервера."""
import json

import pytest
import requests

from src import crm_client
from src.database import init_db, make_engine, make_session_factory
from src.repository import create_matrix, get_or_create_user


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"HTTP {self.status}")

    def json(self):
        return self.payload


class FakeCRM:
    def __init__(self):
        self.contacts = []
        self.deals = []
        self.notes = []
        self.calls = []

    @staticmethod
    def _matches(record, filters):
        for key, expected in filters.items():
            actual = record.get(key)
            if isinstance(actual, list):
                if not any(isinstance(item, dict)
                           and item.get("VALUE") == expected for item in actual):
                    return False
            elif actual != expected:
                return False
        return True

    def post(self, url, json=None, timeout=None):
        method = url.rsplit("/", 1)[-1].replace(".json", "")
        payload = json or {}
        fields = payload.get("fields", payload)
        self.calls.append(method)
        if method == "crm.contact.add":
            new_id = len(self.contacts) + 1
            self.contacts.append({"ID": new_id, **fields})
            return FakeResponse({"result": new_id})
        if method == "crm.contact.list":
            filters = payload.get("filter", {})
            return FakeResponse({"result": [
                item for item in self.contacts if self._matches(item, filters)]})
        if method == "crm.deal.add":
            new_id = len(self.deals) + 1
            self.deals.append({"ID": new_id, **fields})
            return FakeResponse({"result": new_id})
        if method == "crm.deal.list":
            filters = payload.get("filter", {})
            return FakeResponse({"result": [
                item for item in self.deals if self._matches(item, filters)]})
        if method == "crm.deal.update":
            deal_id = int(payload.get("id", 0))
            for item in self.deals:
                if item.get("ID") == deal_id:
                    item.update(fields)
                    return FakeResponse({"result": True})
            return FakeResponse({"error": "deal not found"}, 404)
        if method == "crm.note.add":
            new_id = len(self.notes) + 1
            self.notes.append({"ID": new_id, **fields})
            return FakeResponse({"result": new_id})
        return FakeResponse({"result": {"method": method}})


@pytest.fixture
def crm(monkeypatch):
    fake = FakeCRM()
    monkeypatch.setattr(crm_client.requests, "post", fake.post)
    return fake


@pytest.fixture
def config(tmp_path):
    return {
        "crm_base_url": "http://mock/rest/1/test",
        "timeout": 1.0,
        "log_file": str(tmp_path / "crm_sync.log"),
    }


@pytest.fixture
def record():
    return {
        "id": 1,
        "title": "Матрица 2 × 2",
        "rows": 2,
        "cols": 2,
        "matrix": [[1, 2], [3, 4]],
        "run": {"duration_ms": 1.0},
    }


def test_sync_creates_contact_deal_note(crm, config, record):
    crm_client.setup_logging(config["log_file"])
    result = crm_client.sync_matrix(record, config)
    assert result["status"] == "created"
    assert result["contact_status"] == "created"
    assert result["note_id"] == 1
    assert len(crm.contacts) == 1
    assert len(crm.deals) == 1
    assert len(crm.notes) == 1
    assert "Эксперт" in crm.notes[0]["COMMENT"]
    assert "Элементы по убыванию" in crm.notes[0]["COMMENT"]
    log = open(config["log_file"], encoding="utf-8").read()
    assert "operation=crm.deal.add status=ok" in log
    assert "operation=crm.note.add status=ok" in log


def test_repeated_sync_updates_without_duplicates(crm, config, record):
    crm_client.setup_logging(config["log_file"])
    first = crm_client.sync_matrix(record, config)
    second = crm_client.sync_matrix(record, config)
    assert first["status"] == "created"
    assert second["status"] == "updated"
    assert second["contact_status"] == "reused"
    assert second["deal_id"] == first["deal_id"]
    assert len(crm.contacts) == 1
    assert len(crm.deals) == 1
    assert len(crm.notes) == 1


def test_two_matrices_reuse_contact(crm, config, record):
    crm_client.setup_logging(config["log_file"])
    second_record = dict(record, id=2, title="Вторая матрица",
                         matrix=[[5, 6], [7, 8]])
    crm_client.sync_matrix(record, config)
    crm_client.sync_matrix(second_record, config)
    assert len(crm.contacts) == 1
    assert len(crm.deals) == 2
    assert len(crm.notes) == 2
    assert {deal["EXTERNAL_ID"] for deal in crm.deals} == {"matrix-1", "matrix-2"}


def test_connection_error_is_logged(monkeypatch, config, record):
    def fail(*args, **kwargs):
        raise requests.exceptions.ConnectionError("нет соединения")

    monkeypatch.setattr(crm_client.requests, "post", fail)
    crm_client.setup_logging(config["log_file"])
    with pytest.raises(crm_client.CrmError):
        crm_client.sync_matrix(record, config)
    log = open(config["log_file"], encoding="utf-8").read()
    assert "status=error" in log
    assert "crm.contact.list" in log


def test_http_error_raises_crm_error(monkeypatch, config, record):
    monkeypatch.setattr(crm_client.requests, "post",
                        lambda *a, **k: FakeResponse({"error": "boom"}, 500))
    crm_client.setup_logging(config["log_file"])
    with pytest.raises(crm_client.CrmError):
        crm_client.sync_matrix(record, config)


def test_error_payload_raises_crm_error(monkeypatch, config, record):
    monkeypatch.setattr(crm_client.requests, "post",
                        lambda *a, **k: FakeResponse({"error": "bad"}, 200))
    crm_client.setup_logging(config["log_file"])
    with pytest.raises(crm_client.CrmError):
        crm_client.sync_matrix(record, config)


def test_load_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "crm_base_url": "http://127.0.0.1:8080/rest/1/test/",
        "timeout": 2.5,
    }), encoding="utf-8")
    config = crm_client.load_config(path)
    assert config["crm_base_url"] == "http://127.0.0.1:8080/rest/1/test"
    assert config["timeout"] == 2.5
    assert config["log_file"] == "crm_sync.log"


def test_load_config_validation(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"timeout": 5}), encoding="utf-8")
    with pytest.raises(ValueError):
        crm_client.load_config(path)
    path.write_text(json.dumps({"crm_base_url": "ftp://crm"}), encoding="utf-8")
    with pytest.raises(ValueError):
        crm_client.load_config(path)


def _seed_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MATRIX_DB_URL", f"sqlite:///{tmp_path / 'crm.db'}")
    engine = make_engine()
    init_db(engine)
    session = make_session_factory(engine)()
    user = get_or_create_user(session)
    record = create_matrix(session, user, "CRM матрица", [[1, 2], [3, 4]], [])
    session.close()
    engine.dispose()
    return record


def test_sync_matrix_by_id(tmp_path, monkeypatch, crm, config):
    record = _seed_db(tmp_path, monkeypatch)
    crm_client.setup_logging(config["log_file"])
    result = crm_client.sync_matrix_by_id(record["id"], config)
    assert result["matrix_id"] == record["id"]
    assert result["status"] == "created"
    with pytest.raises(crm_client.CrmError):
        crm_client.sync_matrix_by_id(999, config)


def test_sync_all(tmp_path, monkeypatch, crm, config):
    record = _seed_db(tmp_path, monkeypatch)
    crm_client.setup_logging(config["log_file"])
    results = crm_client.sync_all(config)
    assert len(results) == 1
    assert results[0]["matrix_id"] == record["id"]


def test_cli_main(tmp_path, monkeypatch, crm, capsys):
    record = _seed_db(tmp_path, monkeypatch)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "crm_base_url": "http://mock/rest/1/test",
        "timeout": 1,
        "log_file": str(tmp_path / "cli.log"),
    }), encoding="utf-8")
    code = crm_client.main(["--matrix", str(record["id"]),
                            "--config", str(config_path),
                            "--log", str(tmp_path / "cli.log")])
    assert code == 0
    output = capsys.readouterr().out
    assert "CRM матрица" in output
    assert "created" in output


def test_cli_main_missing_config(tmp_path, capsys):
    code = crm_client.main(["--config", str(tmp_path / "missing.json")])
    assert code == 1
    assert "Ошибка конфигурации" in capsys.readouterr().out

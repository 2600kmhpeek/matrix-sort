"""Тесты инициализации БД и демонстрационных данных."""

from src.database import (DEFAULT_DB_URL, database_url, init_db, make_engine,
                          make_session_factory, open_session)
from src.seed import seed


def test_seed_creates_examples_and_is_idempotent(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    init_db(engine)
    session = make_session_factory(engine)()
    try:
        assert seed(session) == 3
        assert seed(session) == 0
    finally:
        session.close()


def test_database_url_from_environment(monkeypatch):
    monkeypatch.setenv("MATRIX_DB_URL", "sqlite:///custom.db")
    assert database_url() == "sqlite:///custom.db"


def test_default_database_url(monkeypatch):
    monkeypatch.delenv("MATRIX_DB_URL", raising=False)
    assert database_url() == DEFAULT_DB_URL
    assert DEFAULT_DB_URL.startswith("sqlite:///")


def test_make_engine_creates_parent_directory(tmp_path):
    path = tmp_path / "nested" / "db.sqlite"
    engine = make_engine(f"sqlite:///{path}")
    init_db(engine)
    assert path.exists()


def test_open_session(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'open.db'}")
    init_db(engine)
    session = open_session(engine)
    try:
        assert session.is_active
    finally:
        session.close()

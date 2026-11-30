"""Подключение к БД и создание схемы."""
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from src.models import Base

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "matrix_sort.db"
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH}"


def database_url() -> str:
    """URL БД: переменная окружения или файл data/matrix_sort.db."""
    return os.environ.get("MATRIX_DB_URL", DEFAULT_DB_URL)


def make_engine(url: str | None = None):
    url = url or database_url()
    kwargs = {}
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        if path not in (":memory:", ""):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
    if url == "sqlite:///:memory:":
        kwargs = {"connect_args": {"check_same_thread": False},
                  "poolclass": StaticPool}
    return create_engine(url, future=True, **kwargs)


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def init_db(engine) -> None:
    Base.metadata.create_all(engine)


def open_session(engine) -> Session:
    return make_session_factory(engine)()


if __name__ == "__main__":
    engine = make_engine()
    init_db(engine)
    print(f"База данных готова: {engine.url}")

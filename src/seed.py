"""Тестовые данные для демонстрации хранилища."""
from sqlalchemy import func, select

from src.database import init_db, make_engine, make_session_factory
from src.models import Matrix
from src.repository import create_matrix, get_or_create_user

EXAMPLES = [
    ("Матрица 3 × 3", [[1, 2, 3], [4, 5, 6], [7, 8, 9]], ["демо", "3x3"]),
    ("Отрицательные значения", [[-1.5, 2.25], [0, -3.75]], ["демо", "дроби"]),
    ("Вектор-столбец", [[5], [2], [9], [1]], ["демо", "вектор"]),
]


def seed(session, username: str = "student") -> int:
    user = get_or_create_user(session, username)
    existing = session.scalar(
        select(func.count(Matrix.id)).where(Matrix.owner_id == user.id))
    if existing:
        return 0
    created = 0
    for title, values, tags in EXAMPLES:
        create_matrix(session, user, title, values, tags)
        created += 1
    return created


def main() -> None:
    engine = make_engine()
    init_db(engine)
    session = make_session_factory(engine)()
    try:
        count = seed(session)
        print(f"Добавлено матриц: {count}")
        print(f"База данных: {engine.url}")
    finally:
        session.close()


if __name__ == "__main__":
    main()

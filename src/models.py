"""Модели базы данных проекта «МатрСорт-16» (SQLAlchemy 2.0)."""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (DateTime, Float, ForeignKey, Integer, String, Table,
                        Column)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


matrix_tags = Table(
    "matrix_tags",
    Base.metadata,
    Column("matrix_id", ForeignKey("matrices.id", ondelete="CASCADE"),
           primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"),
           primary_key=True),
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False,
                                          index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow,
                                                 nullable=False)

    settings: Mapped[Optional["UserSettings"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan")
    matrices: Mapped[List["Matrix"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan")


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    sort_order: Mapped[str] = mapped_column(String(4), default="desc",
                                            nullable=False)
    page_size: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    theme: Mapped[str] = mapped_column(String(10), default="light",
                                       nullable=False)

    user: Mapped["User"] = relationship(back_populates="settings")


class Matrix(Base):
    __tablename__ = "matrices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow,
                                                 nullable=False)

    owner: Mapped["User"] = relationship(back_populates="matrices")
    elements: Mapped[List["MatrixElement"]] = relationship(
        back_populates="matrix", cascade="all, delete-orphan",
        order_by="MatrixElement.row_idx, MatrixElement.col_idx")
    runs: Mapped[List["SortRun"]] = relationship(
        back_populates="matrix", cascade="all, delete-orphan",
        order_by="SortRun.id.desc()")
    tags: Mapped[List["Tag"]] = relationship(
        secondary=matrix_tags, back_populates="matrices")

    @property
    def rows(self) -> int:
        return max((e.row_idx for e in self.elements), default=-1) + 1

    @property
    def cols(self) -> int:
        return max((e.col_idx for e in self.elements), default=-1) + 1

    @property
    def values(self) -> List[List[float]]:
        grid = [[0.0] * self.cols for _ in range(self.rows)]
        for element in self.elements:
            grid[element.row_idx][element.col_idx] = element.value
        return grid


class MatrixElement(Base):
    __tablename__ = "matrix_elements"

    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), primary_key=True)
    row_idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    col_idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)

    matrix: Mapped["Matrix"] = relationship(back_populates="elements")


class SortRun(Base):
    __tablename__ = "sort_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), nullable=False,
        index=True)
    order: Mapped[str] = mapped_column(String(4), default="desc",
                                       nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0,
                                               nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow,
                                                 nullable=False)

    matrix: Mapped["Matrix"] = relationship(back_populates="runs")
    results: Mapped[List["ResultElement"]] = relationship(
        back_populates="run", cascade="all, delete-orphan",
        order_by="ResultElement.position")


class ResultElement(Base):
    __tablename__ = "result_elements"

    run_id: Mapped[int] = mapped_column(
        ForeignKey("sort_runs.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)

    run: Mapped["SortRun"] = relationship(back_populates="results")


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)

    matrices: Mapped[List["Matrix"]] = relationship(
        secondary=matrix_tags, back_populates="tags")

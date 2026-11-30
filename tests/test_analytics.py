"""Тесты модуля анализа данных."""
import pytest

from src.analytics import analyze_matrix, compute_stats, flatten, forecast


def test_flatten_and_stats():
    values = flatten([[1, 2], [3, 4]])
    stats = compute_stats(values)
    assert stats["count"] == 4
    assert stats["min"] == 1.0
    assert stats["max"] == 4.0
    assert stats["mean"] == 2.5
    assert stats["median"] == 2.5
    assert stats["sum"] == 10.0


def test_stats_empty():
    stats = compute_stats([])
    assert stats["count"] == 0
    assert stats["mean"] == 0.0


@pytest.mark.parametrize("values,expected", [
    ([1], [1, 1, 1]),
    ([3, 2, 1], [0.0, -1.0, -2.0]),
    ([1, 2, 3], [0.0, -1.0, -2.0]),
])
def test_forecast_linear(values, expected):
    assert forecast(values) == expected


def test_forecast_empty():
    assert forecast([]) == [0.0, 0.0, 0.0]


def test_analyze_matrix():
    result = analyze_matrix([[3, 1], [2, 4]], steps=2)
    assert result["sorted"] == [4.0, 3.0, 2.0, 1.0]
    assert result["trend"] == "убывание"
    assert len(result["forecast"]) == 2
    assert result["stats"]["count"] == 4

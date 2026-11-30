"""Интеллектуальный анализ: статистика и прогноз по элементам матрицы."""
import numpy as np
import pandas as pd


def flatten(matrix) -> list[float]:
    return [float(value) for row in matrix for value in row]


def compute_stats(values) -> dict:
    series = pd.Series(values, dtype="float64")
    if series.empty:
        return {"count": 0, "min": 0.0, "max": 0.0, "mean": 0.0,
                "median": 0.0, "std": 0.0, "sum": 0.0}
    return {
        "count": int(series.count()),
        "min": float(series.min()),
        "max": float(series.max()),
        "mean": round(float(series.mean()), 4),
        "median": float(series.median()),
        "std": round(float(series.std(ddof=0)), 4),
        "sum": round(float(series.sum()), 4),
    }


def forecast(values, steps: int = 3) -> list[float]:
    """Линейный тренд по отсортированным по убыванию значениям."""
    ordered = sorted((float(value) for value in values), reverse=True)
    if not ordered:
        return [0.0] * steps
    if len(ordered) == 1:
        return [ordered[0]] * steps
    x = np.arange(len(ordered), dtype=float)
    y = np.asarray(ordered, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    result = []
    for position in range(len(ordered), len(ordered) + steps):
        value = round(float(slope * position + intercept), 4)
        result.append(0.0 if value == 0 else value)
    return result


def analyze_matrix(matrix, steps: int = 3) -> dict:
    values = flatten(matrix)
    ordered = sorted(values, reverse=True)
    stats = compute_stats(values)
    prediction = forecast(values, steps)
    slope = 0.0
    if len(ordered) >= 2:
        slope = float(np.polyfit(np.arange(len(ordered)), ordered, 1)[0])
    return {
        "stats": stats,
        "sorted": ordered,
        "forecast": prediction,
        "trend": "убывание" if slope < 0 else ("возрастание" if slope > 0 else "стабильно"),
    }

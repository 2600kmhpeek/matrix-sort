"""Продукционная экспертная система «МатрСорт-16».

База знаний хранится в rules.json, механизм вывода — прямой (forward
chaining): факты сопоставляются с условиями правил, сработавшие правила
пополняют рабочую память и формируют рекомендации с объяснением.
"""
import argparse
import json
from pathlib import Path

from src.analytics import compute_stats

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RULES = BASE_DIR / "rules.json"

OPERATORS = {
    "==": lambda left, right: left == right,
    "!=": lambda left, right: left != right,
    ">": lambda left, right: left > right,
    ">=": lambda left, right: left >= right,
    "<": lambda left, right: left < right,
    "<=": lambda left, right: left <= right,
    "in": lambda left, right: left in right,
    "not_in": lambda left, right: left not in right,
}

FACT_LABELS = {
    "size": "число элементов",
    "rows": "число строк",
    "cols": "число столбцов",
    "min": "минимум",
    "max": "максимум",
    "mean": "среднее",
    "std": "стандартное отклонение",
    "zeros": "число нулей",
    "negatives": "число отрицательных",
    "duplicates": "число повторов",
    "sparsity": "доля нулей",
    "duration_ms": "время сортировки, мс",
    "size_class": "класс размера",
    "is_sparse": "разреженная",
    "has_negative": "есть отрицательные",
    "is_constant": "постоянная",
    "is_vector": "вектор",
    "recommendations_count": "число рекомендаций",
}


def load_rules(path: str | Path | None = None) -> dict:
    path = Path(path) if path else DEFAULT_RULES
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    if isinstance(data, list):
        data = {"version": "1.0", "rules": data}
    validate_rules(data)
    return data


def save_rules(data: dict, path: str | Path | None = None) -> None:
    path = Path(path) if path else DEFAULT_RULES
    validate_rules(data)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def validate_rules(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise ValueError("Файл правил должен содержать список rules")
    ids = set()
    for rule in data["rules"]:
        validate_rule(rule)
        if rule["id"] in ids:
            raise ValueError(f"Повторяющийся идентификатор правила: {rule['id']}")
        ids.add(rule["id"])


def validate_rule(rule: dict) -> None:
    if not isinstance(rule, dict):
        raise ValueError("Правило должно быть объектом")
    for field in ("id", "name", "when", "then"):
        if field not in rule:
            raise ValueError(f"В правиле нет поля {field}")
    if not isinstance(rule["when"], list):
        raise ValueError("Поле when должно быть списком условий")
    for condition in rule["when"]:
        if not isinstance(condition, dict):
            raise ValueError("Условие должно быть объектом")
        if "fact" not in condition or "op" not in condition or "value" not in condition:
            raise ValueError("Условие должно содержать fact, op и value")
        if condition["op"] not in OPERATORS:
            raise ValueError(f"Неизвестная операция: {condition['op']}")
    if not isinstance(rule["then"], dict):
        raise ValueError("Поле then должно быть объектом")
    if not isinstance(rule["then"].get("set", {}), dict):
        raise ValueError("Поле then.set должно быть объектом")
    recommendation = rule["then"].get("recommendation", "")
    if recommendation and not isinstance(recommendation, str):
        raise ValueError("Рекомендация должна быть строкой")


def add_rule(rule: dict, path: str | Path | None = None) -> dict:
    data = load_rules(path)
    validate_rule(rule)
    if any(item["id"] == rule["id"] for item in data["rules"]):
        raise ValueError(f"Правило с id {rule['id']} уже существует")
    data["rules"].append(rule)
    save_rules(data, path)
    return data


def match_condition(facts: dict, condition: dict) -> bool:
    if condition["fact"] not in facts:
        return False
    left = facts[condition["fact"]]
    right = condition["value"]
    try:
        return bool(OPERATORS[condition["op"]](left, right))
    except TypeError:
        return False


def rule_matches(facts: dict, rule: dict) -> bool:
    return all(match_condition(facts, condition) for condition in rule["when"])


def describe_condition(condition: dict) -> str:
    label = FACT_LABELS.get(condition["fact"], condition["fact"])
    return f"{label} {condition['op']} {condition['value']}"


def describe_rule(rule: dict) -> str:
    if not rule["when"]:
        return "всегда"
    return " И ".join(describe_condition(item) for item in rule["when"])


def evaluate(facts: dict, rules_data: dict) -> dict:
    """Прямой вывод: выполняет правила, пока рабочая память меняется."""
    facts = dict(facts)
    facts.setdefault("recommendations_count", 0)
    fired_ids = set()
    applied = []
    recommendations = []

    for _ in range(len(rules_data["rules"]) + 1):
        changed = False
        ordered = sorted(rules_data["rules"],
                         key=lambda rule: rule.get("priority", 0), reverse=True)
        for rule in ordered:
            if rule["id"] in fired_ids or not rule_matches(facts, rule):
                continue
            fired_ids.add(rule["id"])
            changed = True
            then = rule["then"]
            facts.update(then.get("set", {}))
            recommendation = then.get("recommendation")
            if recommendation and recommendation not in recommendations:
                recommendations.append(recommendation)
            facts["recommendations_count"] = len(recommendations)
            applied.append({
                "id": rule["id"],
                "name": rule["name"],
                "condition": describe_rule(rule),
                "recommendation": recommendation or "",
            })
        if not changed:
            break

    return {
        "recommendations": recommendations,
        "applied_rules": applied,
        "facts": facts,
    }


def facts_from_record(record: dict) -> dict:
    """Строит рабочую память по записи матрицы из ЛР №5."""
    matrix = record.get("matrix", [])
    values = [float(value) for row in matrix for value in row]
    stats = compute_stats(values)
    zeros = sum(1 for value in values if value == 0)
    run = record.get("run") or {}
    return {
        "matrix_id": record.get("id"),
        "title": record.get("title", ""),
        "rows": record.get("rows", len(matrix)),
        "cols": record.get("cols", len(matrix[0]) if matrix else 0),
        "size": len(values),
        "min": stats["min"],
        "max": stats["max"],
        "mean": stats["mean"],
        "std": stats["std"],
        "zeros": zeros,
        "negatives": sum(1 for value in values if value < 0),
        "duplicates": len(values) - len(set(values)),
        "sparsity": round(zeros / len(values), 4) if values else 0.0,
        "duration_ms": float(run.get("duration_ms", 0.0)),
        "is_vector": len(matrix) == 1 or (bool(matrix) and len(matrix[0]) == 1),
    }


def analyze_record(record: dict, rules_data: dict | None = None) -> dict:
    rules_data = rules_data or load_rules()
    return evaluate(facts_from_record(record), rules_data)


def print_analysis(result: dict) -> None:
    facts = result["facts"]
    print("\nРабочая память:")
    for key in ("title", "rows", "cols", "size", "min", "max", "mean",
                "std", "zeros", "negatives", "duplicates", "sparsity"):
        if key in facts:
            print(f"  {FACT_LABELS.get(key, key)}: {facts[key]}")
    print("\nРекомендации:")
    for item in result["recommendations"]:
        print(f"  -> {item}")
    print("\nОбъяснение (сработавшие правила):")
    for rule in result["applied_rules"]:
        print(f"  [{rule['id']}] {rule['name']}")
        print(f"      ЕСЛИ {rule['condition']}")
        if rule["recommendation"]:
            print(f"      ТО {rule['recommendation']}")


def _read_number(prompt: str, cast=float):
    while True:
        try:
            return cast(input(prompt))
        except ValueError:
            print("Ошибка: введите число.")


def _parse_value(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return text


def interactive_add_rule(path: str | Path | None = None) -> None:
    print("\nДобавление нового правила")
    rule_id = input("Идентификатор (например, R14): ").strip()
    name = input("Название правила: ").strip()
    fact = input("Факт (например, size): ").strip()
    print("Операции: == != > >= < <= in not_in")
    op = input("Операция: ").strip()
    value = _parse_value(input("Значение (число, строка или JSON): ").strip())
    recommendation = input("Рекомендация: ").strip()
    rule = {
        "id": rule_id,
        "name": name,
        "priority": 0,
        "when": [{"fact": fact, "op": op, "value": value}],
        "then": {"recommendation": recommendation},
    }
    try:
        add_rule(rule, path)
        print(f"Правило {rule_id} добавлено в {path or DEFAULT_RULES}")
    except (ValueError, OSError) as exc:
        print(f"Ошибка: {exc}")


def analyze_matrix_from_db(matrix_id: int, path: str | Path | None = None) -> None:
    from src.database import make_engine, make_session_factory
    from src.repository import get_matrix, get_or_create_user

    engine = make_engine()
    session = make_session_factory(engine)()
    try:
        user = get_or_create_user(session, "student")
        record = get_matrix(session, user, matrix_id)
        if record is None:
            print(f"Матрица {matrix_id} не найдена")
            return
        result = analyze_record(record, load_rules(path))
        print(f"\n=== Анализ матрицы №{matrix_id}: {record['title']} ===")
        print_analysis(result)
    finally:
        session.close()


DEMO_FACTS = {
    "matrix_id": 0,
    "title": "Демонстрационная разреженная матрица",
    "rows": 10,
    "cols": 10,
    "size": 100,
    "min": -5.0,
    "max": 100.0,
    "mean": 4.2,
    "std": 12.5,
    "zeros": 60,
    "negatives": 4,
    "duplicates": 3,
    "sparsity": 0.6,
    "duration_ms": 2.1,
    "is_vector": False,
}


def run_demo(path: str | Path | None = None) -> None:
    result = evaluate(DEMO_FACTS, load_rules(path))
    print("=== Демонстрационный запуск экспертной системы ===")
    print_analysis(result)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Экспертная система МатрСорт-16")
    parser.add_argument("--demo", action="store_true",
                        help="показать работу на встроенном примере")
    parser.add_argument("--matrix", type=int,
                        help="проанализировать матрицу из БД по id")
    parser.add_argument("--rules", default=None, help="путь к rules.json")
    args = parser.parse_args(argv)

    if args.demo:
        run_demo(args.rules)
        return
    if args.matrix is not None:
        analyze_matrix_from_db(args.matrix, args.rules)
        return

    print("=== Экспертная система «МатрСорт-16» ===")
    while True:
        print("\n1. Проанализировать матрицу из БД")
        print("2. Добавить правило")
        print("3. Показать базу правил")
        print("0. Выход")
        choice = input("Выбор: ").strip()
        if choice == "0":
            print("Работа завершена.")
            return
        if choice == "1":
            matrix_id = _read_number("ID матрицы: ", int)
            analyze_matrix_from_db(matrix_id, args.rules)
        elif choice == "2":
            interactive_add_rule(args.rules)
        elif choice == "3":
            data = load_rules(args.rules)
            for rule in data["rules"]:
                print(f"[{rule['id']}] {rule['name']}: ЕСЛИ {describe_rule(rule)}")
        else:
            print("Неизвестный пункт меню.")


if __name__ == "__main__":
    main()

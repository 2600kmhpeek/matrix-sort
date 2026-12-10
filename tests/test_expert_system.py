"""Тесты продукционной экспертной системы."""
import json
import shutil

import pytest

from src import expert_system


@pytest.fixture
def rules():
    return expert_system.load_rules()


def make_record(matrix, duration=1.0):
    rows = len(matrix)
    cols = len(matrix[0]) if matrix else 0
    return {
        "id": 1,
        "title": "Тест",
        "rows": rows,
        "cols": cols,
        "matrix": matrix,
        "run": {"duration_ms": duration},
    }


def test_rules_base_is_valid(rules):
    assert len(rules["rules"]) >= 6
    assert len({rule["id"] for rule in rules["rules"]}) == len(rules["rules"])
    assert all(rule["when"] is not None for rule in rules["rules"])


def test_large_sparse_negative_matrix(rules):
    matrix = [[0.0] * 30 for _ in range(40)]
    matrix[0][0] = -5.0
    matrix[0][1] = 100.0
    matrix[1][0] = 1.0
    result = expert_system.evaluate(
        expert_system.facts_from_record(make_record(matrix, duration=10)),
        rules)
    ids = [rule["id"] for rule in result["applied_rules"]]
    assert "R01" in ids and "R05" in ids and "R07" in ids
    assert "R04" in ids and "R06" in ids and "R08" in ids
    assert result["facts"]["size_class"] == "large"
    assert result["facts"]["is_sparse"] is True
    assert len(result["recommendations"]) >= 4


def test_small_vector_matrix(rules):
    result = expert_system.evaluate(
        expert_system.facts_from_record(make_record([[1, 2, 3]])), rules)
    ids = [rule["id"] for rule in result["applied_rules"]]
    assert result["facts"]["is_vector"] is True
    assert "R10" in ids
    assert any("вектор" in text.lower() for text in result["recommendations"])


def test_constant_matrix(rules):
    result = expert_system.evaluate(
        expert_system.facts_from_record(make_record([[5, 5], [5, 5]])), rules)
    ids = [rule["id"] for rule in result["applied_rules"]]
    assert "R09" in ids
    assert any("равны" in text for text in result["recommendations"])


def test_default_rule_for_plain_matrix(rules):
    matrix = [[1, 2, 3, 4, 5], [6, 7, 8, 9, 10]]
    result = expert_system.evaluate(
        expert_system.facts_from_record(make_record(matrix)), rules)
    ids = [rule["id"] for rule in result["applied_rules"]]
    assert result["facts"]["size_class"] == "medium"
    assert "R13" in ids
    assert any("стандартную" in text for text in result["recommendations"])


def test_missing_facts_do_not_crash(rules):
    result = expert_system.evaluate({}, rules)
    assert result["applied_rules"]
    assert result["recommendations"]


def test_facts_from_record():
    facts = expert_system.facts_from_record(
        make_record([[-1, 0], [0, 2]], duration=3.5))
    assert facts["size"] == 4
    assert facts["negatives"] == 1
    assert facts["zeros"] == 2
    assert facts["sparsity"] == 0.5
    assert facts["duration_ms"] == 3.5


def test_add_rule_roundtrip(tmp_path):
    path = tmp_path / "rules.json"
    shutil.copy(expert_system.DEFAULT_RULES, path)
    rule = {
        "id": "R99",
        "name": "Тестовое правило",
        "priority": 1,
        "when": [{"fact": "size", "op": ">", "value": 0}],
        "then": {"recommendation": "Тестовая рекомендация"},
    }
    expert_system.add_rule(rule, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert any(item["id"] == "R99" for item in data["rules"])
    with pytest.raises(ValueError):
        expert_system.add_rule(rule, path)


@pytest.mark.parametrize("rule", [
    {"id": "X", "name": "bad", "when": [{"fact": "size", "op": "??", "value": 1}],
     "then": {}},
    {"id": "X", "name": "bad", "when": [{"fact": "size", "value": 1}],
     "then": {}},
    {"id": "X", "when": [], "then": {}},
])
def test_rule_validation(rule):
    with pytest.raises(ValueError):
        expert_system.validate_rule(rule)


def test_main_demo(capsys):
    expert_system.main(["--demo"])
    output = capsys.readouterr().out
    assert "Рекомендации" in output
    assert "Объяснение" in output


def test_main_menu_shows_rules(tmp_path, monkeypatch, capsys):
    path = tmp_path / "rules.json"
    shutil.copy(expert_system.DEFAULT_RULES, path)
    answers = iter(["3", "0"])
    monkeypatch.setattr("builtins.input", lambda *args: next(answers))
    expert_system.main(["--rules", str(path)])
    assert "R01" in capsys.readouterr().out


def test_interactive_add_rule(tmp_path, monkeypatch, capsys):
    path = tmp_path / "rules.json"
    shutil.copy(expert_system.DEFAULT_RULES, path)
    answers = iter(["R98", "Новое правило", "size", ">", "0", "Проверить"])
    monkeypatch.setattr("builtins.input", lambda *args: next(answers))
    expert_system.interactive_add_rule(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert any(rule["id"] == "R98" for rule in data["rules"])
    assert "добавлено" in capsys.readouterr().out


def test_analyze_matrix_from_db(tmp_path, monkeypatch, capsys):
    from src.database import init_db, make_engine, make_session_factory
    from src.repository import create_matrix, get_or_create_user

    db_url = f"sqlite:///{tmp_path / 'cli.db'}"
    monkeypatch.setenv("MATRIX_DB_URL", db_url)
    engine = make_engine()
    init_db(engine)
    session = make_session_factory(engine)()
    user = get_or_create_user(session)
    record = create_matrix(session, user, "CLI матрица", [[1, 2], [3, 4]], [])
    session.close()
    expert_system.analyze_matrix_from_db(record["id"])
    output = capsys.readouterr().out
    assert "CLI матрица" in output
    assert "Рекомендации" in output

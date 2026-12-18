import argparse
import json
import logging
from pathlib import Path

import requests

from src import analytics, expert_system, repository
from src.database import make_engine, make_session_factory

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = BASE_DIR / "config.json"
CONTACT_EMAIL = "student@matrix-sort.local"
logger = logging.getLogger("crm_client")


class CrmError(Exception):
    """Ошибка обращения к CRM или некорректный ответ."""


def load_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else DEFAULT_CONFIG
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not data.get("crm_base_url"):
        raise ValueError("В config.json нет поля crm_base_url")
    base_url = str(data["crm_base_url"]).rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("crm_base_url должен начинаться с http:// или https://")
    return {
        "crm_base_url": base_url,
        "timeout": float(data.get("timeout", 10)),
        "log_file": str(data.get("log_file", "crm_sync.log")),
    }


def setup_logging(log_file: str | Path | None = None) -> Path:
    path = Path(log_file or "crm_sync.log")
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return path


def call_crm_method(base_url: str, method: str, payload: dict,
                    timeout: float = 10.0):
    """POST к методу REST API CRM с обработкой сетевых ошибок."""
    url = f"{base_url}/{method}.json"
    try:
        response = requests.post(url, json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.RequestException as exc:
        logger.error("operation=%s status=error error=%s", method, exc)
        raise CrmError(f"Ошибка соединения с CRM ({method}): {exc}") from exc
    except ValueError as exc:
        logger.error("operation=%s status=error error=invalid_json", method)
        raise CrmError(f"CRM вернула не JSON ({method})") from exc

    if isinstance(data, dict) and data.get("error"):
        logger.error("operation=%s status=error error=%s", method,
                     data["error"])
        raise CrmError(f"CRM вернула ошибку ({method}): {data['error']}")
    logger.info("operation=%s status=ok", method)
    if isinstance(data, dict):
        return data.get("result")
    return data


def search_list(base_url: str, method: str, filters: dict,
                timeout: float = 10.0) -> list:
    result = call_crm_method(base_url, method, {"filter": filters}, timeout)
    return result if isinstance(result, list) else []


def build_deal_fields(record: dict, contact_id) -> dict:
    values = [float(value) for row in record["matrix"] for value in row]
    return {
        "TITLE": f"Матрица №{record['id']}: {record['title']}",
        "OPPORTUNITY": round(max(values), 2) if values else 0,
        "CURRENCY_ID": "RUB",
        "CONTACT_ID": contact_id,
        "EXTERNAL_ID": f"matrix-{record['id']}",
        "COMMENTS": "Сформировано модулем МатрСорт-16",
    }


def build_note(record: dict, result: dict, expert: dict) -> str:
    stats = result["stats"]
    expert_text = "; ".join(expert["recommendations"])
    rules = ", ".join(rule["id"] for rule in expert["applied_rules"])
    return (
        f"Матрица: {record['title']} ({record['rows']} x {record['cols']})\n"
        f"Элементы по убыванию: {', '.join(f'{v:.3f}' for v in result['sorted'])}\n"
        f"Статистика: mean={stats['mean']}, median={stats['median']}, "
        f"std={stats['std']}, min={stats['min']}, max={stats['max']}\n"
        f"Тренд: {result['trend']}; прогноз: "
        f"{', '.join(f'{v:.3f}' for v in result['forecast'])}\n"
        f"Эксперт: {expert_text}\n"
        f"Правила: {rules}"
    )


def sync_matrix(record: dict, config: dict) -> dict:
    """Синхронизирует матрицу: контакт, сделка, примечание."""
    base_url = config["crm_base_url"]
    timeout = float(config.get("timeout", 10))

    contacts = search_list(base_url, "crm.contact.list",
                           {"EMAIL": CONTACT_EMAIL}, timeout)
    if contacts:
        contact_id = contacts[0]["ID"]
        contact_status = "reused"
    else:
        contact_id = call_crm_method(
            base_url, "crm.contact.add",
            {"fields": {
                "NAME": "Студент",
                "LAST_NAME": "МатрСорт",
                "EMAIL": [{"VALUE": CONTACT_EMAIL, "VALUE_TYPE": "WORK"}],
            }},
            timeout)
        contact_status = "created"

    fields = build_deal_fields(record, contact_id)
    deals = search_list(base_url, "crm.deal.list",
                        {"EXTERNAL_ID": fields["EXTERNAL_ID"]}, timeout)
    note_id = None
    if deals:
        deal_id = deals[0]["ID"]
        call_crm_method(base_url, "crm.deal.update",
                        {"id": deal_id, "fields": fields}, timeout)
        status = "updated"
    else:
        deal_id = call_crm_method(base_url, "crm.deal.add",
                                  {"fields": fields}, timeout)
        analysis = analytics.analyze_matrix(record["matrix"])
        expert = expert_system.analyze_record(record)
        note_id = call_crm_method(
            base_url, "crm.note.add",
            {"fields": {"ENTITY_ID": deal_id, "ENTITY_TYPE": "deal",
                        "COMMENT": build_note(record, analysis, expert)}},
            timeout)
        status = "created"

    return {
        "matrix_id": record["id"],
        "title": record["title"],
        "contact_id": contact_id,
        "contact_status": contact_status,
        "deal_id": deal_id,
        "note_id": note_id,
        "status": status,
    }


def _open_session():
    engine = make_engine()
    session = make_session_factory(engine)()
    return session, engine


def sync_matrix_by_id(matrix_id: int, config: dict,
                      session=None) -> dict:
    own_session = session is None
    engine = None
    if own_session:
        session, engine = _open_session()
    try:
        user = repository.get_or_create_user(session, "student")
        record = repository.get_matrix(session, user, matrix_id)
        if record is None:
            raise CrmError(f"Матрица №{matrix_id} не найдена")
        return sync_matrix(record, config)
    finally:
        if own_session:
            session.close()
            engine.dispose()


def sync_all(config: dict) -> list[dict]:
    session, engine = _open_session()
    results = []
    try:
        user = repository.get_or_create_user(session, "student")
        data = repository.list_matrices(session, user, page_size=50)
        for item in data["items"]:
            record = repository.get_matrix(session, user, item["id"])
            try:
                results.append(sync_matrix(record, config))
            except CrmError as exc:
                logger.error("matrix=%s operation=sync status=error error=%s",
                             item["id"], exc)
                results.append({"matrix_id": item["id"], "status": "error",
                                "error": str(exc)})
        return results
    finally:
        session.close()
        engine.dispose()


def print_result(result: dict) -> None:
    print(f"Матрица №{result['matrix_id']} ({result['title']}): "
          f"{result['status']}")
    if result.get("status") == "error":
        print(f"  ошибка: {result.get('error')}")
        return
    print(f"  контакт: {result['contact_id']} ({result['contact_status']}), "
          f"сделка: {result['deal_id']}, примечание: {result['note_id']}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Интеграция МатрСорт-16 с CRM")
    parser.add_argument("--matrix", type=int, help="синхронизировать матрицу по id")
    parser.add_argument("--all", action="store_true", help="синхронизировать все")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="путь к config.json")
    parser.add_argument("--log", default=None, help="путь к журналу")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"Ошибка конфигурации: {exc}")
        return 1
    log_path = setup_logging(args.log or config["log_file"])
    print(f"Журнал обмена: {log_path}")
    try:
        if args.matrix is not None:
            result = sync_matrix_by_id(args.matrix, config)
            print_result(result)
        else:
            results = sync_all(config)
            for result in results:
                print_result(result)
            failures = sum(1 for item in results if item["status"] == "error")
            if failures:
                return 1
        return 0
    except CrmError as exc:
        print(f"Ошибка интеграции: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

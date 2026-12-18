"""Локальный эмулятор REST API CRM.

Поддерживает контакты, сделки, примечания и список записей. Запуск:
    python crm_mock_server.py
Просмотр базы в браузере: http://127.0.0.1:8080/
"""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

CRM_DB = {"contacts": [], "deals": [], "notes": []}


def _matches(record: dict, filters: dict) -> bool:
    for key, expected in filters.items():
        actual = record.get(key)
        if isinstance(actual, list):
            if not any(isinstance(item, dict) and item.get("VALUE") == expected
                       for item in actual):
                return False
        elif actual != expected:
            return False
    return True


class MockCRMHandler(BaseHTTPRequestHandler):
    def _send_json(self, data, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, indent=2)
                         .encode("utf-8"))

    def _read_payload(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8")
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def do_GET(self):
        self._send_json({
            "status": "CRM Mock Server is running",
            "database": CRM_DB,
        })

    def do_POST(self):
        payload = self._read_payload()
        method = self.path.split("?")[0].strip("/").split("/")[-1]
        if method.endswith(".json"):
            method = method[:-5]
        fields = payload.get("fields", payload)
        if not isinstance(fields, dict):
            fields = {}

        if method == "crm.contact.add":
            new_id = len(CRM_DB["contacts"]) + 1
            record = {"ID": new_id, **fields}
            CRM_DB["contacts"].append(record)
            print(f"[CRM] Создан контакт ID={new_id}: {record}", flush=True)
            self._send_json({"result": new_id})
        elif method == "crm.contact.list":
            filters = payload.get("filter", {})
            result = [item for item in CRM_DB["contacts"]
                      if _matches(item, filters)]
            self._send_json({"result": result})
        elif method == "crm.deal.add":
            new_id = len(CRM_DB["deals"]) + 1
            record = {"ID": new_id, **fields}
            CRM_DB["deals"].append(record)
            print(f"[CRM] Создана сделка ID={new_id}: {record}", flush=True)
            self._send_json({"result": new_id})
        elif method == "crm.deal.list":
            filters = payload.get("filter", {})
            result = [item for item in CRM_DB["deals"]
                      if _matches(item, filters)]
            self._send_json({"result": result})
        elif method == "crm.deal.update":
            deal_id = int(payload.get("id", 0))
            record = next((item for item in CRM_DB["deals"]
                           if item.get("ID") == deal_id), None)
            if record is None:
                self._send_json({"error": "deal not found"}, 404)
                return
            record.update(fields)
            print(f"[CRM] Обновлена сделка ID={deal_id}: {fields}", flush=True)
            self._send_json({"result": True})
        elif method == "crm.note.add":
            new_id = len(CRM_DB["notes"]) + 1
            record = {"ID": new_id, **fields}
            CRM_DB["notes"].append(record)
            print(f"[CRM] Создано примечание ID={new_id}", flush=True)
            self._send_json({"result": new_id})
        else:
            print(f"[CRM] Вызван метод {method}: {fields}", flush=True)
            self._send_json({"result": 1, "method": method})


def main() -> None:
    host = os.environ.get("CRM_MOCK_HOST", "127.0.0.1")
    port = int(os.environ.get("CRM_MOCK_PORT", "8080"))
    print(f"Эмулятор CRM запущен: http://{host}:{port}/rest/1/test/")
    print(f"Просмотр базы в браузере: http://{host}:{port}/")
    server = HTTPServer((host, port), MockCRMHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nЭмулятор остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

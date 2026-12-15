"""API нового веб-интерфейса на синтетической выписке: обзор, вопросы, загрузка с потоком этапов."""
import importlib
import json

import pytest
from fastapi.testclient import TestClient

from tests.test_agent import SBER_TEXT, FakeLLM


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BUDGET_DB", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("BUDGET_STORAGE", "local")
    import budget_agent.api as api
    api = importlib.reload(api)  # настройки и хранилище читаются при импорте
    api.agent._llm = FakeLLM()
    import budget_agent.pipeline as pl
    from budget_agent.parsers import parse_sber
    monkeypatch.setattr(pl, "parse_statement", lambda data: parse_sber(SBER_TEXT))
    return TestClient(api.app)


def _ingest(client):
    r = client.post("/api/ingest", files=[("files", ("sber.pdf", b"%PDF", "application/pdf"))], data={"since": "2026-11-01"})
    assert r.status_code == 200
    return [json.loads(line[5:]) for line in r.text.split("\n\n") if line.startswith("data:")]


def test_ingest_streams_stages_and_report(client):
    events = _ingest(client)
    stages = [e["stage"] for e in events if e["type"] == "stage" and e["status"] == "running"]
    assert stages[:3] == ["Разбор выписки", "Автосверка", "Отсев дублей"] and "Категории банка" in stages
    done = events[-1]
    assert done["type"] == "done" and done["report"]["files"][0]["reconciliation"] == "сошлось"
    assert done["report"]["by_bank"] == 2


def test_overview_and_questions_flow(client):
    _ingest(client)
    meta = client.get("/api/meta").json()
    assert meta["operations"] == 9 and meta["open_questions"] == 2 and meta["months"] == ["2026-11"]
    ov = client.get("/api/overview?month=2026-11").json()
    assert ov["income"] == 50249.0 and len(ov["daily"]) == 30
    assert "На разборе" in {c["category"] for c in ov["categories"]}  # неразобранное не прячется в «Прочее»
    qs = client.get("/api/questions").json()
    tb = next(q for q in qs if q["merchant"] == "ПЕРЕВОД: Т-БАНК")
    assert tb["options"][0] == "Перевод себе" and tb["bank_category"] == "Перевод СБП"
    assert client.post(f"/api/questions/{tb['id']}", json={"answer": "Перевод себе"}).json()["updated"] == 1
    assert client.get("/api/meta").json()["open_questions"] == 1


def test_correction_closes_open_question(client):
    _ingest(client)
    ops = client.get("/api/operations").json()
    apteka = next(o for o in ops if o["merchant"] == "APTEKA APELSIN")
    r = client.post(f"/api/operations/{apteka['id']}", json={"category": "Здоровье", "op_type": "Расход"})
    assert r.json()["updated"] == 1
    assert "APTEKA APELSIN" not in {q["merchant"] for q in client.get("/api/questions").json()}


def test_analytics_and_limits(client):
    _ingest(client)
    an = client.get("/api/analytics?month=2026-11").json()
    names = {n["name"] for n in an["sankey"]["nodes"]}
    assert {"Доходы", "Продукты", "Кафе и рестораны"} <= names
    assert sum(v for _, v in an["calendar"]["days"]) > 0
    assert client.put("/api/limits", json={"limits": {"Продукты": 5000, "Такси": 0}}).json()["saved"] == 1
    assert client.get("/api/limits").json()["limits"][0]["category"] == "Продукты"

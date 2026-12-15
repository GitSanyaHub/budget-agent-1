"""Тесты на синтетических (обезличенных) данных в формате выписки Сбербанка."""
from datetime import datetime

import json

import pandas as pd
import pytest

from budget_agent.config import load_settings
from budget_agent.llm import LLMError, LLMResult
from budget_agent.models import EXPENSE, OWN_TRANSFER
from budget_agent.parsers import OWNER, StatementFormatError, detect_bank, parse_sber, parse_statement
from budget_agent.pipeline import BudgetAgent
from budget_agent.reconcile import reconcile
from budget_agent.rules import apply_bank_category, apply_explicit, mask_pii, normalize_merchant
from budget_agent.storage import LocalStorage

# Операции идут от новых к старым, как в настоящей выписке; остаток после каждой операции сходится.
SBER_TEXT = """Для проверки подлинности документа
www.sberbank.ru
Заказано в СберБанк Онлайн
Выписка по платёжному счёту
За период 01.11.2026 — 30.11.2026
Владелец счёта
Иванов Иван Иванович
Номер счёта 00000 000 0 0000 0000000
Валюта Российский рубль
ИТОГО ПО ОПЕРАЦИЯМ ЗА ПЕРИОД:
Остаток на 01.11.2026 10\xa0000,00
Пополнение 50\xa0249,00
Списание 9\xa0335,97
Остаток на 30.11.2026 50\xa0913,03
Расшифровка операций
ДАТА ОПЕРАЦИИ (МСК)
20.11.2026 19:05 Прочие операции +249,00 50\xa0913,03
20.11.2026 100009 CSHBCK_АО НСПК_ВЫПЛАТА КЭШБЭКА. Операция по
карте ****2222
19.11.2026 12:40 Здоровье и красота 560,00 50\xa0664,03
19.11.2026 100008 APTEKA APELSIN MOSCOW RUS. Операция по карте ****2222
18.11.2026 18:10 Оплата по QR–коду СБП 340,00 51\xa0224,03
18.11.2026 100007 B123 Перекресток. Операция по карте ****2222
17.11.2026 10:00 Перевод с карты 1\xa0500,00 51\xa0564,03
17.11.2026 100006 Перевод для П. Мария Сергеевна. Операция по счету ****1111
Продолжение на следующей странице
Выписка по платёжному счёту Страница 2 из 2
ДАТА ОПЕРАЦИИ (МСК)
16.11.2026 09:30 Перевод СБП 1\xa0000,00 53\xa0064,03
16.11.2026 100005 Перевод в T-Bank. Операция по счету ****1111
15.11.2026 21:00 Перевод СБП 5\xa0000,00 54\xa0064,03
15.11.2026 100004 Перевод для И. Иван Иванович. Операция по счету ****1111
14.11.2026 20:15 Рестораны и кафе 725,00 59\xa0064,03
14.11.2026 100003 DODO PIZZA MOSCOW RUS. Операция по карте ****2222
12.11.2026 12:57 Супермаркеты 210,97 59\xa0789,03
12.11.2026 100002 PYATEROCHKA 6169 MOSCOW RUS. Операция по карте ****2222
10.11.2026 09:00 Прочие операции +50\xa0000,00 60\xa0000,00
10.11.2026 100001 Заработная плата. Операция по счету ****1111
Дата формирования документа 30.11.2026
ПАО Сбербанк. Генеральная лицензия Банка России"""


def test_detect_bank():
    assert detect_bank(SBER_TEXT) == "Сбербанк"
    assert detect_bank("АКЦИОНЕРНОЕ ОБЩЕСТВО «ТБАНК» Справка о движении средств") is None


def test_parse_sber():
    st = parse_sber(SBER_TEXT)
    assert len(st.transactions) == 9
    assert (st.total_in, st.total_out, st.opening_balance, st.closing_balance) == (50249.0, 9335.97, 10000.0, 50913.03)
    cash, *_, salary = st.transactions
    assert salary.amount == 50000.0 and salary.description == "Заработная плата" and salary.account == "1111"
    assert cash.description == "CSHBCK_АО НСПК_ВЫПЛАТА КЭШБЭКА" and cash.bank_category == "Прочие операции"
    assert cash.ref == "100009" and cash.account == "2222"  # описание с переносом на следующую строку
    people = st.transactions[3]
    assert people.description == "Перевод для П. Мария Сергеевна"  # без колонтитула страницы
    own = st.transactions[5]
    assert own.description == f"Перевод для {OWNER}" and "Иван" not in own.description  # ФИО владельца не хранится
    assert reconcile(st).ok


def test_reconcile_detects_missing_operation():
    st = parse_sber(SBER_TEXT)
    del st.transactions[6]  # «потеряли» DODO при разборе
    res = reconcile(st)
    assert not res.ok and res.difference == 725.0


def test_balance_chain_break_is_reported():
    broken = SBER_TEXT.replace("14.11.2026 20:15 Рестораны и кафе 725,00", "14.11.2026 20:15 Рестораны и кафе ???")
    res = reconcile(parse_sber(broken))
    assert not res.ok
    assert any("Не разобрано строк" in d for d in res.details)
    assert any("Цепочка остатков" in d for d in res.details)


def test_unknown_format_raises():
    with pytest.raises(StatementFormatError):
        parse_statement(b"not a pdf")


def test_normalize_merchant():
    assert normalize_merchant("PYATEROCHKA 6169 Samara RUS") == "PYATEROCHKA"
    assert normalize_merchant("SBER*5411*SAMOKAT SANKT-PETERBU RUS") == "SAMOKAT"
    assert normalize_merchant("DODO PIZZA MOSCOW RUS") == "DODO PIZZA"


def test_explicit_rules():
    assert apply_explicit("Заработная плата", 100)[0] == "Доход"
    assert apply_explicit("Заработная плата", -100) is None
    assert apply_explicit(f"Перевод для {OWNER}", -5)[0] == OWN_TRANSFER
    assert apply_explicit("SBERBANK ONL@IN VKLAD-KARTA", 500)[0] == OWN_TRANSFER
    assert apply_explicit("Перевод для П. Мария Сергеевна", -5)[1] == "Переводы людям"


def test_bank_category_mapping():
    assert apply_bank_category("Супермаркеты", "PYATEROCHKA", -100) == (EXPENSE, "Продукты")
    assert apply_bank_category("Транспорт", "YANDEX GO", -300) == (EXPENSE, "Такси")
    assert apply_bank_category("Транспорт", "METRO", -60) == (EXPENSE, "Транспорт")
    assert apply_bank_category("Супермаркеты", "PYATEROCHKA", 100) is None  # зачисление — это возврат
    assert apply_bank_category("Здоровье и красота", "APTEKA", -100) is None  # смешанная категория — решает ИИ
    assert apply_bank_category("Перевод СБП", "X", -100) is None


class FakeLLM:
    def __init__(self, fail=False):
        self.fail = fail

    def json(self, system, user, temperature=0.1):
        if self.fail:
            raise LLMError("нет сети")
        import json
        self.seen = json.loads(user)["продавцы"]
        answers = {"ПЕРЕКРЕСТОК": ("Продукты", 0.95), "APTEKA APELSIN": ("Здоровье", 0.4)}
        items = [{"key": p["key"], "op_type": "Расход", "category": answers.get(p["key"], ("Прочее", 0.9))[0],
                  "merchant_name": p["key"], "confidence": answers.get(p["key"], ("Прочее", 0.9))[1], "reason": "тест"}
                 for p in self.seen]
        return LLMResult({"items": items}, 100)


def _agent(tmp_path, llm):
    agent = BudgetAgent(LocalStorage(tmp_path / "db.sqlite"), load_settings())
    agent._llm = llm
    return agent


def _ingest(agent, monkeypatch):
    import budget_agent.pipeline as pl
    monkeypatch.setattr(pl, "parse_statement", lambda data: parse_sber(SBER_TEXT))
    return agent.ingest([("sber.pdf", b"sber")], datetime(2026, 11, 1))


def test_pipeline_end_to_end(tmp_path, monkeypatch):
    llm = FakeLLM()
    agent = _agent(tmp_path, llm)
    report = _ingest(agent, monkeypatch)
    ops = agent.storage.load("Операции").set_index("merchant")
    assert len(ops) == 9
    # правила по описанию: зарплата, кэшбэк, перевод человеку, перевод себе (владельцу счёта)
    assert report.auto_rules == 4 and report.transfers == 1
    assert ops.loc["ЗАРПЛАТА", "category"] == "Зарплата"
    # однозначные категории Сбера — без ИИ
    assert report.by_bank == 2
    assert ops.loc["PYATEROCHKA", ["category", "source"]].tolist() == ["Продукты", "банк"]
    assert ops.loc["DODO PIZZA", ["category", "source"]].tolist() == ["Кафе и рестораны", "банк"]
    # в ИИ ушли только неясные: QR-оплата, смешанная категория, перевод в другой банк — с подсказкой банка
    sent = {p["key"]: p["категория_банка"] for p in llm.seen}
    assert sent == {"ПЕРЕКРЕСТОК": "Оплата по QR–коду СБП", "APTEKA APELSIN": "Здоровье и красота",
                    "ПЕРЕВОД: Т-БАНК": "Перевод СБП"}
    assert ops.loc["ПЕРЕКРЕСТОК", "category"] == "Продукты"
    # аптека: ИИ не уверен; перевод в Т-Банк: себе или человеку — всегда вопрос
    q = agent.storage.load("Вопросы")
    assert set(q["merchant"]) == {"APTEKA APELSIN", "ПЕРЕВОД: Т-БАНК"}
    tb = q.loc[q["merchant"] == "ПЕРЕВОД: Т-БАНК"].iloc[0]
    assert tb["options"].startswith('["Перевод себе"')
    # ответ человека сохраняется правилом
    assert agent.answer_question(tb["id"], "Перевод себе") == 1
    rules = agent.storage.load("Правила")
    assert ((rules["merchant"] == "ПЕРЕВОД: Т-БАНК") & (rules["source"] == "человек")).any()
    log = agent.storage.load("Журнал")
    assert {"Разбор выписки", "Автосверка", "Категории банка", "ИИ-категоризация", "Ответ человека"} <= set(log["stage"])


def test_repeat_upload_is_deduplicated(tmp_path, monkeypatch):
    agent = _agent(tmp_path, FakeLLM())
    _ingest(agent, monkeypatch)
    report = _ingest(agent, monkeypatch)
    assert sum(f.ops_new for f in report.files) == 0
    assert len(agent.storage.load("Операции")) == 9


def test_llm_failure_falls_back_to_questions(tmp_path, monkeypatch):
    agent = _agent(tmp_path, FakeLLM(fail=True))
    report = _ingest(agent, monkeypatch)
    assert report.llm_error
    q = agent.storage.load("Вопросы")
    assert len(q) >= 2
    log = agent.storage.load("Журнал")
    assert (log["status"] == "error").any()


def test_options_have_no_duplicates():
    from budget_agent.categorizer import suggest_options
    opts = suggest_options("Перевод себе", "Перевод себе", "X", pd.DataFrame(columns=["merchant", "category"]), True)
    assert opts[:2] == ["Перевод себе", "Переводы людям"] and len(opts) == len(set(opts))
    shop = suggest_options("Продукты", "Расход", "X", pd.DataFrame(columns=["merchant", "category"]))
    own = pd.DataFrame({"merchant": ["ПЕРЕВОД: Т-БАНК"], "category": [float("nan")]})  # правило «перевод себе» из SQLite
    assert "nan" not in map(str, suggest_options("", "Расход", "ПЕРЕВОД: Т-БАНК", own, True))
    assert "Переводы людям" not in shop


def test_pii_is_masked_before_llm():
    assert mask_pii("Перевод по номеру телефона +79990001234") == "Перевод по номеру телефона *1234"
    assert mask_pii("Перевод на счёт 40817810000001234567") == "Перевод на счёт *4567"
    assert mask_pii("PYATEROCHKA 6169") == "PYATEROCHKA 6169"


def test_metrics_from_agent_data(tmp_path, monkeypatch):
    from budget_agent import metrics
    agent = _agent(tmp_path, FakeLLM())
    _ingest(agent, monkeypatch)
    q = agent.storage.load("Вопросы")
    agent.answer_question(q.loc[q["merchant"] == "APTEKA APELSIN", "id"].iloc[0], "Здоровье")
    monkeypatch.undo()  # дальше настоящий парсер
    agent.ingest([("не та выписка.pdf", b"not a pdf")], datetime(2026, 11, 1))  # сбой разбора
    tables = {t: agent.storage.load(t) for t in ["Операции", "Вопросы", "Загрузки", "Журнал", "Лимиты"]}
    w = metrics.weekly(tables["Операции"], tables["Вопросы"], tables["Загрузки"], tables["Журнал"])
    row = w.iloc[-1]
    assert row["operations"] == 9 and row["questions"] == len(q)
    assert 0 < row["auto_share"] < 100
    assert row["ai_precision"] == 100  # уверенное решение ИИ (Перекрёсток) никто не исправлял
    assert row["failed_runs"] == 50  # один запуск из двух упал на разборе файла
    runs = metrics.ingest_runs(tables["Загрузки"], tables["Журнал"])
    assert sorted(runs["error_stage"]) == ["", "Разбор выписки"]
    kpi = metrics.kpi_table(metrics.summary(*tables.values()))
    assert len(kpi) == len(metrics.BUSINESS) + len(metrics.RELIABILITY)


def test_discrepancy_explained_and_confirmed(tmp_path, monkeypatch):
    """Шаг TO-BE: сверка не сошлась → агент находит место и сумму пропуска → человек подтверждает решение."""
    from budget_agent.parsers import balance_gaps
    from budget_agent.reconcile import explain_by_rules

    st = parse_sber(SBER_TEXT)
    dodo = st.transactions.pop(6)  # «потеряли» DODO при разборе
    prev, cur, missing = balance_gaps(st)[0]
    assert missing == dodo.amount and prev.date <= dodo.date <= cur.date
    assert "725,00 ₽" in explain_by_rules(st, reconcile(st))["cause"]

    class ExplainLLM(FakeLLM):
        def json(self, system, user, temperature=0.1):
            if "сверить" in system:
                import json
                self.facts = json.loads(user)
                return LLMResult({"cause": "Пропущено списание 725 ₽", "action": "Загрузить заново", "where": "14.11"}, 50)
            return super().json(system, user, temperature)

    llm = ExplainLLM()
    agent = _agent(tmp_path, llm)
    import budget_agent.pipeline as pl
    monkeypatch.setattr(pl, "parse_statement", lambda data: st)
    report = agent.ingest([("sber.pdf", b"sber")], datetime(2026, 11, 1))
    fr = report.files[0]
    assert fr.explanation == {"cause": "Пропущено списание 725 ₽", "action": "Загрузить заново", "where": "14.11", "source": "ИИ"}
    assert llm.facts["balance_gaps"][0]["missing"] == -725.0
    assert "Иванов" not in json.dumps(llm.facts, ensure_ascii=False)  # ФИО уже заменено при разборе

    agent.confirm_reconciliation(report.run_id, "sber.pdf", "accept")
    up = agent.storage.load("Загрузки").iloc[0]
    assert up["explanation"].startswith("Пропущено списание") and up["explanation"].endswith("принято человеком")
    log = agent.storage.load("Журнал")
    assert {"Поиск причины расхождения", "Подтверждение человеком"} <= set(log["stage"])


def test_discrepancy_without_llm_uses_rules(tmp_path, monkeypatch):
    st = parse_sber(SBER_TEXT)
    st.transactions.pop(6)
    agent = _agent(tmp_path, FakeLLM(fail=True))
    import budget_agent.pipeline as pl
    monkeypatch.setattr(pl, "parse_statement", lambda data: st)
    fr = agent.ingest([("sber.pdf", b"sber")], datetime(2026, 11, 1)).files[0]
    assert fr.explanation["source"] == "правило" and "списания" in fr.explanation["cause"]

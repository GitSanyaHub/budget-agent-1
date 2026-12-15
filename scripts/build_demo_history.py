"""Синтетическая история работы агента за 14 недель для дашборда ДЗ 3 (без реальных данных).

Конвейер запускается по-настоящему (парсинг PDF, сверка, правила, память, вопросы, журнал),
а модель DeepSeek и человек симулируются, чтобы история была воспроизводимой и бесплатной.
Смоделированы сбои: неделя без ИИ (fallback), загрузка не того файла, пропущенная неделя.

Запуск: python scripts/build_demo_history.py  → demo/demo.sqlite
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
DB = ROOT / "demo" / "demo.sqlite"
os.environ["BUDGET_DB"] = str(DB)

import pandas as pd  # noqa: E402

from budget_agent import clock  # noqa: E402
from budget_agent.analytics import prepare, propose_limits  # noqa: E402
from budget_agent.config import load_settings  # noqa: E402
from budget_agent.llm import LLMError, LLMResult  # noqa: E402
from budget_agent.pipeline import BudgetAgent  # noqa: E402
from budget_agent.storage import LocalStorage  # noqa: E402
from make_demo_statements import OWNER, pdf_bytes, sber_lines  # noqa: E402

# (описание в выписке, категория Сбера, диапазон суммы, раз в неделю, истинная категория)
REGULAR = [
    ("PYATEROCHKA 1234 MOSCOW RUS", "Супермаркеты", (-300, -1800), 4, "Продукты"),
    ("VKUSVILL 1234 MOSCOW RUS", "Супермаркеты", (-400, -1600), 2, "Продукты"),
    ("WILDBERRIES MOSCOW RUS", "Прочие расходы", (-500, -4000), 1.5, "Покупки и маркетплейсы"),
    ("YANDEX GO MOSCOW RUS", "Транспорт", (-250, -900), 2, "Такси"),
    ("METRO MOSKVA RUS", "Транспорт", (-50, -90), 6, "Транспорт"),
    ("DODO PIZZA MOSCOW RUS", "Рестораны и кафе", (-600, -1500), 1, "Кафе и рестораны"),
    ("STARS COFFEE MOSCOW RUS", "Рестораны и кафе", (-250, -450), 3, "Кафе и рестораны"),
    ("LAVKA ZDOROVYA MOSCOW RUS", "Здоровье и красота", (-300, -1200), 0.7, "Здоровье"),
]
# Новые продавцы: каждую неделю появляются 1–2, их агент ещё не знает. Однозначные категории Сбера
# агент берёт сам; «Прочие расходы», «Здоровье и красота», оплата по QR уходят ИИ.
NEW_POOL = [
    ("AROMA MARKET MOSCOW RUS", "Супермаркеты", "Продукты"), ("UMAMI BAR MOSCOW RUS", "Рестораны и кафе", "Кафе и рестораны"),
    ("OOO TK SERVIS MOSCOW RUS", "Прочие расходы", "Прочее"),
    ("GORZDRAV 77 MOSCOW RUS", "Здоровье и красота", "Здоровье"), ("OZON MOSCOW RUS", "Прочие расходы", "Покупки и маркетплейсы"),
    ("CINEMA PARK MOSCOW RUS", "Отдых и развлечения", "Досуг и развлечения"),
    ("IP SMIRNOV MOSCOW RUS", "Здоровье и красота", "Красота и уход"),
    ("BUKHANKA PEKARNYA MOSCOW RUS", "Рестораны и кафе", "Кафе и рестораны"),
    ("LITRES MOSCOW RUS", "Прочие расходы", "Подписки и сервисы"), ("FIXPRICE MOSCOW RUS", "Все для дома", "Покупки и маркетплейсы"),
    ("SPORTMASTER MOSCOW RUS", "Одежда и аксессуары", "Одежда и обувь"),
    ("PORYADOK 52 MOSCOW RUS", "Все для дома", "Покупки и маркетплейсы"),
    ("YANDEX AFISHA MOSCOW RUS", "Отдых и развлечения", "Досуг и развлечения"),
    ("IP ORLOVA MOSCOW RUS", "Прочие расходы", "Прочее"),
    ("URYUK MOSCOW RUS", "Рестораны и кафе", "Кафе и рестораны"), ("SKYENG MOSCOW RUS", "Образование", "Образование"),
    ("PODRUZHKA MOSCOW RUS", "Здоровье и красота", "Красота и уход"), ("MAGNOLIYA MOSCOW RUS", "Супермаркеты", "Продукты"),
    ("TEREMOK MOSCOW RUS", "Рестораны и кафе", "Кафе и рестораны"), ("DNS SHOP MOSCOW RUS", "Все для дома", "Покупки и маркетплейсы"),
    ("APTEKA RIGLA MOSCOW RUS", "Здоровье и красота", "Здоровье"),
    ("PLANETA FITNES MOSCOW RUS", "Отдых и развлечения", "Досуг и развлечения"),
    ("CHITAI-GOROD MOSCOW RUS", "Образование", "Образование"),
    ("ZOLOTOE YABLOKO MOSCOW RUS", "Здоровье и красота", "Красота и уход"),
    ("TANUKI MOSCOW RUS", "Рестораны и кафе", "Кафе и рестораны"), ("LENTA 0142 MOSCOW RUS", "Супермаркеты", "Продукты"),
    ("KUPER", "Оплата по QR–коду СБП", "Продукты"), ("KARO FILM MOSCOW RUS", "Отдых и развлечения", "Досуг и развлечения"),
]
OWN_SHORT = f"{OWNER.split()[0][0]}. {' '.join(OWNER.split()[1:])}"
MONTHLY = [
    (5, "Прочие операции", "Заработная плата", 120000.0), (6, "Отдых и развлечения", "SPIRITFIT MOSCOW RUS", -2500.0),
    (8, "Коммунальные платежи, связь, интернет.", "MEGAFON MOSCOW RUS", -600.0),
    (10, "Прочие операции", "CSHBCK_АО НСПК", 350.0),
    (10, "Прочие операции", "SBERBANK ONL@IN KARTA-VKLAD", -15000.0),
    (12, "Прочие расходы", "KINOPOISK MOSCOW RUS", -299.0),
    (15, "Перевод с карты", "Перевод для С. Ольга Петровна", -3000.0),
    (18, "Перевод СБП", f"Перевод для {OWN_SHORT}", -10000.0),
    (21, "Перевод СБП", "Перевод из T-Bank", 2500.0),
    (25, "Перевод СБП", "Перевод в T-Bank", -20000.0),
]
MONTHLY_TRUTH = {"MEGAFON": "Связь и интернет", "KINOPOISK": "Подписки и сервисы",
                 "ПЕРЕВОД: Т-БАНК": "Перевод себе"}
# ИИ уверенно ошибается на этих продавцах — человек потом исправит (метрика точности)
AI_MISTAKES = {"LAVKA ZDOROVYA": "Продукты", "IP SMIRNOV": "Прочее", "KUPER": "Такси"}

START = datetime(2026, 9, 1)
WEEKS = 14
SKIPPED_WEEK = 10  # человек пропустил загрузку, следующая неделя захватывает две
LLM_DOWN_WEEK = 6
WRONG_FILE_WEEK = 8


def merchant_key(desc: str) -> str:
    from budget_agent.rules import normalize_merchant
    return normalize_merchant(desc)


def generate_ops(rnd: random.Random) -> list[tuple[datetime, str, str, float]]:
    ops = []
    day = START
    end = START + timedelta(weeks=WEEKS)
    new_iter = iter(NEW_POOL)
    while day < end:
        for dom, cat, desc, amt in MONTHLY:
            if day.day == dom:
                ops.append((day.replace(hour=rnd.randint(9, 21), minute=rnd.randint(0, 59)), cat, desc, amt))
        for desc, cat, (lo, hi), per_week, _ in REGULAR:
            if rnd.random() < per_week / 7:
                ops.append((day.replace(hour=rnd.randint(8, 22), minute=rnd.randint(0, 59)), cat, desc,
                            round(rnd.uniform(hi, lo), 2)))
        if day.weekday() in (2, 5) and rnd.random() < 0.85:  # новые места 1–2 раза в неделю
            pick = next(new_iter, None)
            if pick:
                ops.append((day.replace(hour=rnd.randint(10, 21), minute=rnd.randint(0, 59)), pick[1], pick[0],
                            -round(rnd.uniform(300, 3000), 2)))
        day += timedelta(days=1)
    return sorted(ops)


def statement_pdf(ops, start: datetime, end: datetime) -> bytes:
    opening = 80000.0 + sum(a for dt, _, _, a in ops if dt < start)
    return pdf_bytes(sber_lines(ops, start, end, opening=round(opening, 2)))


class SimulatedLLM:
    """Ведёт себя как DeepSeek: уверен в известных сетях, сомневается в незнакомых, иногда уверенно ошибается."""

    def __init__(self, truth: dict[str, str], rnd: random.Random):
        self.truth, self.rnd, self.down = truth, rnd, False
        self.tokens_used = 0

    def json(self, system, user, temperature=0.1):
        time.sleep(self.rnd.uniform(0.3, 1.2))  # задержка API
        if self.down:
            raise LLMError("DeepSeek недоступен после 3 попыток: APITimeoutError")
        items = []
        for p in json.loads(user)["продавцы"]:
            key = p["key"]
            if key in AI_MISTAKES:
                items.append({"key": key, "op_type": "Расход", "category": AI_MISTAKES[key], "confidence": 0.86, "reason": "по названию"})
                continue
            truth = self.truth.get(key, "Прочее")
            known = key.split()[0] in {"OZON", "GORZDRAV", "LITRES", "SPORTMASTER", "TEREMOK", "TANUKI", "LENTA",
                                       "DNS", "SKYENG", "KINOPOISK", "AFISHA", "SPIRITFIT", "MEGAFON", "PODRUZHKA",
                                       "RIGLA", "APTEKA", "CHITAI-GOROD", "KARO", "CINEMA", "WILDBERRIES"}
            conf = round(self.rnd.uniform(0.8, 0.97) if known else self.rnd.uniform(0.35, 0.7), 2)
            op_type = "Перевод себе" if truth == "Перевод себе" else ("Доход" if p["направление"] == "зачисление" else "Расход")
            items.append({"key": key, "op_type": op_type, "category": "" if truth == "Перевод себе" else truth,
                          "confidence": conf, "reason": "известная сеть" if known else "по названию, не уверен"})
        tokens = 350 + 60 * len(items)
        self.tokens_used += tokens
        return LLMResult({"items": items}, tokens)


def build(seed: int = 11) -> None:
    rnd = random.Random(seed)
    DB.parent.mkdir(exist_ok=True)
    DB.unlink(missing_ok=True)
    settings = load_settings()
    agent = BudgetAgent(LocalStorage(DB), settings)
    ops = generate_ops(rnd)
    truth = ({merchant_key(d): c for d, _, _, _, c in REGULAR} | {merchant_key(d): c for d, _, c in NEW_POOL}
             | MONTHLY_TRUTH)
    llm = SimulatedLLM(truth, rnd)
    agent._llm = llm
    pending_corrections: list[str] = []
    last_upload = START

    for week in range(1, WEEKS + 1):
        sunday = START + timedelta(weeks=week) - timedelta(days=START.weekday() + 1)
        upload_at = sunday.replace(hour=20, minute=rnd.randint(0, 50))
        if week == SKIPPED_WEEK:
            continue
        now = [upload_at]
        clock.set_now(lambda: now[0])

        if week == WRONG_FILE_WEEK:  # сначала загрузил не тот документ
            agent.ingest([("квитанция ЖКХ.pdf", b"%PDF-1.4 not a statement")], last_upload)
            now[0] += timedelta(minutes=2)
        llm.down = week == LLM_DOWN_WEEK
        period_start = last_upload - timedelta(days=3)  # выписка с запасом: дубли должны отсеяться
        pdf = statement_pdf(ops, period_start, upload_at)
        agent.ingest([(f"Выписка Сбер {upload_at:%d.%m}.pdf", pdf)], period_start)
        llm.down = False

        # человек отвечает на вопросы этой загрузки: 15–40 секунд на вопрос
        questions = agent.storage.load("Вопросы")
        for _, q in questions[questions["status"] == "open"].iterrows():
            now[0] += timedelta(seconds=rnd.randint(15, 40))
            agent.answer_question(q["id"], truth.get(q["merchant"], "Прочее"))
        # и исправляет уверенные ошибки ИИ, замеченные в операциях
        table = agent.storage.load("Операции")
        for key in list(pending_corrections) + [k for k in AI_MISTAKES if k not in pending_corrections]:
            hit = table[(table["merchant"] == key) & (table["source"] == "ИИ")]
            if not hit.empty:
                now[0] += timedelta(seconds=30)
                agent.correct(hit.iloc[0]["id"], truth[key], "Расход")

        if upload_at.month != last_upload.month and agent.storage.load("Лимиты").empty:
            proposal = propose_limits(prepare(agent.storage.load("Операции")))
            limits = [{"category": c, "monthly_limit": v * rnd.choice([0.9, 1.0, 1.1]), "updated_at": f"{upload_at:%Y-%m-%d}"}
                      for c, v in proposal.items()]
            agent.storage.replace("Лимиты", pd.DataFrame(limits))
        last_upload = upload_at

    clock.set_now(None)
    print("Готово:", DB)


if __name__ == "__main__":
    build()

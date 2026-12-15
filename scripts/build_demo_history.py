"""Синтетическая история работы агента за полгода (27 недель) для дашборда ДЗ 3 (без реальных данных).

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

CITY = " MOSCOW RUS"
# Пулы продавцов: (описание в выписке, категория Сбера, истинная категория). Структура и доли — по образцу
# обезличенной статистики реальной выписки (≈60 кафе, ≈30 магазинов, ≈20 точек по QR), сами продавцы — общеизвестные
# сети и выдуманные ИП. Однозначные категории Сбера агент берёт сам; «Прочие расходы», «Здоровье и красота»,
# оплата по QR уходят ИИ, а сомнительное — человеку.
CAFE = [(m + CITY, "Рестораны и кафе", "Кафе и рестораны") for m in (
    "SHOKOLADNITSA", "COFFEE LIKE", "STARS COFFEE", "TEREMOK", "VKUSNO I TOCHKA", "ROSTICS", "DODO PIZZA", "TANUKI",
    "YAKITORIYA", "MU-MU", "KHLEB NASUSHCHNY", "SURF COFFEE", "CINNABON", "BURGER KING", "PRAVDA KOFE", "DABLBI",
    "ZHAR-PTITSA KAFE", "CHAIHONA N1", "YANDEX EDA", "LAVKA PEKARNYA", "COFIX", "OBED BUFET", "KOFEMANIYA",
    "GRABLI", "VAREKA", "SHAURMA N1", "BAKERY BAKERS", "ONE PRICE COFFEE", "UMAMI BAR", "URYUK")]
SUPER = [(m + CITY, "Супермаркеты", "Продукты") for m in (
    "PYATEROCHKA", "VKUSVILL", "PEREKRESTOK", "MAGNIT", "LENTA", "AZBUKA VKUSA", "DIKSI", "AUCHAN",
    "SAMOKAT", "YANDEX LAVKA", "VERNYI", "MAGNOLIYA")]
QR = [(m, "Оплата по QR–коду СБП", c) for m, c in (
    ("B123 Перекресток", "Продукты"), ("ИП Сидоров Цветы", "Подарки и благотворительность"),
    ("ИП Ахмедов Фрукты", "Продукты"), ("Шиномонтаж 24", "Транспорт"), ("Химчистка Диана", "Прочее"),
    ("ИП Ким Кофе-точка", "Кафе и рестораны"), ("Пекарня у дома", "Кафе и рестораны"),
    ("Барбершоп Бородач", "Красота и уход"), ("Ремонт обуви Мастер", "Прочее"), ("Печать и копии", "Прочее"),
    ("Кофейня Зерно", "Кафе и рестораны"), ("Рынок Фуд-корт", "Кафе и рестораны"), ("Автомойка Блеск", "Транспорт"),
    ("Кондитерская Мёд", "Кафе и рестораны"), ("Чебуречная Аппетит", "Кафе и рестораны"))]
SUBS = [(m + CITY, "Прочие расходы", "Подписки и сервисы") for m in ("KINOPOISK", "YANDEX PLUS", "IVI.RU", "OKKO", "VK MUSIC", "LITRES")]
FUN = [(m + CITY, "Отдых и развлечения", "Досуг и развлечения") for m in ("STEAMGAMES", "KARO FILM", "CINEMA PARK", "YANDEX AFISHA")]
CLOTH = [(m + CITY, "Одежда и аксессуары", "Одежда и обувь") for m in ("LAMODA", "GLORIA JEANS", "BEFREE", "SPORTMASTER", "LOVE REPUBLIC", "OSTIN")]
HEALTH = [(m + CITY, "Здоровье и красота", c) for m, c in (
    ("APTEKA RIGLA", "Здоровье"), ("APTEKA 36.6", "Здоровье"), ("GORZDRAV", "Здоровье"), ("INVITRO", "Здоровье"),
    ("BARBERSHOP TOPGUN", "Красота и уход"), ("ZOLOTOE YABLOKO", "Красота и уход"), ("PODRUZHKA", "Красота и уход"))]
MARKET = [(m + CITY, "Прочие расходы", "Покупки и маркетплейсы") for m in ("WILDBERRIES", "OZON", "YANDEX MARKET", "ALIEXPRESS")]
HOME = [(m + CITY, "Все для дома", "Покупки и маркетплейсы") for m in ("FIXPRICE", "DNS SHOP", "LEROY MERLIN", "IKEA FAMILY")]
TAXI = [(m + CITY, "Транспорт", "Такси") for m in ("YANDEX GO", "CITYMOBIL")]
STUDY = [(m + CITY, "Образование", "Образование") for m in ("SKYENG", "CHITAI-GOROD")]
PEOPLE = ["Перевод для С. Ольга Петровна", "Перевод для К. Дмитрий Андреевич", "Перевод для М. Анна Сергеевна",
          "Перевод для Л. Игорь Викторович", "Перевод для Р. Мария Олеговна"]
IN_PEOPLE = ["Перевод от К. Дмитрий Андреевич", "Перевод от М. Анна Сергеевна", "Перевод от В. Павел Ильич"]
SOCHI = [(m + " SOCHI RUS", "Рестораны и кафе", "Кафе и рестораны") for m in ("KAFE PRIMORSKOE", "STOLOVAYA NA NABEREZHNOY", "RESTORAN MAYAK")]
OWN_SHORT = f"{OWNER.split()[0][0]}. {' '.join(OWNER.split()[1:])}"
FIXED_TRUTH = {
    "ZHKU MOSKVA EPD": "Жильё и ЖКХ", "MEGAFON" + CITY: "Связь и интернет", "ROSTELEKOM INTERNET": "Связь и интернет",
    "SPIRITFIT" + CITY: "Здоровье", "RZD ONLINE" + CITY: "Путешествия", "OSTROVOK.RU" + CITY: "Путешествия",
    "Перевод в T-Bank": "Перевод себе",
}
# Новые продавцы, впервые появившиеся в нужные недели: на неделе сбоя ИИ (чтобы fallback сработал)
# и в последний месяц (чтобы у ИИ были свежие решения и вопросы человеку).
LATE_NEW = [
    (datetime(2026, 8, 13, 18, 20), "Оплата по QR–коду СБП", "Ветклиника Айболит", -2300.0, "Прочее"),
    (datetime(2026, 8, 14, 12, 40), "Прочие расходы", "MEGAMARKET" + CITY, -3490.0, "Покупки и маркетплейсы"),
    (datetime(2026, 11, 12, 19, 5), "Прочие расходы", "SBERZVUK" + CITY, -199.0, "Подписки и сервисы"),
    (datetime(2026, 11, 18, 13, 30), "Здоровье и красота", "APTEKA ZDOROV.RU" + CITY, -1240.0, "Здоровье"),
    (datetime(2026, 11, 21, 15, 10), "Прочие расходы", "YANDEX MARKET PVZ" + CITY, -2870.0, "Покупки и маркетплейсы"),
    (datetime(2026, 11, 26, 20, 15), "Оплата по QR–коду СБП", "Каток Парк Горького", -900.0, "Досуг и развлечения"),
    (datetime(2026, 12, 2, 18, 45), "Оплата по QR–коду СБП", "Ёлочный базар", -2500.0, "Прочее"),
    (datetime(2026, 12, 4, 13, 0), "Здоровье и красота", "INVITRO LAB" + CITY, -1850.0, "Здоровье"),
]
POOLS = CAFE + SUPER + QR + SUBS + FUN + CLOTH + HEALTH + MARKET + HOME + TAXI + STUDY + SOCHI + [(d, c, t) for _, c, d, _, t in LATE_NEW]
# ИИ уверенно ошибается на этих продавцах — человек потом исправит (метрика точности)
AI_MISTAKES = {"BARBERSHOP TOPGUN": "Здоровье", "INVITRO": "Прочее", "YANDEX PLUS": "Досуг и развлечения"}
KNOWN_CHAINS = {"OZON", "WILDBERRIES", "YANDEX", "ALIEXPRESS", "APTEKA", "GORZDRAV", "INVITRO", "PODRUZHKA",
                "ZOLOTOE", "BARBERSHOP", "KINOPOISK", "IVI", "OKKO", "VK", "LITRES", "MEGAFON", "ROSTELEKOM",
                "SPIRITFIT", "ZHKU", "LAMODA", "MEGAMARKET", "SBERZVUK", "SPORTMASTER", "FIXPRICE", "DNS", "LEROY", "IKEA"}

START = datetime(2026, 6, 1)
WEEKS = 27
VACATION = (datetime(2026, 7, 10), datetime(2026, 7, 24))
SKIPPED_WEEK = 19  # человек пропустил загрузку, следующая неделя захватывает две
LLM_DOWN_WEEK = 11
WRONG_FILE_WEEK = 15


def merchant_key(desc: str) -> str:
    from budget_agent.rules import normalize_merchant
    return normalize_merchant(desc)


def generate_ops(rnd: random.Random) -> list[tuple[datetime, str, str, float]]:
    """Полгода трат: ежедневные покупки с логнормальным разбросом сумм, зарплата и аванс, ЖКХ, связь,
    переводы людям и себе, наличные, отпуск в июле, возвраты."""
    ops: list[tuple[datetime, str, str, float]] = []

    def at(day: datetime, h0: int = 8, h1: int = 22) -> datetime:
        return day.replace(hour=rnd.randint(h0, h1), minute=rnd.randint(0, 59))

    def amt(med: float, lo: float, hi: float) -> float:
        return round(min(hi, max(lo, rnd.lognormvariate(0, 0.6) * med)), 2)

    def buy(day: datetime, pool: list, med: float, lo: float, hi: float) -> None:
        desc, cat, _ = rnd.choice(pool)
        ops.append((at(day), cat, desc, -amt(med, lo, hi)))

    day, end = START, START + timedelta(weeks=WEEKS)
    while day < end:
        weekend, away = day.weekday() >= 5, VACATION[0] <= day < VACATION[1]
        p = lambda per_week: rnd.random() < per_week / 7  # noqa: E731
        if p(5 if weekend else 3):
            buy(day, SOCHI if away else CAFE, 1100 if away else 420, 150, 4500)
        if p(4.5):
            buy(day, SUPER, 780, 90, 6000)
        if not away and p(6):
            ops.append((at(day, 7, 21), "Транспорт", "METRO MOSKVA RUS", -rnd.choice([50.0, 54.0, 62.0])))
        if p(1.6):
            buy(day, TAXI, 420, 120, 2200)
        if p(1.4):
            buy(day, QR, 560, 130, 2400)
        if p(1.2):
            buy(day, MARKET, 1300, 250, 9000)
        if p(0.4):
            buy(day, HOME, 1500, 200, 12000)
        if p(0.35):
            buy(day, SUBS, 299, 99, 899)
        if p(0.35):
            buy(day, FUN, 600, 200, 3000)
        if p(0.3):
            buy(day, CLOTH, 3500, 900, 9000)
        if p(0.6):
            buy(day, HEALTH, 1000, 250, 4000)
        if p(0.1):
            buy(day, STUDY, 1200, 400, 4500)
        if p(0.8):
            ops.append((at(day), "Перевод с карты", rnd.choice(PEOPLE), -float(rnd.choice([300, 500, 700, 1000, 1500, 2000, 3000]))))
        if p(0.4):
            ops.append((at(day), "Перевод СБП", rnd.choice(IN_PEOPLE), float(rnd.choice([500, 1000, 1500, 2600, 4000]))))
        d = day.day
        if d == 10:
            ops.append((at(day, 9, 11), "Прочие операции", "Заработная плата", float(rnd.choice([118500, 121000, 124300, 126800]))))
        if d == 25:
            ops.append((at(day, 9, 11), "Прочие операции", "Аванс по заработной плате", 52000.0))
        if d == 3:
            ops.append((at(day), "Коммунальные платежи, связь, интернет.", "ZHKU MOSKVA EPD", -amt(6800, 5200, 9500)))
        if d == 8:
            ops.append((at(day), "Коммунальные платежи, связь, интернет.", "MEGAFON" + CITY, -650.0))
        if d == 14:
            ops.append((at(day), "Коммунальные платежи, связь, интернет.", "ROSTELEKOM INTERNET", -700.0))
        if d == 6:
            ops.append((at(day), "Здоровье и красота", "SPIRITFIT" + CITY, -2900.0))
        if d == 12:
            ops.append((at(day, 9, 12), "Прочие операции", "CSHBCK_АО НСПК", float(rnd.randint(280, 900))))
        if d == 11:
            ops.append((at(day), "Прочие операции", "SBERBANK ONL@IN KARTA-VKLAD", -20000.0))
        if d == 20:
            ops.append((at(day), "Перевод СБП", f"Перевод для {OWN_SHORT}", -float(rnd.choice([5000, 10000, 15000]))))
        if d == 26:
            ops.append((at(day), "Перевод СБП", "Перевод в T-Bank", -float(rnd.choice([10000, 20000]))))
        if d == 17 and rnd.random() < 0.4:
            ops.append((at(day), "Выдача наличных", "ATM SBERBANK 6000123", -float(rnd.choice([3000, 5000, 10000]))))
        day += timedelta(days=1)
    ops += [(datetime(2026, 6, 20, 14, 5), "Путешествия", "RZD ONLINE" + CITY, -8740.0),
            (datetime(2026, 6, 22, 19, 30), "Путешествия", "OSTROVOK.RU" + CITY, -31200.0),
            (datetime(2026, 7, 23, 12, 0), "Путешествия", "RZD ONLINE" + CITY, -8740.0),
            (datetime(2026, 8, 5, 18, 0), "Возврат, отмена операции", "WILDBERRIES" + CITY, 2490.0),
            (datetime(2026, 10, 7, 11, 0), "Возврат, отмена операции", "LAMODA" + CITY, 3990.0),
            (datetime(2026, 9, 2, 13, 0), "Внесение наличных", "ATM SBERBANK 6000123", 15000.0)]
    ops += [(when, cat, desc, amount) for when, cat, desc, amount, _ in LATE_NEW]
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
            known = key.split()[0] in KNOWN_CHAINS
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
    truth = {merchant_key(d): c for d, _, c in POOLS} | {merchant_key(d): c for d, c in FIXED_TRUTH.items()}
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

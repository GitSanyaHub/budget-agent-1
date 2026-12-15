"""Детерминированный слой: нормализация продавца, явные правила, категории банка, связь возвратов, память правил."""
from __future__ import annotations

import re
from datetime import timedelta

import pandas as pd

from .models import CASHBACK, EXPENSE, INCOME, OWN_TRANSFER, REFUND

# ---------------------------------------------------------------- нормализация продавца
_PREFIXES = re.compile(
    r"^(?:Оплата услуг|Оплата в|Оплата|Возврат средств по оплате|Отмена операции оплаты)\s+", re.I)
_PAY_GATES = re.compile(r"^(?:SBER|YANDEX|PK|WB|OZON|YM|CP|PP|SP|IP)\*\d*\*?", re.I)
_TAIL = re.compile(
    r"\b(?:MOSCOW|MOSKVA|MOSKVA G|SAMARA|SANKT-PETERBU\w*|SOCHI|RUS|RU|G\.?)\b|\d{3,}|_SBP|_KCO|[#*_]+", re.I)


_PHONE = re.compile(r"перевод по номеру телефона\s*\+?[\d\s()-]*?(\d{4})\b", re.I)

# Переводы в другой банк без имени получателя: могут быть и «себе», и «другому человеку» — решает человек.
# Переводы владельцу счёта парсер уже переписал в «владелец счёта», они сюда не попадают.
AMBIGUOUS_TRANSFER = re.compile(
    r"^Перевод (?:в|из) |^АО \W?T-?Б|^(?:Т-Банк|Альфа-[Бб]анк|Яндекс|SBOL|ВТБ|T[ИI]НЬК[OО]ФФ)$|Внешний перевод", re.I)


def mask_pii(description: str) -> str:
    """Перед отправкой в LLM: от телефонов, договоров и карт остаются последние 4 цифры."""
    return re.sub(r"\+?\d[\d\s()-]{3,}(\d{4})\b", r"*\1", description)


# Переводы в другие банки: один банк в выписке пишется по-разному («АО T-Банк», «TИНЬКOФФ» латиницей вперемешку,
# «Перевод в T-Bank»). Склеиваем в один ключ на банк, чтобы человек ответил один раз.
_BANKS = [
    (re.compile(r"[TТ][- ]?(?:BANK|БАНК)|[TТ][ИI]НЬК[OО]ФФ|TINKOFF", re.I), "Т-БАНК"),
    (re.compile(r"ALFA[- ]?BANK|АЛЬФА[- ]?БАНК", re.I), "АЛЬФА-БАНК"),
    (re.compile(r"YANDEX|ЯНДЕКС", re.I), "ЯНДЕКС БАНК"),
    (re.compile(r"\bВТБ\b|\bVTB\b", re.I), "ВТБ"),
    (re.compile(r"OZON ?BANK|ОЗОН ?БАНК", re.I), "ОЗОН БАНК"),
]


def bank_transfer_key(description: str) -> str | None:
    """«Перевод в T-Bank» / «АО "TБанк"» → «ПЕРЕВОД: Т-БАНК». Не перевод в банк — None."""
    if not AMBIGUOUS_TRANSFER.search(description):
        return None
    for rx, name in _BANKS:
        if rx.search(description):
            return f"ПЕРЕВОД: {name}"
    return None


def normalize_merchant(description: str) -> str:
    if key := bank_transfer_key(description):
        return key
    phone = _PHONE.search(description)
    if phone:  # от номера телефона оставляем только последние 4 цифры
        return f"ПЕРЕВОД ПО ТЕЛЕФОНУ *{phone.group(1)}"
    text = _PREFIXES.sub("", description.strip())
    text = _PAY_GATES.sub("", text)
    text = _TAIL.sub(" ", text)
    text = re.sub(r"[^\w&\-\. ]", " ", text)
    words = [w for w in text.split() if len(w) > 1 or w == "&"]
    return " ".join(words[:3]).upper().strip(" .-") or description.strip().upper()[:30]


# ---------------------------------------------------------------- явные правила по описанию
# (регулярное выражение по описанию, знак суммы: "+", "-" или "", тип, категория, merchant). Порядок важен.
EXPLICIT_RULES: list[tuple[str, str, str, str, str]] = [
    (r"владелец счёта|VKLAD-KARTA|KARTA-VKLAD|Перевод между своими счетами|Перевод себе",
     "", OWN_TRANSFER, "", "Свои счета"),
    (r"Заработная плата|Зарплата", "+", INCOME, "Зарплата", "Зарплата"),
    (r"CSHBCK|Кэшбэк|СберСпасибо|Вознаграждение за операции", "+", CASHBACK, "Проценты и кэшбэк", "Кэшбэк"),
    (r"Проценты на остаток|Выплата процентов|Капитализация|Проценты по вкладу", "+", INCOME, "Проценты и кэшбэк",
     "Проценты"),
    (r"^Возврат|^Отмена операции", "+", REFUND, "", ""),
    (r"Досрочное погашение|Погашение кредита|Погашение задолженности", "-", EXPENSE, "Кредиты", "Кредит"),
    (r"Плата за (?:оповещения|обслуживание|уведомления)|Комиссия за", "-", EXPENSE, "Банковские услуги", "Банк"),
    (r"^Перевод для ", "-", EXPENSE, "Переводы людям", ""),
    (r"^Перевод от ", "+", INCOME, "Переводы от людей", ""),
]
_EXPLICIT = [(re.compile(p, re.I), sign, t, c, m) for p, sign, t, c, m in EXPLICIT_RULES]

# ---------------------------------------------------------------- категории Сбера
# Однозначные категории банка сразу становятся категориями агента (источник «банк»). Категории-«переводы»
# и смешанные («Здоровье и красота», «Коммунальные платежи, связь, интернет.», «Прочие расходы») здесь не указаны:
# их решают правила по описанию, память или ИИ, которому категория банка передаётся как подсказка.
BANK_CATEGORY_MAP: dict[str, str] = {
    "Супермаркеты": "Продукты",
    "Рестораны и кафе": "Кафе и рестораны",
    "Фастфуд": "Кафе и рестораны",
    "Транспорт": "Транспорт",
    "Автомобиль": "Транспорт",
    "Отдых и развлечения": "Досуг и развлечения",
    "Одежда и аксессуары": "Одежда и обувь",
    "Путешествия": "Путешествия",
    "Образование": "Образование",
    "Все для дома": "Покупки и маркетплейсы",
    "Выдача наличных": "Снятие наличных",
}
_TAXI = re.compile(r"TAXI|ТАКСИ|YANDEX ?GO|YANDEX\.GO|CITYMOBIL|UBER|ЯНДЕКС GO", re.I)


def apply_bank_category(bank_category: str, merchant: str, amount: float) -> tuple[str, str] | None:
    """Категория Сбера → (тип, категория агента) или None, если категория банка ничего не говорит."""
    if bank_category == "Внесение наличных":
        return OWN_TRANSFER, ""  # свои наличные на свою карту — не доход
    if bank_category == "Возврат, отмена операции" and amount > 0:
        return REFUND, ""
    category = BANK_CATEGORY_MAP.get(bank_category)
    if not category or amount >= 0:  # зачисление с «расходной» категорией — возврат, его свяжет отдельный этап
        return None
    if category == "Транспорт" and _TAXI.search(merchant):
        category = "Такси"
    return EXPENSE, category


def apply_explicit(desc: str, amount: float) -> tuple[str, str, str] | None:
    for rx, sign, op_type, category, merchant in _EXPLICIT:
        if sign == "+" and amount <= 0 or sign == "-" and amount >= 0:
            continue
        if rx.search(desc):
            return op_type, category, merchant
    return None


def link_refunds(df: pd.DataFrame, days: int = 45) -> dict[str, str]:
    """Возврат ↔ покупка у того же продавца не дороже возврата, не раньше чем за 45 дней."""
    links: dict[str, str] = {}
    data = df.assign(_dt=pd.to_datetime(df["date"]))
    refunds = data[(data["op_type"] == REFUND) & (data["link_id"] == "")]
    for _, r in refunds.iterrows():
        cand = data[(data["merchant"] == r["merchant"]) & (data["amount"] < 0) & (-data["amount"] >= r["amount"] - 0.005)
                    & (data["_dt"] <= r["_dt"]) & (data["_dt"] >= r["_dt"] - timedelta(days=days))]
        if not cand.empty:
            links[r["id"]] = cand.sort_values("_dt").iloc[-1]["id"]
    return links


def lookup_rules(rules: pd.DataFrame) -> dict[str, tuple[str, str, str]]:
    """Память агента: merchant → (тип, категория, источник). Последнее правило важнее."""
    out: dict[str, tuple[str, str, str]] = {}
    for _, r in rules.iterrows():
        out[r["merchant"]] = (r["op_type"], r["category"], r["source"])
    return out

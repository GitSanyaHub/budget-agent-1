"""Модель данных: операция, результат разбора выписки, справочник категорий."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime

# Типы операций
EXPENSE = "Расход"
INCOME = "Доход"
OWN_TRANSFER = "Перевод себе"
REFUND = "Возврат"
CASHBACK = "Кэшбэк"
OP_TYPES = [EXPENSE, INCOME, OWN_TRANSFER, REFUND, CASHBACK]

# Фиксированный справочник категорий (из ДЗ 1: одна система вместо придумывания на ходу)
CATEGORIES: dict[str, str] = {
    "Продукты": "супермаркеты, магазины у дома, доставка продуктов (Пятёрочка, Перекрёсток, Самокат, ВкусВилл)",
    "Кафе и рестораны": "кафе, рестораны, кофейни, фастфуд, доставка готовой еды",
    "Транспорт": "метро, автобус, электрички, каршеринг, самокаты, топливо",
    "Такси": "Яндекс Go, Ситимобил и другие такси",
    "Связь и интернет": "мобильная связь, домашний интернет",
    "Подписки и сервисы": "онлайн-подписки, приложения, облака, стриминг",
    "Жильё и ЖКХ": "аренда, коммунальные платежи, ремонт",
    "Здоровье": "аптеки, клиники, анализы, спорт и фитнес",
    "Красота и уход": "салоны, косметика, парикмахерские",
    "Одежда и обувь": "магазины одежды и обуви",
    "Покупки и маркетплейсы": "Ozon, Wildberries, Яндекс Маркет, техника, товары для дома",
    "Досуг и развлечения": "кино, театры, концерты, билеты, хобби, игры",
    "Образование": "курсы, книги, обучение",
    "Подарки и благотворительность": "подарки, донаты, благотворительные фонды",
    "Путешествия": "авиабилеты, поезда, отели",
    "Переводы людям": "переводы другим людям по номеру телефона или карты",
    "Банковские услуги": "комиссии, плата за обслуживание и оповещения",
    "Кредиты": "погашение кредитов и кредитных карт",
    "Снятие наличных": "снятие в банкомате (наличные траты в учёт не входят)",
    "Прочее": "то, что не удалось отнести ни к одной категории",
}
INCOME_CATEGORIES = ["Зарплата", "Переводы от людей", "Проценты и кэшбэк", "Прочие доходы"]


@dataclass
class Transaction:
    bank: str  # "Сбербанк"
    date: datetime  # дата и время операции
    amount: float  # знак: минус = списание, плюс = зачисление
    description: str  # описание из выписки как есть
    account: str = ""  # последние цифры карты или счёта
    bank_category: str = ""  # категория, которую проставил банк («Супермаркеты», «Перевод СБП»…)
    ref: str = ""  # код авторизации: различает одинаковые операции в одну минуту
    balance_after: float | None = None  # остаток после операции — для проверки цепочки
    # Заполняются агентом
    merchant: str = ""
    op_type: str = ""
    category: str = ""
    source: str = ""  # правило | память | ИИ | человек
    confidence: float | None = None
    status: str = "new"  # new | done | question
    link_id: str = ""  # id парной операции (перевод себе, возврат)
    id: str = field(default="")

    def __post_init__(self) -> None:
        if not self.id:
            self.id = self.make_id()

    def make_id(self) -> str:
        key = f"{self.bank}|{self.date:%Y-%m-%d %H:%M}|{self.amount:.2f}|{self.description}|{self.account}|{self.ref}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

    def to_row(self) -> dict:
        row = asdict(self)
        row["date"] = self.date.strftime("%Y-%m-%d %H:%M")
        row.pop("balance_after")  # нужен только для сверки при разборе
        return row


@dataclass
class ParsedStatement:
    bank: str
    transactions: list[Transaction]
    period_start: datetime | None = None
    period_end: datetime | None = None
    total_in: float | None = None  # итог поступлений из выписки
    total_out: float | None = None  # итог списаний из выписки (положительное число)
    opening_balance: float | None = None
    closing_balance: float | None = None
    warnings: list[str] = field(default_factory=list)

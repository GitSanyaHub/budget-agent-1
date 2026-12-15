"""Синтетическая PDF-выписка Сбербанка для демонстрации (никаких реальных данных).

Формат повторяет «Выписку по платёжному счёту» из СберБанк Онлайн: итоги и остатки на первой странице,
операции от новых к старым, по две строки на операцию, категория банка и остаток после каждой операции.

Запуск: python scripts/make_demo_statements.py  → demo/sber_demo.pdf
"""
from __future__ import annotations

import io
import random
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "demo"
NBSP = " "
OWNER = "Демо Клиент Синтетический"
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/STIXTwoText.ttf",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
LINES_PER_PAGE = 66


def _font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont("Cyr", path))
            return "Cyr"
    raise SystemExit("Не найден TTF-шрифт с кириллицей")


def money(x: float) -> str:
    """12345.6 → «12 345,60» (неразрывный пробел, запятая), как в выписке Сбера."""
    return f"{abs(x):,.2f}".replace(",", NBSP).replace(".", ",")


Op = tuple[datetime, str, str, float]  # время, категория Сбера, описание, сумма (+ зачисление)


def auth_code(dt: datetime, desc: str, amt: float) -> str:
    """Код авторизации как у банка: один и тот же у операции в любой выписке (иначе пересекающиеся выписки задвоятся)."""
    import hashlib
    return f"{int(hashlib.sha1(f'{dt:%Y%m%d%H%M}|{desc}|{amt}'.encode()).hexdigest(), 16) % 900000 + 100000}"


def sber_lines(ops: list[Op], start: datetime, end: datetime, opening: float = 0.0) -> list[str]:
    """Строки выписки. ops — в любом порядке; в выписку попадают операции [start, end)."""
    sel = sorted(o for o in ops if start <= o[0] < end)
    balance, rows = opening, []
    for dt, cat, desc, amt in sel:
        balance = round(balance + amt, 2)
        sign = "+" if amt > 0 else ""
        card = "счету ****0001" if cat in ("Прочие операции", "Перевод СБП", "Перевод с карты", "Перевод на карту") else "карте ****0002"
        bal = ("-" if balance < 0 else "") + money(balance)
        rows.append([f"{dt:%d.%m.%Y %H:%M} {cat} {sign}{money(amt)} {bal}",
                     f"{dt:%d.%m.%Y} {auth_code(dt, desc, amt)} {desc}. Операция по {card}"])
    total_in = sum(a for *_, a in sel if a > 0)
    total_out = -sum(a for *_, a in sel if a < 0)
    header = ["Для проверки подлинности документа", "www.sberbank.ru", "Заказано в СберБанк Онлайн",
              "Выписка по платёжному счёту", f"За период {start:%d.%m.%Y} — {end - timedelta(days=1):%d.%m.%Y}",
              "Владелец счёта", OWNER, "Валюта Российский рубль", "ИТОГО ПО ОПЕРАЦИЯМ ЗА ПЕРИОД:",
              f"Остаток на {start:%d.%m.%Y} {money(opening)}", f"Пополнение {money(total_in)}",
              f"Списание {money(total_out)}", f"Остаток на {end - timedelta(days=1):%d.%m.%Y} {'-' if balance < 0 else ''}{money(balance)}",
              "Расшифровка операций", "ДАТА ОПЕРАЦИИ (МСК)"]
    lines, page = header[:], 1
    for row in reversed(rows):  # от новых к старым
        if len(lines) % LINES_PER_PAGE > LINES_PER_PAGE - 4:
            page += 1
            lines += ["Продолжение на следующей странице", f"Выписка по платёжному счёту Страница {page}",
                      "ДАТА ОПЕРАЦИИ (МСК)"]
        lines += row
    lines += [f"Дата формирования документа {end:%d.%m.%Y}", "ПАО Сбербанк. Генеральная лицензия Банка России"]
    return lines


def pdf_bytes(lines: list[str]) -> bytes:
    font = _font()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        if y < 50 or line.startswith("Выписка по платёжному счёту Страница"):
            c.showPage()
            y = 800
        c.setFont(font, 8)
        c.drawString(30, y, line)
        y -= 11
    c.save()
    return buf.getvalue()


SPENDING = [
    ("Супермаркеты", "PYATEROCHKA 1234 MOSCOW RUS", (-300, -1800), 5),
    ("Супермаркеты", "VKUSVILL 1234 MOSCOW RUS", (-400, -1600), 3),
    ("Прочие расходы", "WILDBERRIES MOSCOW RUS", (-500, -4000), 2),
    ("Транспорт", "YANDEX GO MOSCOW RUS", (-250, -900), 3),
    ("Транспорт", "METRO MOSKVA RUS", (-50, -90), 6),
    ("Рестораны и кафе", "DODO PIZZA MOSCOW RUS", (-600, -1500), 2),
    ("Рестораны и кафе", "STARS COFFEE MOSCOW RUS", (-250, -450), 4),
    ("Оплата по QR–коду СБП", "B123 Перекресток", (-400, -2200), 1),
    ("Здоровье и красота", "APTEKA RIGLA MOSCOW RUS", (-300, -1200), 1),
]
MONTHLY = [
    (5, "Прочие операции", "Заработная плата", 120000.0),
    (6, "Отдых и развлечения", "SPIRITFIT MOSCOW RUS", -2500.0),
    (8, "Коммунальные платежи, связь, интернет.", "MEGAFON MOSCOW RUS", -600.0),
    (10, "Прочие операции", "CSHBCK_АО НСПК", 350.0),
    (10, "Прочие операции", "SBERBANK ONL@IN KARTA-VKLAD", -15000.0),
    (12, "Прочие расходы", "KINOPOISK MOSCOW RUS", -299.0),
    (15, "Перевод с карты", "Перевод для С. Ольга Петровна", -3000.0),
    (20, "Перевод СБП", f"Перевод для {OWNER.split()[0][0]}. {' '.join(OWNER.split()[1:])}", -10000.0),
    (25, "Перевод СБП", "Перевод в T-Bank", -20000.0),
]


def build(seed: int = 7) -> None:
    rnd = random.Random(seed)
    OUT.mkdir(exist_ok=True)
    start, end = datetime(2026, 9, 1), datetime(2026, 12, 10)
    ops: list[Op] = []
    day = start
    while day < end:
        for dom, cat, desc, amt in MONTHLY:
            if day.day == dom:
                ops.append((day.replace(hour=rnd.randint(9, 21), minute=rnd.randint(0, 59)), cat, desc, amt))
        for cat, desc, (lo, hi), per_week in SPENDING:
            if rnd.random() < per_week / 7:
                ops.append((day.replace(hour=rnd.randint(8, 22), minute=rnd.randint(0, 59)), cat, desc,
                            round(rnd.uniform(hi, lo), 2)))
        day += timedelta(days=1)
    ops.append((datetime(2026, 10, 7, 11, 0), "Возврат, отмена операции", "WILDBERRIES MOSCOW RUS", 1200.0))
    (OUT / "sber_demo.pdf").write_bytes(pdf_bytes(sber_lines(ops, start, end, opening=60000.0)))
    print("Готово:", OUT / "sber_demo.pdf", f"операций: {len(ops)}")


if __name__ == "__main__":
    build()

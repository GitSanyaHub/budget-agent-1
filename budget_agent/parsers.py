"""Детерминированный парсер PDF «Выписка по платёжному счёту» Сбербанка (СберБанк Онлайн → «Выписки и справки»).

В выписке есть текстовый слой, поэтому OCR не нужен: текст достаётся pypdf, строки разбираются регулярными выражениями.
Каждая операция — две строки (описание иногда переносится на третью):

    07.12.2026 21:19 Супермаркеты 249,99 12 345,67        ← дата, время, категория Сбера, сумма (+ у зачислений), остаток
    07.12.2026 123456 PYATEROCHKA MOSCOW RUS. Операция по карте ****1234   ← дата обработки, код авторизации, описание

Имя владельца счёта в описаниях переводов заменяется на «владелец счёта»: так переводы самому себе распознаются
правилом, а ФИО не попадает ни в базу, ни в ИИ.
"""
from __future__ import annotations

import io
import re
from datetime import datetime

from pypdf import PdfReader

from .models import ParsedStatement, Transaction

SBER = "Сбербанк"
OWNER = "владелец счёта"

_SP = r"[ \u00a0\u202f]"
_AMOUNT = rf"\d{{1,3}}(?:{_SP}\d{{3}})*,\d\d"


class StatementFormatError(ValueError):
    """Файл не похож на поддерживаемую выписку или формат изменился."""


def to_number(text: str) -> float:
    clean = re.sub(r"[\s\u00a0\u202f₽$€+]", "", text).replace(",", ".").replace("−", "-")
    return float(clean)


def extract_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # повреждённый или не-PDF файл
        raise StatementFormatError(f"Не удалось прочитать PDF: {exc}") from exc


def detect_bank(text: str) -> str | None:
    head = text[:4000]
    if ("СберБанк" in head or "sberbank.ru" in head.lower()) and "Выписка по платёжному счёту" in head:
        return SBER
    return None


_HEAD = re.compile(rf"^(\d\d\.\d\d\.\d{{4}}) (\d\d:\d\d) (.+?) (\+?{_AMOUNT}) (-?{_AMOUNT})$")
_ANY_HEAD = re.compile(r"^\d\d\.\d\d\.\d{4} \d\d:\d\d \S")
_SECOND = re.compile(r"^\d\d\.\d\d\.\d{4}(?: (\d{6}))? ?(.*)$")
_STOP = re.compile(r"Продолжение на следующей странице|Дата формирования документа|Выписка по платёжному счёту Страница"
                   r"|^ДАТА ОПЕРАЦИИ|^ПАО Сбербанк\.")
_ACCOUNT = re.compile(r"\.?\s*Операция по (?:карте|счету|счёту)\s*\*{4}(\d{4})\s*$")


def _owner_pattern(text: str) -> re.Pattern | None:
    """«Иванов Иван Иванович» → шаблоны, которыми Сбер пишет владельца в переводах: «И. Иван Иванович»."""
    m = re.search(r"Владелец счёта\n([А-ЯЁ][а-яё-]+) ([А-ЯЁ][а-яё-]+)(?: ([А-ЯЁ][а-яё-]+))?", text)
    if not m:
        return None
    surname, name, patronymic = m.group(1), m.group(2), m.group(3)
    pat = rf"(?:{re.escape(surname)}|{surname[0]}\.) {re.escape(name)}"
    if patronymic:
        pat += rf"(?: {re.escape(patronymic)})?"
    return re.compile(pat + r"\b")


def parse_sber(text: str) -> ParsedStatement:
    st = ParsedStatement(bank=SBER, transactions=[])
    m = re.search(r"За период (\d\d\.\d\d\.\d{4}) — (\d\d\.\d\d\.\d{4})", text)
    if m:
        st.period_start = datetime.strptime(m.group(1), "%d.%m.%Y")
        st.period_end = datetime.strptime(m.group(2), "%d.%m.%Y")
    balances = re.findall(rf"Остаток на \d\d\.\d\d\.\d{{4}} (-?{_AMOUNT})", text[:5000])
    if len(balances) >= 2:
        st.opening_balance, st.closing_balance = to_number(balances[0]), to_number(balances[1])
    if m := re.search(rf"Пополнение ({_AMOUNT})", text[:5000]):
        st.total_in = to_number(m.group(1))
    if m := re.search(rf"Списание ({_AMOUNT})", text[:5000]):
        st.total_out = to_number(m.group(1))
    owner = _owner_pattern(text)

    lines = text.split("\n")
    heads = [(i, h) for i, line in enumerate(lines) if (h := _HEAD.match(line))]
    unparsed = sum(bool(_ANY_HEAD.match(line)) for line in lines) - len(heads)
    for k, (i, h) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        body: list[str] = []
        for line in lines[i + 1:end]:
            if _STOP.search(line):
                body.append(_STOP.split(line)[0])
                break
            body.append(line)
        second = _SECOND.match(body[0]) if body else None
        ref = second.group(1) or "" if second else ""
        desc = " ".join([second.group(2) if second else (body[0] if body else "")] + body[1:])
        desc = re.sub(r"\s+", " ", desc).strip()
        account = ""
        if acc := _ACCOUNT.search(desc):
            account, desc = acc.group(1), desc[: acc.start()].strip()
        if owner:
            desc = owner.sub(OWNER, desc)
        amount = to_number(h.group(4))
        st.transactions.append(Transaction(
            bank=SBER,
            date=datetime.strptime(f"{h.group(1)} {h.group(2)}", "%d.%m.%Y %H:%M"),
            amount=amount if h.group(4).startswith("+") else -amount,
            description=desc or h.group(3),
            account=account,
            bank_category=h.group(3).strip(),
            ref=ref,
            balance_after=to_number(h.group(5)),
        ))
    if unparsed > 0:
        st.warnings.append(f"Не разобрано строк, похожих на операции: {unparsed} — проверьте формат выписки")
    breaks = balance_breaks(st)
    if breaks:
        st.warnings.append(f"Цепочка остатков прерывается {breaks} раз(а): похоже, часть операций не разобрана")
    if not st.transactions:
        raise StatementFormatError("В выписке Сбера не найдено ни одной операции: возможно, изменился формат.")
    return st


def balance_gaps(st: ParsedStatement) -> list[tuple[Transaction, Transaction, float]]:
    """Разрывы цепочки остатков: (предыдущая, следующая операция, сумма, которой не хватает между ними).

    Остаток после каждой операции = остаток после предыдущей + сумма. Сбер выводит операции от новых к старым,
    поэтому берём тот порядок, в котором разрывов меньше, — это и есть хронологический."""
    ops = [t for t in st.transactions if t.balance_after is not None]

    def gaps(seq):
        out = []
        for prev, cur in zip(seq, seq[1:]):
            missing = round(cur.balance_after - prev.balance_after - cur.amount, 2)
            if abs(missing) >= 0.01:
                out.append((prev, cur, missing))
        return out

    forward, backward = gaps(ops), gaps(ops[::-1])
    return forward if len(forward) <= len(backward) else backward


def balance_breaks(st: ParsedStatement) -> int:
    return len(balance_gaps(st))


def parse_statement(data: bytes) -> ParsedStatement:
    text = extract_text(data)
    if detect_bank(text) == SBER:
        return parse_sber(text)
    raise StatementFormatError("Это не выписка Сбербанка. Загрузите PDF «Выписка по платёжному счёту» "
                               "из СберБанк Онлайн (раздел «Выписки и справки»).")

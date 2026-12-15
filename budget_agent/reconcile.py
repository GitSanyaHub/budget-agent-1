"""Автосверка: выписка банка — источник истины. Проверяем, что разобраны все операции."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import ParsedStatement


def rub(x: float) -> str:
    """1290.5 → «1 290,50» (неразрывный пробел между разрядами, запятая — как в выписке)."""
    return f"{x:,.2f}".replace(",", "\u00a0").replace(".", ",")


@dataclass
class ReconciliationResult:
    ok: bool
    difference: float
    details: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return "сошлось" if self.ok else f"расхождение {rub(self.difference)} ₽"


def reconcile(st: ParsedStatement) -> ReconciliationResult:
    details: list[str] = []
    diff = 0.0
    parsed_in = sum(t.amount for t in st.transactions if t.amount > 0)
    parsed_out = -sum(t.amount for t in st.transactions if t.amount < 0)

    if st.total_in is not None:
        d = round(parsed_in - st.total_in, 2)
        diff += abs(d)
        if d:
            details.append(f"Поступления: разобрано {rub(parsed_in)}, в выписке {rub(st.total_in)}")
    if st.total_out is not None:
        d = round(parsed_out - st.total_out, 2)
        diff += abs(d)
        if d:
            details.append(f"Списания: разобрано {rub(parsed_out)}, в выписке {rub(st.total_out)}")
    if st.total_in is None and st.total_out is None:
        details.append("В выписке нет итогов за период — сверка по итогам невозможна")

    details += st.warnings
    ok = diff < 0.01 and (st.total_in is not None or st.total_out is not None) and not st.warnings
    return ReconciliationResult(ok=ok, difference=round(diff, 2), details=details)


# ---------------------------------------------------------------- поиск причины расхождения (шаг TO-BE «Автосверка»)
EXPLAIN_PROMPT = """Ты помогаешь сверить разобранную выписку Сбербанка с её итогами. Разбор нашёл расхождение.
Тебе даны: итоги выписки и суммы разобранных операций, предупреждения парсера и разрывы цепочки остатков
(между двумя соседними операциями остаток изменился не на сумму операции — значит, между ними не хватает операций
на сумму missing). Найди наиболее вероятную причину и предложи человеку одно конкретное действие.
Не выдумывай операций, которых нет в данных. Ответ — JSON:
{"cause": "1–2 предложения о причине", "action": "что сделать человеку", "where": "даты или место в выписке, где искать"}"""


def _gap_facts(st: ParsedStatement, limit: int = 5) -> list[dict]:
    from .parsers import balance_gaps
    from .rules import mask_pii
    facts = []
    for prev, cur, missing in balance_gaps(st)[:limit]:
        facts.append({
            "between": f"{prev.date:%d.%m.%Y %H:%M} и {cur.date:%d.%m.%Y %H:%M}",
            "missing": missing,
            "before": {"amount": prev.amount, "balance": prev.balance_after, "category": prev.bank_category,
                       "description": mask_pii(prev.description)[:80]},
            "after": {"amount": cur.amount, "balance": cur.balance_after, "category": cur.bank_category,
                      "description": mask_pii(cur.description)[:80]},
        })
    return facts


def explain_by_rules(st: ParsedStatement, rec: ReconciliationResult) -> dict:
    """Объяснение без ИИ: по разрывам остатков видно, где и на какую сумму не хватает операций."""
    gaps = _gap_facts(st)
    if gaps:
        g = gaps[0]
        sign = "поступления" if g["missing"] > 0 else "списания"
        cause = (f"Между операциями {g['between']} остаток изменился не на сумму операции: не хватает {sign} "
                 f"на {rub(abs(g['missing']))} ₽" + (f" (и ещё {len(gaps) - 1} разрыв(а))." if len(gaps) > 1 else "."))
        where = g["between"]
    elif any("Не разобрано" in w for w in st.warnings):
        cause, where = "Часть строк выписки похожа на операции, но не разобрана: вероятно, изменился формат.", "по всей выписке"
    elif st.total_in is None and st.total_out is None:
        cause, where = "В файле нет итогов за период, сверять не с чем.", "первая страница выписки"
    else:
        cause, where = f"Суммы разобранных операций не совпали с итогами выписки на {rub(rec.difference)} ₽.", "итоги на первой странице"
    return {"cause": cause, "action": "Скачайте выписку заново за тот же период и загрузите её. Если расхождение повторится — "
                                      "найдите операцию в СберБанк Онлайн и внесите её вручную во вкладке «Операции».",
            "where": where, "source": "правило"}


def explain_discrepancy(llm, st: ParsedStatement, rec: ReconciliationResult) -> tuple[dict, int]:
    """ИИ ищет причину расхождения. Данные — только суммы, даты и замаскированные описания соседних операций."""
    import json
    facts = {"total_in": st.total_in, "total_out": st.total_out, "difference": rec.difference,
             "parsed_operations": len(st.transactions), "details": rec.details, "balance_gaps": _gap_facts(st)}
    res = llm.json(EXPLAIN_PROMPT, json.dumps(facts, ensure_ascii=False, default=str))
    base = explain_by_rules(st, rec)
    out = {k: str(res.data.get(k) or base[k]) for k in ("cause", "action", "where")} | {"source": "ИИ"}
    return out, res.tokens

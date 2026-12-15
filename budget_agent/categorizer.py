"""ИИ-категоризация новых продавцов: retrieval похожих правил из памяти + DeepSeek с оценкой уверенности."""
from __future__ import annotations

import json

import pandas as pd
from rapidfuzz import fuzz, process

from .llm import DeepSeek
from .models import CATEGORIES, INCOME_CATEGORIES, OP_TYPES

SYSTEM = """Ты — ИИ-агент учёта личного бюджета. Человек ведёт бюджет один, у него дебетовая карта Сбербанка.
Твоя задача: для каждого продавца (группы операций) определить тип операции и категорию.

Типы операций: {types}.
Категории расходов (выбирай строго из списка):
{categories}
Категории доходов: {income}.

Правила:
- Переводы владельцу счёта, между своими вкладами, зарплата и однозначные категории банка уже обработаны кодом.
- «категория_банка» — категория, которую проставил Сбер. Это подсказка, но грубая: «Здоровье и красота» — это и аптека («Здоровье»), и барбершоп («Красота и уход»); «Коммунальные платежи, связь, интернет.» — и ЖКХ, и связь; «Оплата по QR–коду СБП» и «Прочие расходы» ничего не говорят о товаре — смотри на продавца.
- Перевод в другой банк или из другого банка без имени получателя (T-Bank, Альфа-Банк, Яндекс) может быть как переводом себе, так и другому человеку — ставь уверенность не выше 0.5.
- Доставка готовой еды — «Кафе и рестораны», доставка продуктов — «Продукты».
- confidence — от 0 до 1: насколько ты уверен. Если не знаешь, что это за продавец, ставь ≤ 0.5. Не угадывай уверенно.
- merchant_name — понятное человеку название продавца на русском или латиницей, без городов и номеров.

Ответ — JSON: {{"items": [{{"key": "...", "op_type": "...", "category": "...", "merchant_name": "...", "confidence": 0.0, "reason": "кратко"}}]}}
"""


def _similar_examples(merchants: list[str], rules: pd.DataFrame, k: int = 3) -> list[dict]:
    """Простой retrieval: ближайшие по написанию продавцы из памяти правил как примеры для модели."""
    if rules.empty:
        return []
    known = rules.drop_duplicates("merchant", keep="last").set_index("merchant")
    examples: dict[str, dict] = {}
    for m in merchants:
        for name, score, _ in process.extract(m, known.index.tolist(), scorer=fuzz.token_set_ratio, limit=k):
            if score >= 60:
                r = known.loc[name]
                examples[name] = {"merchant": name, "op_type": r["op_type"], "category": r["category"]}
    return list(examples.values())[:40]


def categorize_groups(llm: DeepSeek, groups: pd.DataFrame, rules: pd.DataFrame, batch: int = 30) -> tuple[pd.DataFrame, int]:
    """groups: merchant, samples, sign, count, avg_amount. Возвращает решения и потраченные токены."""
    system = SYSTEM.format(
        types=", ".join(OP_TYPES),
        categories="\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items()),
        income=", ".join(INCOME_CATEGORIES),
    )
    rows, tokens = [], 0
    for start in range(0, len(groups), batch):
        chunk = groups.iloc[start:start + batch]
        payload = {
            "примеры_из_памяти": _similar_examples(chunk["merchant"].tolist(), rules),
            "продавцы": [
                {"key": r.merchant, "описания": r.samples, "категория_банка": r.bank_category, "направление": "зачисление" if r.sign > 0 else "списание",
                 "операций": int(r["count"]), "средняя_сумма": round(abs(r.avg_amount))}
                for _, r in chunk.iterrows()
            ],
        }
        result = llm.json(system, json.dumps(payload, ensure_ascii=False))
        tokens += result.tokens
        by_key = {item.get("key"): item for item in result.data.get("items", [])}
        for _, r in chunk.iterrows():
            item = by_key.get(r.merchant, {})
            category = item.get("category", "Прочее")
            op_type = item.get("op_type", "Расход")
            valid = category in CATEGORIES or category in INCOME_CATEGORIES or op_type == "Перевод себе"
            rows.append({
                "merchant": r.merchant,
                "op_type": op_type if op_type in OP_TYPES else "Расход",
                "category": category if valid else "Прочее",
                "merchant_name": item.get("merchant_name", r.merchant),
                "confidence": float(item.get("confidence", 0)) if valid else 0.0,
                "reason": item.get("reason", "нет ответа модели" if not item else ""),
            })
    return pd.DataFrame(rows), tokens


def suggest_options(category: str, op_type: str, merchant: str, rules: pd.DataFrame,
                    ambiguous_transfer: bool = False, income: bool = False) -> list[str]:
    """Варианты ответа для вопроса человеку: гипотеза модели + похожие категории из памяти + частые."""
    options = [category] if category else []
    people = "Переводы от людей" if income else "Переводы людям"
    if op_type == "Перевод себе" or ambiguous_transfer:
        options = ["Перевод себе", people] + options
    if not rules.empty:
        for name, score, _ in process.extract(merchant, rules["merchant"].tolist(), scorer=fuzz.token_set_ratio, limit=5):
            if score >= 60:
                cat = rules.loc[rules["merchant"] == name, "category"].iloc[-1]
                if isinstance(cat, str) and cat and cat not in options:  # у «перевода себе» категории нет (NaN)
                    options.append(cat)
    options = [o for o in options if isinstance(o, str) and o]
    options += ["Переводы от людей", "Прочие доходы"] if income else ["Покупки и маркетплейсы", "Прочее"]
    return list(dict.fromkeys(options))[:4]

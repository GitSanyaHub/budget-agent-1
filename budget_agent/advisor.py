"""ИИ-аналитик: предупреждения о лимитах, отчёт месяца с проектом лимитов, чат с инструментами."""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from .analytics import limits_status, month_summary, prepare, propose_limits, spending
from .journal import Journal
from .llm import DeepSeek
from .storage import Storage

ADVISOR_SYSTEM = """Ты — ИИ-аналитик личного бюджета. Пишешь по-русски, коротко и конкретно, с цифрами.
Не морализируй. Решения о тратах и лимитах принимает человек: ты объясняешь и предлагаешь."""


def risk_alerts(llm: DeepSeek, df: pd.DataFrame, status: pd.DataFrame, journal: Journal) -> list[str]:
    risky = status[status["Статус"] != "в норме"]
    if risky.empty:
        return []
    month = datetime.now().strftime("%Y-%m")
    sp = spending(df[df["month"] == month])
    payload = []
    for _, r in risky.iterrows():
        top = sp[sp["category"] == r["Категория"]].nlargest(3, "spent")[["date", "merchant", "spent"]]
        payload.append({**r.to_dict(), "крупные_траты": top.to_dict("records")})
    with journal.stage("ИИ: предупреждения о лимитах") as info:
        res = llm.json(ADVISOR_SYSTEM + '\nВерни JSON {"alerts": ["..."]}: по одному сообщению на категорию, '
                       "1–2 предложения: что происходит, из-за каких трат, сколько можно тратить в день до конца месяца.",
                       json.dumps(payload, ensure_ascii=False, default=str))
        info["tokens"] = res.tokens
        info["message"] = f"Категорий в зоне риска: {len(payload)}"
    return res.data.get("alerts", [])


def monthly_report(llm: DeepSeek, df: pd.DataFrame, month: str, journal: Journal) -> dict:
    months = sorted(m for m in df["month"].dropna().unique() if m <= month)[-4:]
    history = [month_summary(df, m) for m in months]
    proposed = propose_limits(df[df["month"] <= month])
    with journal.stage("ИИ: отчёт месяца") as info:
        res = llm.json(
            ADVISOR_SYSTEM + """
Подготовь отчёт за месяц. Верни JSON:
{"summary": "3–4 предложения: итог месяца, норма сбережений, главное отклонение",
 "insights": ["3–5 наблюдений с цифрами: рост категорий, аномалии, регулярные списания и подписки"],
 "limits": {"Категория": число},
 "limits_comment": "почему такие лимиты"}
Лимиты предлагай на основе медианы трат (proposed_by_median) и наблюдений, круглыми числами.""",
            json.dumps({"month": month, "history": history, "proposed_by_median": proposed}, ensure_ascii=False))
        info["tokens"] = res.tokens
        info["message"] = f"Отчёт за {month}"
    return res.data


# ---------------------------------------------------------------- чат с инструментами
TOOLS = [
    {"type": "function", "function": {
        "name": "month_summary", "description": "Доходы, расходы, норма сбережений, траты по категориям и топ продавцов за месяц",
        "parameters": {"type": "object", "properties": {"month": {"type": "string", "description": "YYYY-MM"}}, "required": ["month"]}}},
    {"type": "function", "function": {
        "name": "find_transactions", "description": "Поиск операций по продавцу/описанию, категории и периоду",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "подстрока в описании или продавце"},
            "category": {"type": "string"}, "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD"}, "limit": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "limits_status", "description": "Лимиты текущего месяца: потрачено, прогноз, статус", "parameters": {"type": "object", "properties": {}}}},
]


class ChatAgent:
    def __init__(self, llm: DeepSeek, storage: Storage):
        self.llm, self.storage = llm, storage

    def _call(self, name: str, args: dict, df: pd.DataFrame) -> str:
        if name == "month_summary":
            return json.dumps(month_summary(df, args.get("month") or datetime.now().strftime("%Y-%m")), ensure_ascii=False)
        if name == "find_transactions":
            q = df
            if args.get("query"):
                s = args["query"].lower()
                q = q[q["description"].str.lower().str.contains(s, regex=False) | q["merchant"].str.lower().str.contains(s, regex=False)]
            if args.get("category"):
                q = q[q["category"] == args["category"]]
            if args.get("date_from"):
                q = q[q["dt"] >= args["date_from"]]
            if args.get("date_to"):
                q = q[q["dt"] <= args["date_to"] + " 23:59"]
            cols = ["date", "bank", "amount", "merchant", "category", "op_type"]
            return json.dumps({"count": len(q), "sum": round(q["amount"].sum(), 2),
                               "items": q.sort_values("dt").tail(int(args.get("limit") or 20))[cols].to_dict("records")},
                              ensure_ascii=False)
        if name == "limits_status":
            return limits_status(df, self.storage.load("Лимиты")).to_json(orient="records", force_ascii=False)
        return json.dumps({"error": f"нет инструмента {name}"})

    def answer(self, history: list[dict], question: str) -> tuple[str, list[str]]:
        journal = Journal(self.storage)
        df = prepare(self.storage.load("Операции"))
        messages = [{"role": "system", "content": ADVISOR_SYSTEM + f"\nСегодня {datetime.now():%Y-%m-%d}. "
                     "Для любых цифр вызывай инструменты, не выдумывай данные."}] + history + [{"role": "user", "content": question}]
        used: list[str] = []
        tokens_before = self.llm.tokens_used
        answer = "Не удалось получить ответ за 5 шагов, попробуйте переформулировать вопрос."
        with journal.stage("ИИ: чат") as info:
            for _ in range(5):
                msg = self.llm.chat(messages, tools=TOOLS)
                if not msg.tool_calls:
                    answer = msg.content or ""
                    info["message"] = f"Вопрос: {question[:80]} | инструменты: {', '.join(used) or 'нет'}"
                    break
                messages.append({"role": "assistant", "content": msg.content or "",
                                 "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
                for tc in msg.tool_calls:
                    used.append(tc.function.name)
                    try:
                        result = self._call(tc.function.name, json.loads(tc.function.arguments or "{}"), df)
                    except Exception as exc:  # ошибка инструмента возвращается модели, а не роняет чат
                        result = json.dumps({"error": str(exc)})
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            else:
                info["status"] = "warning"
                info["message"] = "Превышено число шагов"
            info["tokens"] = self.llm.tokens_used - tokens_before
        journal.flush()
        return answer, used

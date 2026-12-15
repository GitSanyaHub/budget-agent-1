"""HTTP API для нового веб-интерфейса (web/). Тонкий слой над тем же агентом, что и Streamlit:
вся логика остаётся в pipeline/analytics/advisor, здесь только чтение таблиц и вызовы методов.

Запуск: uvicorn budget_agent.api:app --port 8600   (собранный фронтенд из web/dist отдаётся на /)
"""
from __future__ import annotations

import json
import queue
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import clock
from .analytics import limits_status, month_summary, prepare, propose_limits, spending
from .config import load_settings
from .models import CASHBACK, CATEGORIES, EXPENSE, INCOME, INCOME_CATEGORIES, OP_TYPES, OWN_TRANSFER, REFUND
from .pipeline import BudgetAgent
from .storage import make_storage

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "web" / "dist"

settings = load_settings()
storage = make_storage(settings)
agent = BudgetAgent(storage, settings)
app = FastAPI(title="Бюджет · API", docs_url="/api/docs", openapi_url="/api/openapi.json")


# ---------------------------------------------------------------- helpers
def records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso")) if len(df) else []


PENDING = "На разборе"


def ops_df(pending: bool = False) -> pd.DataFrame:
    """pending=True: операции, по которым ждём ответа человека, показываются отдельной категорией, а не догадкой ИИ."""
    df = prepare(storage.load("Операции")).dropna(subset=["dt"])
    if pending:
        df.loc[df["status"] == "question", "category"] = PENDING
    return df


def r2(x) -> float:
    return round(float(x), 2)


def months_of(df: pd.DataFrame) -> list[str]:
    return sorted(df["month"].dropna().unique().tolist())


def pick_month(df: pd.DataFrame, month: str | None) -> str:
    ms = months_of(df)
    if month and month in ms:
        return month
    return ms[-1] if ms else clock.now().strftime("%Y-%m")


def prev_month(month: str) -> str:
    p = pd.Period(month, "M") - 1
    return str(p)


# ---------------------------------------------------------------- meta
@app.get("/api/meta")
def meta():
    df = ops_df()
    q = storage.load("Вопросы")
    return {
        "categories": list(CATEGORIES),
        "income_categories": INCOME_CATEGORIES,
        "op_types": OP_TYPES,
        "months": months_of(df),
        "open_questions": int((q["status"] == "open").sum()),
        "operations": int(len(df)),
        "storage": "SQLite" if settings.storage == "local" else "Google Sheets",
        "db": settings.local_db_path.name if settings.storage == "local" else "",
        "model": settings.deepseek_model,
        "has_llm": bool(settings.deepseek_api_key),
        "today": clock.now().strftime("%Y-%m-%d"),
    }


# ---------------------------------------------------------------- обзор месяца
@app.get("/api/overview")
def overview(month: str | None = None):
    df = ops_df(pending=True)
    month = pick_month(df, month)
    pm = prev_month(month)
    cur, prev = month_summary(df, month), month_summary(df, pm)
    period = pd.Period(month, "M")
    days = period.days_in_month

    def daily(m: str) -> list[float]:
        sp = spending(df[df["month"] == m])
        by_day = sp.groupby(sp["dt"].dt.day)["spent"].sum()
        return [r2(by_day.get(d, 0)) for d in range(1, pd.Period(m, "M").days_in_month + 1)]

    cur_daily, prev_daily = daily(month), daily(pm)
    m = df[df["month"] == month]
    sp = spending(m)
    by_cat_prev = prev["by_category"]
    limits = storage.load("Лимиты")
    lim_map = {r["category"]: float(r["monthly_limit"] or 0) for _, r in limits.iterrows()}
    categories = [{"category": c, "spent": r2(v), "prev": r2(by_cat_prev.get(c, 0)), "limit": lim_map.get(c) or None,
                   "count": int((sp["category"] == c).sum())}
                  for c, v in cur["by_category"].items() if v > 0]
    top = (sp.groupby("merchant").agg(spent=("spent", "sum"), count=("spent", "size"), category=("category", "last"))
           .sort_values("spent", ascending=False).head(8).reset_index())
    recent = m.sort_values("dt", ascending=False).head(8)
    uploads = storage.load("Загрузки")
    last_upload = records(uploads.tail(1))[0] if len(uploads) else None
    status = limits_status(df, limits) if month == clock.now().strftime("%Y-%m") else pd.DataFrame()
    transfers = m.loc[m["op_type"] == OWN_TRANSFER, "amount"].abs().sum()
    return {
        "month": month,
        "prev_month": pm,
        "days": days,
        "income": cur["income"], "spent": cur["spent"], "savings_rate": cur["savings_rate"],
        "prev_income": prev["income"], "prev_spent": prev["spent"], "prev_savings_rate": prev["savings_rate"],
        "operations": cur["operations"], "own_transfers": r2(transfers),
        "daily": cur_daily, "prev_daily": prev_daily,
        "categories": categories,
        "top_merchants": records(top.assign(spent=top["spent"].round(2))),
        "recent": records(recent[["id", "date", "amount", "merchant", "description", "category", "op_type", "source"]]),
        "limits": records(status),
        "last_upload": last_upload,
    }


# ---------------------------------------------------------------- аналитика
@app.get("/api/analytics")
def analytics(month: str | None = None):
    df = ops_df(pending=True)
    month = pick_month(df, month)
    sp_all = spending(df)
    ms = months_of(df)[-12:]
    top_cats = sp_all[sp_all["month"].isin(ms)].groupby("category")["spent"].sum().sort_values(ascending=False)
    main = top_cats.head(8).index.tolist()
    pivot = (sp_all[sp_all["month"].isin(ms)].assign(category=lambda d: d["category"].where(d["category"].isin(main), "Остальное"))
             .pivot_table(index="month", columns="category", values="spent", aggfunc="sum", fill_value=0).reindex(ms, fill_value=0))
    income = df[df["op_type"].isin([INCOME, CASHBACK])].groupby("month")["amount"].sum().reindex(ms, fill_value=0)
    monthly = {"months": ms, "income": [r2(v) for v in income],
               "series": [{"category": c, "values": [r2(v) for v in pivot[c]]} for c in pivot.columns]}

    # поток денег за месяц: доходы → категории → продавцы
    m = df[df["month"] == month]
    sp = spending(m)
    inc = m[m["op_type"].isin([INCOME, CASHBACK])]
    inc_by = inc.groupby(inc["category"].replace("", "Прочие доходы"))["amount"].sum()
    by_cat = sp.groupby("category")["spent"].sum().sort_values(ascending=False)
    by_cat = by_cat[by_cat > 0]
    nodes, links = [{"name": "Доходы", "kind": "hub"}], []
    for c, v in inc_by.items():
        if v > 0:
            nodes.append({"name": c, "kind": "income"})
            links.append({"source": c, "target": "Доходы", "value": r2(v)})
    for c, v in by_cat.items():
        nodes.append({"name": c, "kind": "category"})
        links.append({"source": "Доходы", "target": c, "value": r2(v)})
        mer = sp[sp["category"] == c].groupby("merchant")["spent"].sum().sort_values(ascending=False)
        head, rest = mer.head(3), mer.iloc[3:].sum()
        for name, val in head.items():
            if val > 0:
                key = f"{name} "  # пробел: продавец не совпадёт по имени с категорией
                nodes.append({"name": key, "kind": "merchant"})
                links.append({"source": c, "target": key, "value": r2(val)})
        if rest > 0:
            key = f"ещё · {c}"
            nodes.append({"name": key, "kind": "merchant"})
            links.append({"source": c, "target": key, "value": r2(rest)})
    saved = inc_by.sum() - by_cat.sum()
    if saved > 0:
        nodes.append({"name": "Осталось", "kind": "saved"})
        links.append({"source": "Доходы", "target": "Осталось", "value": r2(saved)})
    if inc_by.sum() <= 0:  # без доходов: поток начинается с «Расходов»
        nodes = [n for n in nodes if n["kind"] != "saved"]
        links = [lk for lk in links if lk["target"] != "Осталось"]
        nodes[0]["name"] = "Доходы"

    # календарь трат за последний год
    end = df["dt"].max().normalize() if len(df) else pd.Timestamp(clock.now().date())
    first = df["dt"].min().to_period("M").start_time if len(df) else end
    start = max(end - pd.Timedelta(days=364), first)  # короткая история — календарь не растягиваем на пустой год
    day = sp_all[(sp_all["dt"] >= start)].groupby(sp_all["dt"].dt.strftime("%Y-%m-%d"))["spent"].sum()
    calendar = [[d, r2(v)] for d, v in day.items() if v > 0]

    # когда тратятся деньги: день недели × час
    week = sp_all[sp_all["dt"] >= start]
    grid = week.groupby([week["dt"].dt.day_of_week, week["dt"].dt.hour])["spent"].sum()
    heat = [[int(h), int(d), r2(v)] for (d, h), v in grid.items()]

    top = (sp.groupby("merchant").agg(spent=("spent", "sum"), count=("spent", "size"), category=("category", "last"))
           .sort_values("spent", ascending=False).head(12).reset_index())
    return {"month": month, "monthly": monthly, "sankey": {"nodes": nodes, "links": links},
            "calendar": {"start": f"{start:%Y-%m-%d}", "end": f"{end:%Y-%m-%d}", "days": calendar},
            "heat": heat, "top_merchants": records(top.assign(spent=top["spent"].round(2)))}


# ---------------------------------------------------------------- операции
@app.get("/api/operations")
def operations():
    df = ops_df().sort_values("dt", ascending=False)
    cols = ["id", "date", "amount", "merchant", "description", "bank_category", "category", "op_type", "source",
            "confidence", "status", "month", "account"]
    return records(df[cols])


class Correction(BaseModel):
    category: str
    op_type: str = EXPENSE
    apply_to_merchant: bool = True


@app.post("/api/operations/{tx_id}")
def correct(tx_id: str, body: Correction):
    if body.op_type not in OP_TYPES:
        raise HTTPException(400, "Неизвестный тип операции")
    n = agent.correct(tx_id, "" if body.op_type == OWN_TRANSFER else body.category, body.op_type, body.apply_to_merchant)
    return {"updated": n}


# ---------------------------------------------------------------- вопросы
@app.get("/api/questions")
def questions():
    q = storage.load("Вопросы")
    q = q[q["status"] == "open"].copy()
    ops = storage.load("Операции")
    out = []
    for r in records(q):
        try:
            r["options"] = [o for o in json.loads(r.get("options") or "[]") if isinstance(o, str) and o]
        except json.JSONDecodeError:
            r["options"] = []
        hit = ops[ops["merchant"] == r["merchant"]]
        amounts = pd.to_numeric(hit["amount"], errors="coerce")
        r["total"] = r2(amounts.sum()) if len(hit) else 0
        r["bank_category"] = hit["bank_category"].mode().iloc[0] if len(hit) and hit["bank_category"].ne("").any() else ""
        r["examples"] = records(hit.sort_values("date", ascending=False).head(3)[["date", "amount", "description"]])
        out.append(r)
    return out


class Answer(BaseModel):
    answer: str


@app.post("/api/questions/{qid}")
def answer(qid: str, body: Answer):
    q = storage.load("Вопросы")
    if not (q["id"] == qid).any():
        raise HTTPException(404, "Вопрос не найден")
    return {"updated": agent.answer_question(qid, body.answer)}


# ---------------------------------------------------------------- загрузка с живым прогрессом (SSE)
@app.post("/api/ingest")
async def ingest(files: list[UploadFile] = File(...), since: str = Form(...)):
    payload = [(f.filename or "file.pdf", await f.read()) for f in files]
    try:
        since_dt = datetime.strptime(since, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "Дата в формате ГГГГ-ММ-ДД")
    events: queue.Queue = queue.Queue()

    def run():
        try:
            report = agent.ingest(payload, since_dt, listener=lambda e: events.put({"type": "stage", **e}))
            events.put({"type": "done", "report": asdict(report)})
        except Exception as exc:  # noqa: BLE001
            events.put({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        events.put(None)

    threading.Thread(target=run, daemon=True).start()

    def stream():
        while (e := events.get()) is not None:
            yield f"data: {json.dumps(e, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/uploads")
def uploads():
    return records(storage.load("Загрузки").iloc[::-1].head(20))


class ReconciliationDecision(BaseModel):
    file_name: str
    decision: str  # accept | reupload


@app.post("/api/uploads/{run_id}/reconciliation")
def confirm_reconciliation(run_id: str, body: ReconciliationDecision):
    if body.decision not in ("accept", "reupload"):
        raise HTTPException(400, "decision: accept или reupload")
    agent.confirm_reconciliation(run_id, body.file_name, body.decision)
    return {"ok": True}


# ---------------------------------------------------------------- лимиты
@app.get("/api/limits")
def limits():
    df = ops_df(pending=True)  # неразобранные операции не раздувают «Прочее»
    lim = storage.load("Лимиты")
    return {"limits": records(lim), "status": records(limits_status(df, lim)), "proposal": propose_limits(df)}


class LimitsBody(BaseModel):
    limits: dict[str, float]


@app.put("/api/limits")
def save_limits(body: LimitsBody):
    rows = [{"category": c, "monthly_limit": float(v), "updated_at": clock.now().strftime("%Y-%m-%d")}
            for c, v in body.limits.items() if v and v > 0]
    storage.replace("Лимиты", pd.DataFrame(rows, columns=["category", "monthly_limit", "updated_at"]))
    return {"saved": len(rows)}


# ---------------------------------------------------------------- журнал и чат
@app.get("/api/journal")
def journal():
    j = storage.load("Журнал")
    return records(j.iloc[::-1].head(200))


class ChatBody(BaseModel):
    history: list[dict] = []
    question: str


@app.post("/api/chat")
def chat(body: ChatBody):
    if not settings.deepseek_api_key:
        raise HTTPException(503, "Нет ключа DeepSeek: чат недоступен")
    from .advisor import ChatAgent
    history = [{"role": m.get("role"), "content": m.get("content", "")} for m in body.history[-10:]
               if m.get("role") in ("user", "assistant")]
    text, tools = ChatAgent(agent.llm, storage).answer(history, body.question)
    return {"answer": text, "tools": tools}


# ---------------------------------------------------------------- фронтенд
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = DIST / path
        return FileResponse(file if path and file.is_file() else DIST / "index.html")

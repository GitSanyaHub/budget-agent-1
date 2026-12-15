"""Расчёты для контроля плана: траты по категориям, лимиты, прогноз до конца месяца, предупреждения."""
from __future__ import annotations

import calendar
import math
from datetime import date, datetime

import pandas as pd

from . import clock
from .models import CASHBACK, EXPENSE, INCOME, REFUND


def prepare(ops: pd.DataFrame) -> pd.DataFrame:
    df = ops.copy()
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)
    df["dt"] = pd.to_datetime(df["date"], errors="coerce")
    df["month"] = df["dt"].dt.strftime("%Y-%m")
    return df


def spending(df: pd.DataFrame) -> pd.DataFrame:
    """Расходы с учётом возвратов: расход положительным числом по категориям."""
    exp = df[df["op_type"] == EXPENSE].assign(spent=lambda d: -d["amount"])
    ref = df[df["op_type"] == REFUND].assign(spent=lambda d: -d["amount"])
    ref = ref.assign(category=ref["category"].replace("", "Прочее"))
    return pd.concat([exp, ref])


def month_summary(df: pd.DataFrame, month: str) -> dict:
    m = df[df["month"] == month]
    sp = spending(m)
    income = m.loc[m["op_type"].isin([INCOME, CASHBACK]), "amount"].sum()
    total_spent = sp["spent"].sum()
    return {
        "month": month,
        "income": round(income, 2),
        "spent": round(total_spent, 2),
        "savings_rate": round((income - total_spent) / income, 3) if income > 0 else None,
        "by_category": sp.groupby("category")["spent"].sum().sort_values(ascending=False).round(2).to_dict(),
        "top_merchants": sp.groupby("merchant")["spent"].sum().sort_values(ascending=False).head(10).round(2).to_dict(),
        "operations": int(len(m)),
    }


def limits_status(df: pd.DataFrame, limits: pd.DataFrame, today: date | None = None, alert: float = 0.8) -> pd.DataFrame:
    today = today or clock.now().date()
    month = today.strftime("%Y-%m")
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    passed = today.day
    sp = spending(df[df["month"] == month]).groupby("category")["spent"].sum()
    rows = []
    for _, lim in limits.iterrows():
        limit = float(lim["monthly_limit"] or 0)
        if limit <= 0:
            continue
        spent = float(sp.get(lim["category"], 0))
        forecast = spent / passed * days_in_month if passed else spent
        left = limit - spent
        per_day = left / max(days_in_month - passed + 1, 1)
        if spent >= limit:
            state = "превышен"
        elif spent >= alert * limit or forecast > limit:
            state = "риск"
        else:
            state = "в норме"
        rows.append({"Категория": lim["category"], "Лимит": limit, "Потрачено": round(spent, 2),
                     "Использовано": round(spent / limit, 3), "Прогноз": round(forecast, 2),
                     "Можно в день": round(max(per_day, 0), 2), "Статус": state})
    return pd.DataFrame(rows)


def propose_limits(df: pd.DataFrame, months: int = 3) -> dict[str, float]:
    """Лимит = медиана трат категории за последние полные месяцы, округлённая вверх до 500 ₽."""
    current = clock.now().strftime("%Y-%m")
    sp = spending(df[df["month"] < current])
    if sp.empty:
        return {}
    last = sorted(sp["month"].unique())[-months:]
    pivot = sp[sp["month"].isin(last)].pivot_table(index="category", columns="month", values="spent",
                                                    aggfunc="sum", fill_value=0)
    return {cat: float(math.ceil(v / 500) * 500) for cat, v in pivot.median(axis=1).items() if v > 0}

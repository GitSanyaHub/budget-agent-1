"""Бизнес-метрики процесса и метрики надёжности агента (ДЗ 3).

Все метрики считаются по данным самого агента: листы «Операции», «Вопросы», «Загрузки», «Журнал», «Лимиты».
Единица анализа — недельная загрузка выписки (запуск конвейера, run_id).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .analytics import prepare, spending

AUTO_SOURCES = {"правило", "банк", "память", "ИИ"}
DOWNLOAD_MINUTES = 2.0  # скачать выписку в СберБанк Онлайн и перетащить в окно — оценка, не измеряется
SESSION_CAP_MIN = 60  # ответы позже часа после загрузки считаем отдельным заходом и не суммируем ожидание


@dataclass(frozen=True)
class Metric:
    key: str
    name: str
    unit: str
    target: float
    higher_is_better: bool
    baseline: str  # значение в AS-IS (интервью, ДЗ 1)
    why: str

    def ok(self, value: float | None) -> bool | None:
        if value is None or pd.isna(value):
            return None
        return bool(value >= self.target if self.higher_is_better else value <= self.target)


BUSINESS = [
    Metric("human_minutes", "Время человека на недельный цикл", "мин", 5, False, "60–90 мин",
           "Главная боль AS-IS — час ручного переноса; из-за него недели пропускаются"),
    Metric("auto_share", "Доля операций без участия человека", "%", 90, True, "0 %",
           "Показывает, какую часть работы агент реально снял с человека"),
    Metric("questions", "Вопросов человеку за загрузку", "шт", 5, False, "35–50 ручных решений",
           "Нагрузка на человека; должна падать за счёт памяти правил"),
    Metric("ai_precision", "Точность уверенных решений ИИ", "%", 95, True, "—",
           "Если ИИ уверенно ошибается, человек перестаёт доверять сводке"),
    Metric("other_share", "Доля «Прочего» в расходах", "%", 3, False, "10–15 %",
           "Неразобранные траты делают анализ бесполезным"),
    Metric("reconciled", "Загрузки, сошедшиеся с итогами банка", "%", 100, True, "сверка вручную, часто пропускается",
           "Гарантия полноты: ни одна операция не потеряна"),
    Metric("regularity", "Недели с загрузкой", "%", 100, True, "≈75 % (пропуск ~1 недели в месяц)",
           "Учёт полезен, только если он регулярный"),
    Metric("limits_kept", "Категории в пределах лимита", "%", 80, True, "о превышении узнаёт в конце месяца",
           "Цель процесса — контроль плана, а не только учёт"),
]

RELIABILITY = [
    Metric("failed_runs", "Доля запусков с ошибкой", "%", 5, False, "—", "Общая надёжность конвейера"),
    Metric("llm_fallback", "Запуски, где ИИ был недоступен", "%", 5, False, "—",
           "Отказ ИИ не ломает процесс, но увеличивает число вопросов человеку"),
    Metric("p95_run_sec", "Время обработки загрузки (p95)", "с", 60, False, "—", "Человек ждёт ответа агента"),
]
ALL = {m.key: m for m in BUSINESS + RELIABILITY}


# ---------------------------------------------------------------- подготовка

def _ts(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.replace("", None), errors="coerce")


def ingest_runs(uploads: pd.DataFrame, journal: pd.DataFrame) -> pd.DataFrame:
    """Одна строка на запуск загрузки: время, неделя, сверка, ошибки, длительность, токены."""
    if uploads.empty:
        return pd.DataFrame(columns=["run_id", "ts", "week", "reconciled", "file_error", "has_error",
                                     "llm_fallback", "duration_s", "tokens", "error_stage"])
    up = uploads.assign(ts=_ts(uploads["ts"]))
    runs = up.groupby("run_id").agg(
        ts=("ts", "min"),
        reconciled=("reconciliation", lambda s: bool((s == "сошлось").all())),
        file_error=("reconciliation", lambda s: bool(s.str.startswith("ошибка").any())),
    ).reset_index()
    j = journal[journal["run_id"].isin(runs["run_id"])]
    per_run = j.groupby("run_id").agg(
        has_error=("status", lambda s: bool((s == "error").any())),
        duration_s=("duration_ms", lambda s: s.fillna(0).sum() / 1000),
        tokens=("tokens", lambda s: s.fillna(0).sum()),
    )
    llm_err = j[(j["stage"] == "ИИ-категоризация") & (j["status"] == "error")].groupby("run_id").size()
    first_err = j[j["status"] == "error"].sort_values("ts").groupby("run_id")["stage"].first()
    runs = runs.join(per_run, on="run_id")
    runs["llm_fallback"] = runs["run_id"].map(llm_err).fillna(0) > 0
    runs["error_stage"] = runs["run_id"].map(first_err.to_dict()).astype(object).where(lambda x: x.notna(), "")
    runs["has_error"] = runs["has_error"].fillna(False) | runs["file_error"]
    runs["week"] = runs["ts"].dt.to_period("W-SUN").dt.start_time
    return runs.sort_values("ts").reset_index(drop=True)


def _pct(num: float, den: float) -> float | None:
    return round(100 * num / den, 1) if den else None


# ---------------------------------------------------------------- по неделям

def weekly(ops: pd.DataFrame, questions: pd.DataFrame, uploads: pd.DataFrame, journal: pd.DataFrame,
           threshold: float = 0.75) -> pd.DataFrame:
    """Таблица «неделя × метрика» — основа графиков дашборда."""
    runs = ingest_runs(uploads, journal)
    if runs.empty:
        return pd.DataFrame()
    ops = prepare(ops)
    q = questions.assign(created=_ts(questions["created_at"]), answered=_ts(questions["answered_at"]))
    rows = []
    for week, wr in runs.groupby("week"):
        ids = set(wr["run_id"])
        wops = ops[ops["run_id"].isin(ids)]
        wq = q[q["run_id"].isin(ids)]
        categorised = wops[wops["op_type"] != ""]
        # ждущие ответа человека не считаются автоматическими, даже если у них есть догадка ИИ
        auto = (categorised["source"].isin(AUTO_SOURCES) & (categorised["status"] != "question")).sum()
        confident = wops[(wops["ai_category"] != "") & (pd.to_numeric(wops["ai_confidence"]) >= threshold)]
        corrected = confident[confident["source"] == "человек"]
        sp = spending(wops)
        other = sp.loc[sp["category"] == "Прочее", "spent"].sum()
        # время человека: скачивание + от загрузки до последнего ответа на вопросы этой загрузки (не больше часа)
        minutes = DOWNLOAD_MINUTES
        for _, r in wr.iterrows():
            last = wq.loc[wq["run_id"] == r["run_id"], "answered"].max()
            if pd.notna(last):
                minutes += min((last - r["ts"]).total_seconds() / 60, SESSION_CAP_MIN)
        rows.append({
            "week": week,
            "operations": len(wops),
            "human_minutes": round(minutes, 1),
            "auto_share": _pct(auto, len(categorised)),
            "questions": len(wq),
            "answered": int(wq["answered"].notna().sum()),
            "ai_precision": _pct(len(confident) - len(corrected), len(confident)),
            "other_share": _pct(other, sp["spent"].sum()),
            "reconciled": _pct(wr["reconciled"].sum(), len(wr)),
            "failed_runs": _pct(wr["has_error"].sum(), len(wr)),
            "llm_fallback": _pct(wr["llm_fallback"].sum(), len(wr)),
            "run_sec": round(wr["duration_s"].max(), 1),
            "tokens": int(wr["tokens"].sum()),
        })
    return pd.DataFrame(rows)


def regularity(runs: pd.DataFrame) -> float | None:
    """Доля календарных недель (от первой загрузки до последней), в которые была успешная загрузка."""
    ok = runs[~runs["file_error"]]
    if ok.empty:
        return None
    weeks = pd.period_range(ok["ts"].min(), ok["ts"].max(), freq="W-SUN")
    return _pct(ok["ts"].dt.to_period("W-SUN").nunique(), len(weeks))


def limits_kept(ops: pd.DataFrame, limits: pd.DataFrame, month: str) -> float | None:
    if limits.empty:
        return None
    sp = spending(prepare(ops).query("month == @month")).groupby("category")["spent"].sum()
    lim = limits[pd.to_numeric(limits["monthly_limit"], errors="coerce") > 0]
    if lim.empty:
        return None
    kept = sum(sp.get(r["category"], 0) <= float(r["monthly_limit"]) for _, r in lim.iterrows())
    return _pct(kept, len(lim))


def monthly_plan(ops: pd.DataFrame, limits: pd.DataFrame) -> pd.DataFrame:
    """Факт против лимита по категориям за каждый месяц — для графика «план–факт»."""
    sp = spending(prepare(ops))
    if sp.empty or limits.empty:
        return pd.DataFrame()
    fact = sp.groupby(["month", "category"])["spent"].sum().reset_index()
    lim = limits[["category", "monthly_limit"]].assign(monthly_limit=lambda d: pd.to_numeric(d["monthly_limit"]))
    return fact.merge(lim, on="category", how="inner")


def summary(ops, questions, uploads, journal, limits, threshold: float = 0.75, last_weeks: int = 4) -> dict:
    """Текущие значения: среднее за последние недели (бизнес) и за всё время (надёжность)."""
    w = weekly(ops, questions, uploads, journal, threshold)
    runs = ingest_runs(uploads, journal)
    out: dict[str, float | None] = {}
    if not w.empty:
        recent = w.tail(last_weeks)
        for key in ["human_minutes", "auto_share", "questions", "ai_precision", "other_share", "reconciled"]:
            out[key] = round(recent[key].dropna().mean(), 1) if recent[key].notna().any() else None
    if not runs.empty:
        out["regularity"] = regularity(runs)
        out["failed_runs"] = _pct(runs["has_error"].sum(), len(runs))
        out["llm_fallback"] = _pct(runs["llm_fallback"].sum(), len(runs))
        out["p95_run_sec"] = round(runs["duration_s"].quantile(0.95), 1)
    months = sorted(prepare(ops)["month"].dropna().unique())
    full = [m for m in months if not runs.empty and m < runs["ts"].max().strftime("%Y-%m")]
    out["limits_kept"] = limits_kept(ops, limits, full[-1]) if full else None
    return out


def errors_by_stage(journal: pd.DataFrame) -> pd.DataFrame:
    j = journal[journal["status"].isin(["error", "warning"])]
    return (j.groupby(["stage", "status"]).size().rename("count").reset_index()
            .sort_values("count", ascending=False))


def kpi_table(values: dict) -> pd.DataFrame:
    rows = []
    for m in BUSINESS + RELIABILITY:
        v = values.get(m.key)
        rows.append({"Метрика": m.name, "Значение": v, "Ед.": m.unit,
                     "Цель": f"{'≥' if m.higher_is_better else '≤'} {m.target:g}", "AS-IS": m.baseline,
                     "Статус": {True: "✅ в цели", False: "⚠️ вне цели", None: "нет данных"}[m.ok(v)]})
    return pd.DataFrame(rows)


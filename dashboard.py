"""Дашборд мониторинга ИИ-агента бюджета (ДЗ 3).

Запуск: streamlit run dashboard.py
Источник данных — та же база, что у агента (data/budget.sqlite), или синтетическая история demo/demo.sqlite.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from budget_agent import metrics
from budget_agent.storage import LocalStorage

ROOT = Path(__file__).resolve().parent
SOURCES = {"Демо-история": ROOT / "demo" / "demo.sqlite", "Мои данные": ROOT / "data" / "budget.sqlite"}
TABLES = ["Операции", "Вопросы", "Загрузки", "Журнал", "Лимиты"]

st.set_page_config(page_title="Мониторинг ИИ-агента бюджета", page_icon=":material/monitoring:", layout="wide")


# ---------------------------------------------------------------- стиль графиков как в веб-интерфейсе
MUTED, FAINT, GRID = "#8b90a3", "#5b6072", "rgba(255,255,255,0.06)"


def styled(opt: dict) -> dict:
    """Тёмное оформление ECharts: прозрачный фон, приглушённые оси, скруглённые столбцы, линии с градиентной заливкой."""
    axis = {"axisLine": {"lineStyle": {"color": GRID}}, "axisTick": {"show": False},
            "axisLabel": {"color": MUTED}, "splitLine": {"lineStyle": {"color": GRID}},
            "nameTextStyle": {"color": FAINT}}
    for key in ("xAxis", "yAxis"):
        if key in opt:
            opt[key] = {**axis, **opt[key], "axisLabel": {**axis["axisLabel"], **opt[key].get("axisLabel", {})}}
    opt.setdefault("backgroundColor", "transparent")
    opt.setdefault("textStyle", {"fontFamily": "Inter, sans-serif", "color": MUTED})
    if "tooltip" in opt:
        opt["tooltip"] = {"backgroundColor": "#161821", "borderColor": "#2a2d3a", "textStyle": {"color": "#eef0f6"}, **opt["tooltip"]}
    if "legend" in opt:
        opt["legend"] = {"textStyle": {"color": MUTED}, "icon": "roundRect", "itemWidth": 10, "itemHeight": 10, **opt["legend"]}
    for s in opt.get("series", []):
        if s.get("type") == "bar":
            s.setdefault("barMaxWidth", 26)
            s.setdefault("itemStyle", {}).setdefault("borderRadius", [6, 6, 0, 0] if "stack" not in s else 3)
        if s.get("type") == "line":
            s.setdefault("smooth", True); s.setdefault("symbol", "circle"); s.setdefault("symbolSize", 6)
            s.setdefault("lineStyle", {"width": 2.5})
            s.setdefault("areaStyle", {"color": {"type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1, "colorStops": [
                {"offset": 0, "color": "rgba(129,140,248,0.35)"}, {"offset": 1, "color": "rgba(129,140,248,0)"}]}})
        if "markLine" in s:
            s["markLine"].setdefault("lineStyle", {"color": "#fbbf24", "type": "dashed", "width": 1.5})
            s["markLine"].setdefault("label", {}).update({"color": "#fbbf24"})
    return opt


@st.cache_data(ttl="1m", show_spinner="Читаю журнал агента…")
def load(path: str) -> dict[str, pd.DataFrame]:
    storage = LocalStorage(Path(path))
    return {t: storage.load(t) for t in TABLES}


def fmt(v, unit: str) -> str:
    if v is None or pd.isna(v):
        return "—"
    return f"{v:g} {unit}" if unit != "%" else f"{v:g}%"


def target_chart(df: pd.DataFrame, col: str, m: metrics.Metric, kind: str = "line", height: int = 260) -> None:
    """Недельный ряд метрики с пунктирной линией цели."""
    data = df[["week_label", col]].rename(columns={col: m.name})
    st.echarts_chart(styled({
            "tooltip": {"trigger": "axis"},
            "dataset": {"source": data},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value", "name": m.unit},
            "grid": {"left": 48, "right": 70, "top": 30, "bottom": 30},
            "series": [{
                "type": kind, "name": m.name, "encode": {"x": "week_label", "y": m.name},
                "markLine": {"symbol": "none", "data": [{"yAxis": m.target, "name": "цель"}],
                             "label": {"formatter": f"цель {'≥' if m.higher_is_better else '≤'} {m.target:g}"}},
            }],
        }),
        height=height,
        alt=f"{m.name} по неделям, цель {'не ниже' if m.higher_is_better else 'не выше'} {m.target:g} {m.unit}",
    )


# ---------------------------------------------------------------- заголовок и источник
with st.container(horizontal=True, vertical_alignment="center"):
    st.title("Мониторинг ИИ-агента бюджета", anchor=False)
    available = [k for k, p in SOURCES.items() if p.exists()]
    if not available:
        st.error("Нет данных: запустите агента или scripts/build_demo_history.py", title="Нет базы")
        st.stop()
    source = st.segmented_control("Источник данных", available, default=available[0], required=True,
                                  key="source", label_visibility="collapsed")

T = load(str(SOURCES[source]))
weekly = metrics.weekly(T["Операции"], T["Вопросы"], T["Загрузки"], T["Журнал"])
if weekly.empty:
    st.info("Загрузок пока нет — метрики появятся после первой обработанной выписки.")
    st.stop()
weekly["week_label"] = weekly["week"].dt.strftime("%d.%m")
values = metrics.summary(*T.values())
runs = metrics.ingest_runs(T["Загрузки"], T["Журнал"])

period_start, last_run = runs["ts"].min(), runs["ts"].max()
recent_weeks = weekly["week"].tail(4)
st.caption(
    f"{'Синтетические данные: конвейер работал по-настоящему, модель и человек симулированы. ' if source == 'Демо-история' else ''}"
    f"**Период:** {period_start:%d.%m.%Y} – {last_run:%d.%m.%Y} · **данные на** {last_run:%d.%m.%Y %H:%M} (последняя загрузка) · "
    f"загрузок: {len(runs)}, недель: {len(weekly)}, операций: {int(weekly['operations'].sum())}. "
    f"Бизнес-метрики — среднее за последние 4 недели ({recent_weeks.min():%d.%m} – {(recent_weeks.max() + pd.Timedelta(days=6)):%d.%m}), "
    "надёжность — за весь период. Определения — в docs/metrics.md."
)

# ---------------------------------------------------------------- где нужно внимание человека
attention: list[tuple[str, str]] = []
for m in metrics.BUSINESS + metrics.RELIABILITY:
    if m.ok(v := values.get(m.key)) is False:
        attention.append((":orange[:material/trending_down:]", f"**{m.name}**: {fmt(v, m.unit)} при цели "
                          f"{'≥' if m.higher_is_better else '≤'} {fmt(m.target, m.unit)}"))
open_q = T["Вопросы"][T["Вопросы"]["status"] == "open"]
if len(open_q):
    attention.append((":blue[:material/help:]", f"**Открытых вопросов агента: {len(open_q)}** — ответьте во вкладке «Вопросы» приложения"))
unrec = T["Загрузки"][~T["Загрузки"]["reconciliation"].isin(["сошлось"]) & ~T["Загрузки"]["reconciliation"].astype(str).str.startswith("ошибка")]
for _, u in unrec.tail(3).iterrows():
    attention.append((":orange[:material/balance:]", f"**Сверка не сошлась** · {u['file_name']} ({u['ts'][:10]}): {u['reconciliation']}"))
fails = runs[runs["has_error"]].sort_values("ts")
if len(fails):
    f = fails.iloc[-1]
    attention.append((":red[:material/error:]", f"**Последний сбой:** {f['ts']:%d.%m.%Y} · запуск `{f['run_id']}` · этап «{f['error_stage'] or 'разбор файла'}» — "
                      "причина в «Журнале сбоев» ниже"))
with st.container(border=True):
    st.markdown("**Где нужно внимание**" if attention else "**Где нужно внимание:** нигде — все метрики в цели, вопросов и расхождений нет")
    for icon, text in attention:
        st.markdown(f"{icon} {text}")

# ---------------------------------------------------------------- бизнес-метрики
st.subheader("Бизнес-метрики процесса", anchor=False)
spark = {"human_minutes": "human_minutes", "auto_share": "auto_share", "questions": "questions",
         "ai_precision": "ai_precision", "other_share": "other_share", "reconciled": "reconciled"}
with st.grid(4, gap="medium"):
    for m in metrics.BUSINESS:
        v = values.get(m.key)
        ok = m.ok(v)
        status = {True: "в цели", False: "вне цели", None: "нет данных"}[ok]
        delta = None if v is None or pd.isna(v) else round(v - m.target, 1)
        st.metric(
            f"{m.name}",
            fmt(v, m.unit),
            delta=delta,
            delta_color="normal" if m.higher_is_better else "inverse",
            delta_description=f"к цели {'≥' if m.higher_is_better else '≤'} {m.target:g} · {status}",
            help=f"{m.why}. AS-IS: {m.baseline}.",
            chart_data=weekly[spark[m.key]].fillna(0).tolist() if m.key in spark else None,
            chart_type="bar" if m.key in ("questions", "human_minutes") else "line",
            border=True,
            height="stretch",
        )

col1, col2 = st.columns(2)
with col1:
    with st.container(border=True):
        st.markdown("**Время человека на недельный цикл**")
        st.caption("Скачать выписку (≈2 мин) + ответы на вопросы агента. В AS-IS было 60–90 минут.")
        target_chart(weekly, "human_minutes", metrics.ALL["human_minutes"], "bar")
with col2:
    with st.container(border=True):
        st.markdown("**Вопросов человеку за загрузку**")
        st.caption("Падает по мере того, как ответы превращаются в правила памяти.")
        target_chart(weekly, "questions", metrics.ALL["questions"], "bar")

col3, col4 = st.columns(2)
with col3:
    with st.container(border=True):
        st.markdown("**Доля операций без участия человека**")
        st.caption("Правила, категории Сбера, память и уверенные решения ИИ.")
        target_chart(weekly, "auto_share", metrics.ALL["auto_share"])
with col4:
    with st.container(border=True):
        st.markdown("**Точность уверенных решений ИИ**")
        st.caption("Доля решений с уверенностью ≥ 0,75, которые человек не исправил. Пусто — ИИ в эту неделю не работал.")
        target_chart(weekly, "ai_precision", metrics.ALL["ai_precision"])

plan = metrics.monthly_plan(T["Операции"], T["Лимиты"])
with st.container(border=True):
    st.markdown("**План–факт по категориям**")
    if plan.empty:
        st.caption("Лимиты ещё не утверждены.")
    else:
        months = sorted(plan["month"].unique(), reverse=True)
        month = st.segmented_control("Месяц", months, default=months[min(1, len(months) - 1)], required=True,
                                     key="plan_month")
        pm = (plan[plan["month"] == month].rename(columns={"category": "Категория", "spent": "Факт",
                                                            "monthly_limit": "Лимит"})
              .sort_values("Факт", ascending=False)[["Категория", "Факт", "Лимит"]])
        over = pm[pm["Факт"] > pm["Лимит"]]["Категория"].tolist()
        st.caption(f"Превышены: {', '.join(over)}." if over else "Все категории в пределах лимита.")
        st.echarts_chart(styled({
                "legend": {},
                "tooltip": {"trigger": "axis", "valueFormatter": "%,d ₽"},
                "dataset": {"source": pm},
                "xAxis": {"type": "category", "axisLabel": {"interval": 0, "rotate": 25}},
                "yAxis": {"type": "value", "name": "₽"},
                "series": [{"type": "bar", "encode": {"x": "Категория", "y": "Факт"}},
                           {"type": "bar", "encode": {"x": "Категория", "y": "Лимит"}, "itemStyle": {"color": "#3a3d4d"}}],
            }),
            height=320,
            alt=f"Траты против лимитов за {month}" + (f", превышены {', '.join(over)}" if over else ", все в пределах"),
        )

# ---------------------------------------------------------------- надёжность агента
st.subheader("Надёжность агента", anchor=False)
with st.container(horizontal=True):
    for m in metrics.RELIABILITY:
        v = values.get(m.key)
        st.metric(m.name, fmt(v, m.unit), delta=None if v is None else round(v - m.target, 1),
                  delta_color="inverse", delta_description=f"к цели ≤ {m.target:g} · "
                  + {True: "в цели", False: "вне цели", None: "нет данных"}[m.ok(v)],
                  help=m.why, border=True)

col5, col6 = st.columns(2)
with col5:
    with st.container(border=True):
        st.markdown("**Запуски по неделям: успешные и с ошибкой**")
        st.caption("Заштрихованы запуски, где хотя бы один этап завершился ошибкой. Цель — не более 5 % таких запусков.")
        rw = runs.sort_values("week").assign(week_label=runs["week"].dt.strftime("%d.%m"),
                         status=runs["has_error"].map({True: "С ошибкой", False: "Успешно"}))
        order = list(dict.fromkeys(rw["week_label"]))
        pivot = (rw.pivot_table(index="week_label", columns="status", values="run_id", aggfunc="count", fill_value=0)
                 .reindex(index=order, columns=["Успешно", "С ошибкой"], fill_value=0).reset_index())
        st.echarts_chart(styled({
                "legend": {},
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": pivot},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "minInterval": 1, "name": "запусков"},
                "series": [{"type": "bar", "stack": "runs", "encode": {"x": "week_label", "y": "Успешно"}, "itemStyle": {"color": "#818cf8"}},
                           {"type": "bar", "stack": "runs", "encode": {"x": "week_label", "y": "С ошибкой"},
                            "itemStyle": {"color": "#fb7185", "decal": {"symbol": "rect", "dashArrayX": [1, 0], "dashArrayY": [2, 4], "rotation": 0.8}}}],
            }),
            height=260,
            alt=f"Запуски по неделям: {int(runs['has_error'].sum())} из {len(runs)} с ошибкой",
        )
with col6:
    with st.container(border=True):
        st.markdown("**На каком этапе случаются сбои**")
        st.caption("Ошибки и предупреждения журнала по этапам конвейера.")
        stages = metrics.errors_by_stage(T["Журнал"])
        if stages.empty:
            st.success("Сбоев не было.")
        else:
            sp = (stages.pivot_table(index="stage", columns="status", values="count", fill_value=0)
                  .rename(columns={"error": "Ошибки", "warning": "Предупреждения"}).reset_index()
                  .rename(columns={"stage": "Этап"}))
            series = [{"type": "bar", "stack": "s", "name": c, "encode": {"x": "Этап", "y": c},
                       "itemStyle": {"color": "#fb7185" if c == "Ошибки" else "#fbbf24"}} for c in sp.columns[1:]]
            st.echarts_chart(styled({"legend": {}, "tooltip": {"trigger": "axis"}, "dataset": {"source": sp},
                 "xAxis": {"type": "category"}, "yAxis": {"type": "value", "minInterval": 1, "name": "записей"},
                 "series": series}),
                height=260,
                alt="Сбои по этапам: " + ", ".join(f"{r['stage']} — {r['count']}" for _, r in stages.iterrows()),
            )

with st.container(border=True):
    st.markdown("**Журнал сбоев**")
    st.caption("Каждая запись — этап конвейера, завершившийся ошибкой или предупреждением, с текстом причины.")
    log = T["Журнал"]
    bad = log[log["status"].isin(["error", "warning"])].sort_values("ts", ascending=False)
    st.dataframe(
        bad[["ts", "run_id", "stage", "status", "message", "duration_ms"]],
        hide_index=True,
        column_config={"ts": "Время", "run_id": "Запуск", "stage": "Этап", "status": "Статус",
                       "message": st.column_config.TextColumn("Причина", width="large"),
                       "duration_ms": st.column_config.NumberColumn("Длительность, мс", format="%d")},
        alt=f"Журнал сбоев агента: {len(bad)} записей",
    )
    with st.expander("Все запуски конвейера"):
        st.dataframe(
            runs[["ts", "run_id", "reconciled", "has_error", "llm_fallback", "error_stage", "duration_s", "tokens"]],
            hide_index=True,
            column_config={"ts": "Время", "run_id": "Запуск", "reconciled": "Сверка сошлась",
                           "has_error": "Ошибка", "llm_fallback": "Без ИИ", "error_stage": "Этап сбоя",
                           "duration_s": st.column_config.NumberColumn("Длительность, с", format="%.1f"),
                           "tokens": "Токены"},
            alt="Все запуски конвейера с результатом сверки и этапом сбоя",
        )

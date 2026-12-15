"""Streamlit-интерфейс ИИ-агента личного бюджета.

Запуск: streamlit run app.py
"""
from __future__ import annotations

import json
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from budget_agent.advisor import ChatAgent, monthly_report, risk_alerts
from budget_agent.analytics import limits_status, month_summary, prepare, propose_limits
from budget_agent.config import load_settings
from budget_agent.journal import Journal
from budget_agent.llm import LLMError
from budget_agent.models import CATEGORIES, INCOME_CATEGORIES, OP_TYPES
from budget_agent.pipeline import BudgetAgent
from budget_agent.storage import make_storage

st.set_page_config(page_title="ИИ-агент бюджета", page_icon="💸", layout="wide")


@st.cache_resource
def get_agent() -> BudgetAgent:
    settings = load_settings()
    return BudgetAgent(make_storage(settings), settings)


def rub(x: float) -> str:
    return f"{x:,.0f} ₽".replace(",", " ")


try:
    agent = get_agent()
except Exception as exc:
    st.error(f"Не удалось подключиться к хранилищу: {exc}")
    st.stop()
storage, settings = agent.storage, agent.settings

with st.sidebar:
    st.header("💸 ИИ-агент бюджета")
    st.caption(f"Хранилище: {storage.name}")
    if getattr(storage, "url", None):
        st.markdown(f"[Открыть Google Таблицу]({storage.url})")
    st.caption(f"Модель: {settings.deepseek_model}" if settings.llm_enabled else "⚠️ Ключ DeepSeek не найден")
    questions = storage.load("Вопросы")
    open_count = int((questions["status"] == "open").sum())
    st.metric("Вопросов от агента", open_count)

tab_upload, tab_questions, tab_ops, tab_limits, tab_report, tab_chat, tab_log = st.tabs(
    ["📥 Загрузка", f"❓ Вопросы ({open_count})", "📒 Операции", "🎯 Лимиты", "📊 Итоги месяца", "💬 Спросить агента", "🛠 Журнал"])

# ---------------------------------------------------------------- Загрузка
with tab_upload:
    st.subheader("Загрузка выписок")
    st.write("Скачайте в СберБанк Онлайн выписку по карте: «Выписки и справки» → «Выписка по счёту дебетовой карты» (PDF) "
             "и перетащите её сюда. Агент разберёт операции, сверит их с итогами и остатками выписки, уберёт дубли "
             "и переводы самому себе, возьмёт категории Сбера там, где они однозначны, остальное разнесёт ИИ, "
             "а непонятное спросит.")
    files = st.file_uploader("Выписка Сбербанка (PDF)", type=["pdf"], accept_multiple_files=True)
    default_since = date(datetime.now().year, datetime.now().month, 1).replace(day=1)
    default_since = (pd.Timestamp(default_since) - pd.DateOffset(months=2)).date()
    since = st.date_input("Учитывать операции начиная с", value=default_since)
    if st.button("Загрузить и обработать", type="primary", disabled=not files):
        with st.spinner("Агент разбирает выписки…"):
            report = agent.ingest([(f.name, f.getvalue()) for f in files], datetime.combine(since, datetime.min.time()))
        for fr in report.files:
            if fr.error:
                st.error(f"**{fr.file_name}**: {fr.error}")
                continue
            icon = "✅" if fr.reconciliation == "сошлось" else "⚠️"
            st.write(f"{icon} **{fr.bank}** · {fr.file_name}: операций в файле {fr.ops_in_file}, новых {fr.ops_new}. "
                     f"Сверка с итогами выписки: **{fr.reconciliation}**")
            for d in fr.details:
                st.caption(d)
            if fr.explanation:
                st.session_state.setdefault("discrepancies", []).append((report.run_id, fr.file_name, fr.explanation))
        if report.llm_error:
            st.warning(f"ИИ недоступен ({report.llm_error}). Новые продавцы отправлены вам вопросами.")
        c = st.columns(6)
        c[0].metric("Правила", report.auto_rules, help="Зарплата, кэшбэк, переводы людям и себе — по описанию")
        c[1].metric("Категория Сбера", report.by_bank, help="Однозначные категории банка: «Супермаркеты», «Транспорт»…")
        c[2].metric("Переводы себе", report.transfers)
        c[3].metric("Из памяти", report.from_memory)
        c[4].metric("Разнёс ИИ", report.by_ai)
        c[5].metric("Вопросов вам", report.questions)
        if report.questions:
            st.info("Откройте вкладку «Вопросы», чтобы ответить агенту.")
    # Шаг TO-BE «Автосверка»: агент нашёл причину расхождения — решение за человеком
    for i, (run_id, file_name, e) in enumerate(list(st.session_state.get("discrepancies", []))):
        with st.container(border=True):
            st.markdown(f"**⚠️ Сверка не сошлась · {file_name}** "
                        f"({'причину нашёл ИИ' if e['source'] == 'ИИ' else 'по разрывам остатков'})")
            st.write(e["cause"])
            st.caption(f"Где искать: {e['where']}. Что сделать: {e['action']}")
            c1, c2 = st.columns(2)
            for col, decision, label in ((c1, "reupload", "Загружу заново"), (c2, "accept", "Принять как есть")):
                if col.button(label, key=f"rec_{decision}_{run_id}_{file_name}", use_container_width=True):
                    agent.confirm_reconciliation(run_id, file_name, decision)
                    st.session_state["discrepancies"].pop(i)
                    st.toast("Решение записано в журнал")
                    st.rerun()
    uploads = storage.load("Загрузки")
    if not uploads.empty:
        st.caption("История загрузок")
        st.dataframe(uploads.sort_values("ts", ascending=False).head(10), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- Вопросы
with tab_questions:
    st.subheader("Вопросы агента")
    st.caption("Агент спрашивает, только когда не уверен. Каждый ответ сохраняется как правило — в следующий раз вопроса не будет.")
    q_open = questions[questions["status"] == "open"]
    if q_open.empty:
        st.success("Вопросов нет — все операции разнесены.")
    for _, q in q_open.iterrows():
        with st.container(border=True):
            st.markdown(f"**{q['merchant']}** · операций: {int(q['tx_count'] or 0)}")
            st.caption(q["sample"])
            options = json.loads(q["options"] or "[]")
            cols = st.columns(len(options) + 1)
            for i, opt in enumerate(options):
                if cols[i].button(opt, key=f"{q['id']}_{i}"):
                    n = agent.answer_question(q["id"], opt)
                    st.toast(f"Сохранено: {q['merchant']} → {opt} ({n} операций)")
                    st.rerun()
            with cols[-1].popover("Другая категория"):
                other = st.selectbox("Категория", list(CATEGORIES) + INCOME_CATEGORIES + ["Перевод себе"], key=f"sel_{q['id']}")
                if st.button("Сохранить", key=f"save_{q['id']}"):
                    agent.answer_question(q["id"], other)
                    st.rerun()

# ---------------------------------------------------------------- Операции
with tab_ops:
    ops = prepare(storage.load("Операции"))
    st.subheader("Операции")
    if ops.empty:
        st.info("Пока нет операций — загрузите выписки.")
    else:
        months = sorted(ops["month"].dropna().unique(), reverse=True)
        c1, c2, c3 = st.columns(3)
        month = c1.selectbox("Месяц", months)
        types = c2.multiselect("Тип", OP_TYPES, default=["Расход", "Возврат"])
        src = c3.multiselect("Источник категории", sorted(ops["source"].unique()))
        view = ops[(ops["month"] == month) & ops["op_type"].isin(types)]
        if src:
            view = view[view["source"].isin(src)]
        st.dataframe(view.sort_values("dt", ascending=False)[
            ["date", "bank", "amount", "merchant", "op_type", "category", "source", "confidence", "description"]],
            hide_index=True, use_container_width=True)
        with st.expander("Исправить категорию"):
            labels = {r["id"]: f"{r['date']} · {r['merchant']} · {r['amount']:,.2f} ₽ · {r['category']}"
                      for _, r in view.sort_values("dt", ascending=False).iterrows()}
            pick = st.selectbox("Операция", list(labels), format_func=labels.get)
            new_type = st.selectbox("Тип", OP_TYPES)
            new_cat = st.selectbox("Категория", list(CATEGORIES) + INCOME_CATEGORIES + [""])
            for_all = st.checkbox("Применить ко всем операциям этого продавца и запомнить", value=True)
            if st.button("Исправить"):
                n = agent.correct(pick, new_cat, new_type, for_all)
                st.success(f"Исправлено операций: {n}")
                st.rerun()

# ---------------------------------------------------------------- Лимиты
with tab_limits:
    st.subheader("Лимиты на месяц")
    ops = prepare(storage.load("Операции"))
    limits = storage.load("Лимиты")
    if limits.empty and not ops.empty:
        st.info("Лимитов пока нет. Агент может предложить их по медиане трат за последние месяцы.")
        if st.button("Предложить лимиты"):
            proposal = propose_limits(ops)
            storage.replace("Лимиты", pd.DataFrame(
                [{"category": k, "monthly_limit": v, "updated_at": f"{datetime.now():%Y-%m-%d}"} for k, v in proposal.items()]))
            st.rerun()
    edited = st.data_editor(limits[["category", "monthly_limit"]], num_rows="dynamic", hide_index=True,
                            column_config={"category": st.column_config.SelectboxColumn("Категория", options=list(CATEGORIES)),
                                           "monthly_limit": st.column_config.NumberColumn("Лимит, ₽", step=500)})
    if st.button("Сохранить лимиты"):
        storage.replace("Лимиты", edited.assign(updated_at=f"{datetime.now():%Y-%m-%d}"))
        st.success("Лимиты сохранены")
    status = limits_status(ops, limits, alert=settings.alert_threshold) if not ops.empty else pd.DataFrame()
    if not status.empty:
        st.dataframe(status.style.format({"Лимит": rub, "Потрачено": rub, "Прогноз": rub, "Можно в день": rub,
                                          "Использовано": "{:.0%}"}),
                     hide_index=True, use_container_width=True)
        fig = px.bar(status, x="Категория", y=["Потрачено", "Лимит"], barmode="group", title="Текущий месяц: траты и лимиты")
        st.plotly_chart(fig, use_container_width=True)
        if (status["Статус"] != "в норме").any() and settings.llm_enabled and st.button("Получить совет агента"):
            try:
                for alert in risk_alerts(agent.llm, ops, status, (j := Journal(storage))):
                    st.warning(alert)
                j.flush()
            except LLMError as exc:
                st.error(str(exc))

# ---------------------------------------------------------------- Итоги месяца
with tab_report:
    st.subheader("Итоги месяца")
    ops = prepare(storage.load("Операции"))
    if ops.empty:
        st.info("Нет данных.")
    else:
        month = st.selectbox("Месяц отчёта", sorted(ops["month"].dropna().unique(), reverse=True), key="rep_month")
        s = month_summary(ops, month)
        c = st.columns(4)
        c[0].metric("Доходы", rub(s["income"]))
        c[1].metric("Расходы", rub(s["spent"]))
        c[2].metric("Норма сбережений", f"{s['savings_rate']:.0%}" if s["savings_rate"] is not None else "—")
        c[3].metric("Операций", s["operations"])
        if s["by_category"]:
            fig = px.pie(names=list(s["by_category"]), values=list(s["by_category"].values()), hole=0.45, title="Расходы по категориям")
            st.plotly_chart(fig, use_container_width=True)
        if settings.llm_enabled and st.button("Подготовить отчёт агента", type="primary"):
            try:
                j = Journal(storage)
                st.session_state["report"] = monthly_report(agent.llm, ops, month, j)
                j.flush()
            except LLMError as exc:
                st.error(str(exc))
        rep = st.session_state.get("report")
        if rep:
            st.markdown(f"**Итог.** {rep.get('summary', '')}")
            for ins in rep.get("insights", []):
                st.markdown(f"- {ins}")
            st.markdown("**Проект лимитов на следующий месяц**")
            st.caption(rep.get("limits_comment", ""))
            proj = pd.DataFrame([{"category": k, "monthly_limit": v} for k, v in rep.get("limits", {}).items()])
            proj = st.data_editor(proj, hide_index=True, key="proj_limits")
            if st.button("Утвердить лимиты"):
                storage.replace("Лимиты", proj.assign(updated_at=f"{datetime.now():%Y-%m-%d}"))
                Journal(storage).log("Утверждение лимитов", "ok", f"Утверждено категорий: {len(proj)}")
                st.success("Лимиты утверждены и сохранены")

# ---------------------------------------------------------------- Чат
with tab_chat:
    st.subheader("Спросить агента")
    st.caption("Например: «Сколько я потратил на кафе в ноябре?», «Какие подписки у меня списываются?», «Почему в этом месяце расходы выше?»")
    hist = st.session_state.setdefault("chat", [])
    for m in hist:
        st.chat_message(m["role"]).write(m["content"])
    if prompt := st.chat_input("Вопрос о бюджете"):
        st.chat_message("user").write(prompt)
        if not settings.llm_enabled:
            st.error("Нужен ключ DeepSeek")
        else:
            with st.spinner("Агент считает…"):
                try:
                    answer, tools = ChatAgent(agent.llm, storage).answer(hist[-6:], prompt)
                except LLMError as exc:
                    answer, tools = f"Ошибка: {exc}", []
            st.chat_message("assistant").write(answer)
            if tools:
                st.caption("Инструменты: " + ", ".join(tools))
            hist += [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]

# ---------------------------------------------------------------- Журнал
with tab_log:
    st.subheader("Журнал работы агента")
    log = storage.load("Журнал")
    if log.empty:
        st.info("Журнал пуст.")
    else:
        c = st.columns(3)
        c[0].metric("Запусков этапов", len(log))
        c[1].metric("Ошибок", int((log["status"] == "error").sum()))
        c[2].metric("Токенов DeepSeek", int(log["tokens"].fillna(0).sum()))
        only_bad = st.checkbox("Только ошибки и предупреждения")
        view = log[log["status"] != "ok"] if only_bad else log
        st.dataframe(view.sort_values("ts", ascending=False), hide_index=True, use_container_width=True)

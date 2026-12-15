"""Конвейер TO-BE: выписка Сбера → сверка → отсев дублей → правила → память → категории банка → ИИ → вопросы человеку."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from . import clock
from .categorizer import categorize_groups, suggest_options
from .config import Settings
from .journal import WARN, Journal
from .llm import DeepSeek, LLMError
from .models import EXPENSE, INCOME, OWN_TRANSFER, REFUND
from .parsers import parse_statement
from .reconcile import explain_by_rules, explain_discrepancy, reconcile
from .rules import (AMBIGUOUS_TRANSFER, apply_bank_category, apply_explicit, link_refunds, lookup_rules, mask_pii,
                    normalize_merchant)
from .storage import Storage

NOW = lambda: clock.now().strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731


@dataclass
class FileReport:
    file_name: str
    bank: str = ""
    ops_in_file: int = 0
    ops_new: int = 0
    reconciliation: str = ""
    details: list[str] = field(default_factory=list)
    explanation: dict = field(default_factory=dict)  # причина расхождения и что сделать (если сверка не сошлась)
    error: str = ""


@dataclass
class RunReport:
    run_id: str
    files: list[FileReport] = field(default_factory=list)
    auto_rules: int = 0
    transfers: int = 0
    from_memory: int = 0
    by_bank: int = 0
    by_ai: int = 0
    questions: int = 0
    llm_error: str = ""
    tokens: int = 0


class BudgetAgent:
    def __init__(self, storage: Storage, settings: Settings):
        self.storage = storage
        self.settings = settings
        self._llm: DeepSeek | None = None

    @property
    def llm(self) -> DeepSeek:
        if self._llm is None:
            self._llm = DeepSeek(self.settings)
        return self._llm

    # ------------------------------------------------------------ загрузка
    def ingest(self, files: list[tuple[str, bytes]], since: datetime, listener=None) -> RunReport:
        journal = Journal(self.storage, listener=listener)
        report = RunReport(run_id=journal.run_id)
        existing = self.storage.load("Операции")
        known_ids = set(existing["id"])
        new_rows: list[dict] = []

        for name, data in files:
            fr = FileReport(file_name=name)
            report.files.append(fr)
            try:
                with journal.stage("Разбор выписки") as info:
                    st = parse_statement(data)
                    fr.bank, fr.ops_in_file = st.bank, len(st.transactions)
                    info["message"] = f"{name}: {st.bank}, {len(st.transactions)} операций"
                with journal.stage("Автосверка") as info:
                    rec = reconcile(st)
                    fr.reconciliation, fr.details = rec.label, rec.details
                    info["message"] = f"{st.bank}: {rec.label}. " + "; ".join(rec.details[:3])
                    if not rec.ok:
                        info["status"] = WARN
                if not rec.ok:
                    fr.explanation = self._explain(st, rec, journal, report)
                with journal.stage("Отсев дублей") as info:
                    fresh = [t for t in st.transactions if t.date >= since and t.id not in known_ids]
                    known_ids.update(t.id for t in fresh)
                    for t in fresh:
                        t.merchant = normalize_merchant(t.description)
                    new_rows += [t.to_row() | {"run_id": journal.run_id, "loaded_at": NOW()} for t in fresh]
                    fr.ops_new = len(fresh)
                    info["message"] = f"{st.bank}: новых {len(fresh)} с {since:%d.%m.%Y}"
            except Exception as exc:
                fr.error = str(exc)
            self.storage.append("Загрузки", [{
                "ts": NOW(), "run_id": journal.run_id, "bank": fr.bank, "file_name": name,
                "period": f"{st.period_start:%d.%m.%Y}–{st.period_end:%d.%m.%Y}" if not fr.error and st.period_start else "",
                "ops_in_file": fr.ops_in_file, "ops_new": fr.ops_new,
                "reconciliation": fr.error and f"ошибка: {fr.error}" or fr.reconciliation, "difference": 0 if fr.error else rec.difference,
                "explanation": fr.explanation.get("cause", "") and f'{fr.explanation["cause"]} → {fr.explanation["action"]}',
            }])

        if new_rows:
            all_ops = pd.concat([existing, pd.DataFrame(new_rows)], ignore_index=True)
            all_ops = self._process(all_ops, journal, report)
            with journal.stage("Сохранение") as info:
                self.storage.replace("Операции", all_ops)
                info["message"] = f"Всего операций: {len(all_ops)}"
        journal.flush()
        return report

    def _explain(self, st, rec, journal: Journal, report: RunReport) -> dict:
        """Шаг TO-BE «Расхождение → агент ищет причину → человек подтверждает». Без ИИ — объяснение по разрывам остатков."""
        with journal.stage("Поиск причины расхождения") as info:
            try:
                explanation, tokens = explain_discrepancy(self.llm, st, rec)
                report.tokens += tokens
                info["tokens"] = tokens
            except LLMError as exc:
                explanation = explain_by_rules(st, rec)
                info["status"] = WARN
                info["message"] = f"ИИ недоступен, объяснение по правилам ({exc}). "
            info["message"] += explanation["cause"]
        return explanation

    def confirm_reconciliation(self, run_id: str, file_name: str, decision: str) -> None:
        """Человек подтверждает решение по расхождению: принять загрузку как есть или загрузить выписку заново."""
        uploads = self.storage.load("Загрузки")
        mask = uploads["run_id"].eq(run_id) & uploads["file_name"].eq(file_name)
        if decision == "accept" and mask.any():
            uploads.loc[mask, "explanation"] = uploads.loc[mask, "explanation"].fillna("").astype(str) + " · принято человеком"
            self.storage.replace("Загрузки", uploads)
        journal = Journal(self.storage, run_id=run_id)
        journal.log("Подтверждение человеком", "ok",
                    f"{file_name}: " + ("принять расхождение как есть" if decision == "accept" else "загрузить выписку заново"))
        journal.flush()

    # ------------------------------------------------------------ обработка новых
    def _process(self, ops: pd.DataFrame, journal: Journal, report: RunReport) -> pd.DataFrame:
        ops = ops.copy().reset_index(drop=True)
        ops["amount"] = pd.to_numeric(ops["amount"])
        is_new = ops["status"].isin(["", "new"])

        with journal.stage("Явные правила") as info:
            for i in ops.index[is_new]:
                hit = apply_explicit(ops.at[i, "description"], ops.at[i, "amount"])
                if hit:
                    op_type, category, merchant = hit
                    ops.loc[i, ["op_type", "category", "source", "confidence", "status"]] = [op_type, category, "правило", 1.0, "done"]
                    if merchant:
                        ops.at[i, "merchant"] = merchant.upper()
                    report.auto_rules += 1
                    report.transfers += op_type == OWN_TRANSFER
            info["message"] = f"Распознано правилами по описанию: {report.auto_rules}, из них переводов между своими счетами: {report.transfers}"

        with journal.stage("Память правил") as info:
            memory = lookup_rules(self.storage.load("Правила"))
            pending = ops["status"].isin(["", "new", "question"]) & ops["merchant"].isin(memory.keys())
            for i in ops.index[pending]:
                op_type, category, _ = memory[ops.at[i, "merchant"]]
                ops.loc[i, ["op_type", "category", "source", "confidence", "status"]] = [op_type, category, "память", 1.0, "done"]
            report.from_memory = int(pending.sum())
            info["message"] = f"Категория из памяти: {report.from_memory}"

        with journal.stage("Категории банка") as info:
            pending = ops.index[ops["status"].isin(["", "new"])]
            for i in pending:
                hit = apply_bank_category(str(ops.at[i, "bank_category"] or ""), ops.at[i, "merchant"], ops.at[i, "amount"])
                if hit:
                    ops.loc[i, ["op_type", "category", "source", "confidence", "status"]] = [*hit, "банк", 1.0, "done"]
                    report.by_bank += 1
                    report.transfers += hit[0] == OWN_TRANSFER
            info["message"] = f"Категория взята у банка: {report.by_bank} из {len(pending)}"

        todo = ops[ops["status"].isin(["", "new"])]
        if not todo.empty:
            ops = self._ai_categorize(ops, todo, journal, report)

        with journal.stage("Связь возвратов") as info:
            links = link_refunds(ops)
            for rid, pid in links.items():
                i = ops.index[ops["id"] == rid][0]
                p = ops.index[ops["id"] == pid][0]
                ops.loc[i, ["link_id", "category", "status"]] = [pid, ops.at[p, "category"], "done"]
            info["message"] = f"Возвратов связано с покупками: {len(links)}"
        return ops

    def _ai_categorize(self, ops, todo, journal: Journal, report: RunReport) -> pd.DataFrame:
        groups = (todo.groupby("merchant")
                  .agg(samples=("description", lambda s: list(dict.fromkeys(mask_pii(x) for x in s))[:3]),
                                              sign=("amount", lambda s: 1 if s.mean() > 0 else -1),
                       count=("amount", "size"), avg_amount=("amount", "mean"),
                       bank_category=("bank_category", lambda s: s.fillna("").mode().iat[0] if len(s) else ""))
                  .reset_index())
        rules = self.storage.load("Правила")
        try:
            with journal.stage("ИИ-категоризация") as info:
                decisions, tokens = categorize_groups(self.llm, groups, rules)
                report.tokens += tokens
                info["tokens"] = tokens
                info["message"] = f"Продавцов: {len(groups)}, операций: {len(todo)}"
        except LLMError as exc:
            # Отказоустойчивость: без ИИ все новые продавцы уходят человеку вопросом
            report.llm_error = str(exc)
            decisions = pd.DataFrame({"merchant": groups["merchant"], "op_type": EXPENSE, "category": "Прочее",
                                      "merchant_name": groups["merchant"], "confidence": 0.0, "reason": "ИИ недоступен"})

        with journal.stage("Вопросы человеку") as info:
            questions = self.storage.load("Вопросы")
            open_q = set(questions.loc[questions["status"] == "open", "merchant"])
            new_q, new_rules = [], []
            for _, d in decisions.iterrows():
                mask = ops["merchant"].eq(d["merchant"]) & ops["status"].isin(["", "new"])
                ambiguous = ops.loc[mask, "description"].str.contains(AMBIGUOUS_TRANSFER).any()
                if ambiguous:  # перевод без пары в другом банке: себе или человеку — знает только владелец
                    d["confidence"] = min(float(d["confidence"]), 0.5)
                sure = d["confidence"] >= self.settings.confidence_threshold
                op_type = d["op_type"] if d["op_type"] in (EXPENSE, INCOME, OWN_TRANSFER, REFUND) else EXPENSE
                ops.loc[mask, ["op_type", "category", "source", "confidence", "status", "ai_category", "ai_confidence"]] = [
                    op_type, d["category"], "ИИ", d["confidence"], "done" if sure else "question",
                    d["category"] or op_type, d["confidence"]]
                if sure:
                    report.by_ai += int(mask.sum())
                    new_rules.append({"merchant": d["merchant"], "op_type": op_type, "category": d["category"],
                                      "source": "ИИ", "created_at": NOW(), "hits": int(mask.sum())})
                elif d["merchant"] not in open_q:
                    sample = ops.loc[mask].iloc[0]
                    new_q.append({
                        "id": hashlib.sha1(d["merchant"].encode()).hexdigest()[:10], "merchant": d["merchant"],
                        "tx_count": int(mask.sum()),
                        "sample": f'{sample["date"]} · {sample["bank"]} · {float(sample["amount"]):,.2f} ₽ · {sample["description"]}'
                                  + (f' · гипотеза ИИ: {d["reason"]}' if d["reason"] else ""),
                        "options": json.dumps(suggest_options(d["category"], d["op_type"], d["merchant"], rules, ambiguous,
                                                   bool((ops.loc[mask, "amount"] > 0).all())), ensure_ascii=False),
                        "status": "open", "answer": "", "created_at": NOW(), "answered_at": "",
                        "run_id": journal.run_id, "ai_guess": d["category"] or op_type,
                    })
            self.storage.append("Вопросы", new_q)
            self.storage.append("Правила", new_rules)
            report.questions = len(new_q)
            info["message"] = f"Уверенно: {report.by_ai} операций; вопросов человеку: {len(new_q)}"
        return ops

    # ------------------------------------------------------------ обратная связь человека
    def _save_rule(self, merchant: str, op_type: str, category: str, source: str) -> None:
        self.storage.append("Правила", [{"merchant": merchant, "op_type": op_type, "category": category,
                                         "source": source, "created_at": NOW(), "hits": 1}])

    def answer_question(self, question_id: str, answer: str) -> int:
        journal = Journal(self.storage)
        with journal.stage("Ответ человека") as info:
            questions = self.storage.load("Вопросы")
            q = questions[questions["id"] == question_id].iloc[0]
            op_type = OWN_TRANSFER if answer == "Перевод себе" else EXPENSE
            ops = self.storage.load("Операции")
            mask = ops["merchant"] == q["merchant"]
            if op_type == EXPENSE and (ops.loc[mask, "amount"] > 0).all():
                op_type = INCOME
            category = "" if op_type == OWN_TRANSFER else answer
            ops.loc[mask, ["op_type", "category", "source", "confidence", "status"]] = [op_type, category, "человек", 1.0, "done"]
            self.storage.replace("Операции", ops)
            questions.loc[questions["id"] == question_id, ["status", "answer", "answered_at"]] = ["answered", answer, NOW()]
            self.storage.replace("Вопросы", questions)
            self._save_rule(q["merchant"], op_type, category, "человек")
            info["message"] = f"{q['merchant']} → {answer} ({int(mask.sum())} операций), сохранено правило"
        journal.flush()
        return int(mask.sum())

    def correct(self, tx_id: str, category: str, op_type: str, apply_to_merchant: bool = True) -> int:
        journal = Journal(self.storage)
        with journal.stage("Исправление человеком") as info:
            ops = self.storage.load("Операции")
            merchant = ops.loc[ops["id"] == tx_id, "merchant"].iloc[0]
            mask = (ops["merchant"] == merchant) if apply_to_merchant else (ops["id"] == tx_id)
            ops.loc[mask, ["op_type", "category", "source", "confidence", "status"]] = [op_type, category, "человек", 1.0, "done"]
            self.storage.replace("Операции", ops)
            if apply_to_merchant:
                self._save_rule(merchant, op_type, category, "человек")
                questions = self.storage.load("Вопросы")  # открытый вопрос по продавцу закрыт исправлением
                open_q = (questions["merchant"] == merchant) & (questions["status"] == "open")
                if open_q.any():
                    questions.loc[open_q, ["status", "answer", "answered_at"]] = ["answered", category or op_type, NOW()]
                    self.storage.replace("Вопросы", questions)
            info["message"] = f"{merchant} → {category} ({int(mask.sum())} операций)"
        journal.flush()
        return int(mask.sum())

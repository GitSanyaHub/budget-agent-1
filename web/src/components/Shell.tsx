import clsx from "clsx";
import {
  BarChart3, Bot, ChevronLeft, ChevronRight, Command, Inbox, LayoutDashboard, ListChecks, Moon, ScrollText,
  Search, Sun, Target, Upload,
} from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import { monthLabel } from "../lib/format";
import { useStore, type Page } from "../lib/store";

export const NAV: { page: Page; label: string; icon: typeof Inbox; hint: string }[] = [
  { page: "overview", label: "Обзор", icon: LayoutDashboard, hint: "Месяц на одном экране" },
  { page: "upload", label: "Загрузка", icon: Upload, hint: "Выписка Сбербанка в PDF" },
  { page: "questions", label: "Вопросы", icon: Inbox, hint: "Разобрать то, в чём агент не уверен" },
  { page: "operations", label: "Операции", icon: ListChecks, hint: "Лента, поиск, правка категорий" },
  { page: "analytics", label: "Аналитика", icon: BarChart3, hint: "Куда текут деньги" },
  { page: "limits", label: "Лимиты", icon: Target, hint: "План на месяц и прогноз" },
  { page: "chat", label: "Спросить агента", icon: Bot, hint: "Вопросы о тратах словами" },
  { page: "journal", label: "Журнал", icon: ScrollText, hint: "Что и когда делал агент" },
];

export function Sidebar() {
  const { page, go, meta, dark, toggleTheme } = useStore();
  return (
    <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-line px-3 py-5 lg:flex">
      <div className="flex items-center gap-2.5 px-3 pb-6">
        <div className="relative flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-indigo-500 shadow-lg shadow-indigo-500/30">
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="white" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round"><path d="M4 16l5-5 4 3 7-8" /></svg>
        </div>
        <div>
          <div className="text-[15px] font-bold tracking-tight">Бюджет</div>
          <div className="text-[11.5px] text-muted">ИИ-агент · Сбербанк</div>
        </div>
      </div>
      <nav className="flex flex-col gap-0.5">
        {NAV.map(({ page: p, label, icon: Icon }) => {
          const active = p === page;
          const badge = p === "questions" ? meta?.open_questions : 0;
          return (
            <button key={p} onClick={() => go(p)}
              className={clsx("group relative flex h-10 items-center gap-3 rounded-xl px-3 text-[14px] font-medium transition-colors cursor-pointer",
                active ? "text-fg" : "text-muted hover:text-fg")}>
              {active && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-xl border border-line bg-panel shadow-card" transition={{ type: "spring", bounce: 0.15, duration: 0.45 }} />}
              <Icon size={18} className={clsx("relative", active && "text-accent")} strokeWidth={2} />
              <span className="relative flex-1 text-left">{label}</span>
              {!!badge && <span className="relative rounded-full bg-gradient-to-r from-rose-500 to-orange-400 px-1.5 text-[11px] font-bold text-white num">{badge}</span>}
            </button>
          );
        })}
      </nav>
      <div className="mt-auto space-y-3 px-1">
        <div className="rounded-2xl border border-line bg-panel-2 p-3 text-[12px] text-muted">
          <div className="flex items-center gap-2 font-medium text-fg">
            <span className="size-1.5 rounded-full bg-good pulse-dot" /> Агент на связи
          </div>
          <div className="mt-1.5 num">{meta ? `${meta.operations.toLocaleString("ru-RU")} операций · ${meta.storage}` : "…"}</div>
          <div className="num">{meta?.db}{meta && ` · ${meta.has_llm ? meta.model : "без ИИ"}`}</div>
        </div>
        <button onClick={toggleTheme} className="flex h-9 w-full items-center gap-2.5 rounded-xl px-3 text-[13px] text-muted hover:bg-panel-2 hover:text-fg cursor-pointer">
          {dark ? <Sun size={16} /> : <Moon size={16} />} {dark ? "Светлая тема" : "Тёмная тема"}
        </button>
      </div>
    </aside>
  );
}

export function Topbar({ title, subtitle, right }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode }) {
  const { setPalette } = useStore();
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 pb-6">
      <div>
        <motion.h1 key={String(title)} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="text-[28px] font-bold tracking-tight">{title}</motion.h1>
        {subtitle && <p className="mt-1 text-[14px] text-muted">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-2">
        {right}
        <button onClick={() => setPalette(true)}
          className="flex h-10 items-center gap-2 rounded-xl border border-line bg-panel px-3 text-[13px] text-muted shadow-card hover:text-fg cursor-pointer">
          <Search size={15} /> <span className="hidden sm:inline">Поиск</span>
          <kbd className="ml-2 inline-flex items-center gap-0.5"><Command size={10} />K</kbd>
        </button>
      </div>
    </header>
  );
}

export function MonthSwitcher() {
  const { month, setMonth, meta } = useStore();
  const ms = meta?.months ?? [];
  const i = ms.indexOf(month);
  return (
    <div className="flex h-10 items-center rounded-xl border border-line bg-panel shadow-card">
      <button disabled={i <= 0} onClick={() => setMonth(ms[i - 1])} className="flex h-full w-9 items-center justify-center text-muted hover:text-fg disabled:opacity-30 cursor-pointer"><ChevronLeft size={16} /></button>
      <span className="min-w-[124px] text-center text-[13.5px] font-semibold num">{month ? monthLabel(month) : "—"}</span>
      <button disabled={i < 0 || i >= ms.length - 1} onClick={() => setMonth(ms[i + 1])} className="flex h-full w-9 items-center justify-center text-muted hover:text-fg disabled:opacity-30 cursor-pointer"><ChevronRight size={16} /></button>
    </div>
  );
}

export function MobileNav() {
  const { page, go, meta } = useStore();
  return (
    <nav className="fixed inset-x-3 bottom-3 z-40 flex justify-around rounded-2xl border border-line bg-panel-solid/90 p-1.5 shadow-2xl backdrop-blur-xl lg:hidden">
      {NAV.slice(0, 6).map(({ page: p, icon: Icon, label }) => (
        <button key={p} onClick={() => go(p)} aria-label={label}
          className={clsx("relative flex size-11 items-center justify-center rounded-xl cursor-pointer", p === page ? "bg-panel-2 text-accent" : "text-muted")}>
          <Icon size={20} />
          {p === "questions" && !!meta?.open_questions && <span className="absolute right-1.5 top-1.5 size-2 rounded-full bg-rose-500" />}
        </button>
      ))}
    </nav>
  );
}

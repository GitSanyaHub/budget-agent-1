import { useVirtualizer } from "@tanstack/react-virtual";
import clsx from "clsx";
import { Building2, ChevronDown, Search, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { CategoryPicker } from "../components/CategoryPicker";
import { Topbar } from "../components/Shell";
import { Badge, Button, Card, CategoryIcon, Chip, Empty, MerchantAvatar, Segmented, Skeleton } from "../components/ui";
import { api, type Op } from "../lib/api";
import { catColor, SOURCE_COLOR, SOURCE_LABEL } from "../lib/colors";
import { dayLabel, monthLabel, rub, signed, timeOf } from "../lib/format";
import { useApi, useStore } from "../lib/store";
import { SourceTag } from "./Overview";

type Kind = "all" | "out" | "in" | "self";
type Row = { kind: "day"; day: string; total: number } | { kind: "op"; op: Op };

export function Operations() {
  const { params, meta, bump } = useStore();
  const { data, loading } = useApi<Op[]>("/api/operations");
  const [q, setQ] = useState(params.get("q") ?? "");
  const [month, setMonth] = useState(params.get("month") ?? "all");
  const [cats, setCats] = useState<string[]>(params.get("category") ? [params.get("category")!] : []);
  const [kind, setKind] = useState<Kind>("all");
  const [source, setSource] = useState("");
  const [catMenu, setCatMenu] = useState(false);
  const [open, setOpen] = useState<Op | null>(null);

  useEffect(() => {
    setQ(params.get("q") ?? "");
    if (params.get("category")) setCats([params.get("category")!]);
    if (params.get("month")) setMonth(params.get("month")!);
  }, [params]);

  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (data ?? []).filter((o) =>
      (month === "all" || o.month === month) &&
      (!cats.length || cats.includes(o.category)) &&
      (!source || o.source === source) &&
      (kind === "all" || (kind === "out" && (o.op_type === "Расход" || o.op_type === "Возврат")) ||
        (kind === "in" && (o.op_type === "Доход" || o.op_type === "Кэшбэк")) || (kind === "self" && o.op_type === "Перевод себе")) &&
      (!s || o.merchant.toLowerCase().includes(s) || o.description.toLowerCase().includes(s) || o.category.toLowerCase().includes(s)));
  }, [data, q, month, cats, kind, source]);

  const rows = useMemo(() => {
    const out: Row[] = [];
    let day = "";
    for (const op of filtered) {
      const d = op.date.slice(0, 10);
      if (d !== day) { out.push({ kind: "day", day: d, total: 0 }); day = d; }
      if (op.op_type === "Расход" || op.op_type === "Возврат") (out.findLast((r) => r.kind === "day") as { total: number }).total += op.amount;
      out.push({ kind: "op", op });
    }
    return out;
  }, [filtered]);

  const totals = useMemo(() => {
    let out = 0, inc = 0;
    for (const o of filtered) {
      if (o.op_type === "Расход" || o.op_type === "Возврат") out += o.amount;
      if (o.op_type === "Доход" || o.op_type === "Кэшбэк") inc += o.amount;
    }
    return { out: -out, inc };
  }, [filtered]);

  const presentCats = useMemo(() => {
    const m = new Map<string, number>();
    (data ?? []).forEach((o) => o.category && m.set(o.category, (m.get(o.category) ?? 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]).map(([c]) => c);
  }, [data]);

  const parent = useRef<HTMLDivElement>(null);
  const v = useVirtualizer({ count: rows.length, getScrollElement: () => parent.current, estimateSize: (i) => (rows[i].kind === "day" ? 40 : 64), overscan: 12 });

  const anyFilter = q || month !== "all" || cats.length || kind !== "all" || source;

  return (
    <>
      <Topbar title="Операции" subtitle={data ? `${filtered.length.toLocaleString("ru-RU")} из ${data.length.toLocaleString("ru-RU")}` : " "} />
      <Card className="mb-4 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex h-10 min-w-[240px] flex-1 items-center gap-2 rounded-xl border border-line bg-panel-2 px-3 focus-within:border-accent">
            <Search size={16} className="text-muted" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Продавец, описание или категория"
              className="flex-1 bg-transparent text-[14px] outline-none placeholder:text-faint" />
            {q && <button onClick={() => setQ("")} className="text-muted hover:text-fg cursor-pointer"><X size={15} /></button>}
          </div>
          <select value={month} onChange={(e) => setMonth(e.target.value)}
            className="h-10 cursor-pointer rounded-xl border border-line bg-panel-2 px-3 text-[13.5px] outline-none">
            <option value="all">Все месяцы</option>
            {[...(meta?.months ?? [])].reverse().map((m) => <option key={m} value={m}>{monthLabel(m)}</option>)}
          </select>
          <Segmented value={kind} onChange={setKind} options={[
            { value: "all", label: "Все" }, { value: "out", label: "Расходы" }, { value: "in", label: "Доходы" }, { value: "self", label: "Себе" }]} />
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <div className="relative">
            <Chip onClick={() => setCatMenu(!catMenu)} active={cats.length > 0}>
              Категории{cats.length ? ` · ${cats.length}` : ""} <ChevronDown size={13} />
            </Chip>
            <AnimatePresence>
              {catMenu && (
                <>
                  <div className="fixed inset-0 z-20" onClick={() => setCatMenu(false)} />
                  <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                    className="card absolute left-0 top-9 z-30 w-[300px] !bg-panel-solid p-2">
                    <div className="max-h-[320px] overflow-auto scroll-thin">
                      {presentCats.map((c) => (
                        <label key={c} className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-[13px] hover:bg-panel-2">
                          <input type="checkbox" checked={cats.includes(c)} onChange={() => setCats(cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c])} className="accent-[var(--accent)]" />
                          <span className="size-2 rounded-full" style={{ background: catColor(c) }} />{c}
                        </label>
                      ))}
                    </div>
                  </motion.div>
                </>
              )}
            </AnimatePresence>
          </div>
          {cats.map((c) => <Chip key={c} color={catColor(c)} onClick={() => setCats(cats.filter((x) => x !== c))}>{c} <X size={12} /></Chip>)}
          <span className="mx-1 h-4 w-px bg-line" />
          {Object.keys(SOURCE_LABEL).map((s) => (
            <Chip key={s} color={SOURCE_COLOR[s]} active={source === s} onClick={() => setSource(source === s ? "" : s)}>{SOURCE_LABEL[s]}</Chip>
          ))}
          {anyFilter && <button onClick={() => { setQ(""); setMonth("all"); setCats([]); setKind("all"); setSource(""); }} className="ml-1 text-[12.5px] text-muted hover:text-fg cursor-pointer">Сбросить</button>}
          <div className="ml-auto flex gap-4 text-[13px] num">
            <span className="text-muted">Расходы <b className="text-fg">{rub(totals.out)}</b></span>
            <span className="text-muted">Доходы <b className="text-good">{rub(totals.inc)}</b></span>
          </div>
        </div>
      </Card>

      <Card className="overflow-hidden">
        {loading && !data ? <div className="space-y-2 p-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div> :
          rows.length === 0 ? <Empty icon={<Search />} title="Ничего не нашлось" text="Попробуйте убрать часть фильтров." /> : (
            <div ref={parent} className="h-[calc(100vh-290px)] min-h-[420px] overflow-auto scroll-thin">
              <div style={{ height: v.getTotalSize(), position: "relative" }}>
                {v.getVirtualItems().map((vi) => {
                  const r = rows[vi.index];
                  return (
                    <div key={vi.key} data-index={vi.index} ref={v.measureElement} className="absolute inset-x-0" style={{ transform: `translateY(${vi.start}px)` }}>
                      {r.kind === "day" ? (
                        <div className="sticky top-0 flex h-10 items-end justify-between bg-gradient-to-b from-transparent px-5 pb-1.5 text-[12.5px] font-semibold text-muted">
                          <span className="first-letter:uppercase">{dayLabel(r.day)}</span>
                          {r.total < 0 && <span className="num">{rub(-r.total)}</span>}
                        </div>
                      ) : (
                        <button onClick={() => setOpen(r.op)} className="flex h-16 w-full items-center gap-3 px-5 text-left transition-colors hover:bg-panel-2 cursor-pointer">
                          <MerchantAvatar name={r.op.merchant} size={38} />
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-[14px] font-medium">{r.op.merchant}</div>
                            <div className="truncate text-[12.5px] text-muted"><span className="num">{timeOf(r.op.date)}</span> · {r.op.description}</div>
                          </div>
                          <div className="hidden w-[210px] items-center gap-2 md:flex">
                            {r.op.status === "question" ? <><span className="size-2 rounded-full bg-rose-500 pulse-dot" /><span className="truncate text-[13px] text-bad">Ждёт ответа</span></> :
                              r.op.category ? <><span className="size-2 rounded-full" style={{ background: catColor(r.op.category) }} /><span className="truncate text-[13px]">{r.op.category}</span></> :
                              <span className="text-[13px] text-muted">{r.op.op_type}</span>}
                          </div>
                          <div className="hidden w-[130px] lg:block">{r.op.status !== "question" && <SourceTag source={r.op.source} />}</div>
                          <div className={clsx("w-[120px] text-right text-[14px] font-semibold num", r.op.amount > 0 && "text-good", r.op.op_type === "Перевод себе" && "text-muted")}>
                            {signed(r.op.amount)}
                          </div>
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
      </Card>

      <AnimatePresence>{open && <Drawer op={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); bump(); }} />}</AnimatePresence>
    </>
  );
}

function Drawer({ op, onClose, onSaved }: { op: Op; onClose: () => void; onSaved: () => void }) {
  const [category, setCategory] = useState(op.category);
  const [opType, setOpType] = useState(op.op_type || "Расход");
  const [all, setAll] = useState(true);
  const [busy, setBusy] = useState(false);
  const income = op.amount > 0;

  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);

  const save = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ updated: number }>(`/api/operations/${op.id}`, { category, op_type: opType, apply_to_merchant: all });
      toast.success(`${op.merchant}: ${opType === "Перевод себе" ? "перевод себе" : category}`, { description: `Обновлено операций: ${r.updated}${all ? " · правило сохранено" : ""}` });
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const types = income ? ["Доход", "Кэшбэк", "Возврат", "Перевод себе"] : ["Расход", "Перевод себе"];
  return (
    <motion.div className="fixed inset-0 z-40 flex justify-end bg-black/30 backdrop-blur-[2px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside onClick={(e) => e.stopPropagation()} initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }}
        transition={{ type: "spring", bounce: 0.1, duration: 0.4 }}
        className="flex h-full w-full max-w-[440px] flex-col overflow-auto border-l border-line bg-panel-solid p-6 shadow-2xl scroll-thin">
        <div className="flex items-start justify-between">
          <MerchantAvatar name={op.merchant} size={52} />
          <button onClick={onClose} className="text-muted hover:text-fg cursor-pointer"><X size={20} /></button>
        </div>
        <div className="mt-4 text-[22px] font-bold tracking-tight">{op.merchant}</div>
        <div className={clsx("mt-1 text-[30px] font-bold num", op.amount > 0 && "text-good")}>{signed(op.amount)}</div>
        <div className="mt-4 space-y-2 rounded-2xl bg-panel-2 p-4 text-[13px]">
          <Row k="Когда" v={`${dayLabel(op.date)}, ${timeOf(op.date)}`} />
          <Row k="Описание" v={op.description} />
          {op.bank_category && <Row k="Категория Сбера" v={<Badge><Building2 size={11} /> {op.bank_category}</Badge>} />}
          {op.status === "question" ? <Row k="Статус" v={<Badge tone="bad">ждёт вашего ответа</Badge>} /> : <>
            <Row k="Кто разнёс" v={<SourceTag source={op.source} />} />
            {op.confidence != null && op.source === "ИИ" && <Row k="Уверенность ИИ" v={`${Math.round(op.confidence * 100)} %`} />}
          </>}
          {op.account && <Row k="Карта / счёт" v={`•• ${op.account}`} />}
        </div>
        <div className="mt-6 text-[13px] font-semibold">Тип</div>
        <div className="mt-2"><Segmented value={opType} onChange={setOpType} options={types.map((t) => ({ value: t, label: t }))} /></div>
        {opType !== "Перевод себе" && (
          <>
            <div className="mt-5 mb-2 flex items-center gap-2 text-[13px] font-semibold">Категория {category && <CategoryIcon category={category} size={22} />}</div>
            <CategoryPicker value={category} onPick={setCategory} income={income && opType !== "Возврат"} />
          </>
        )}
        <label className="mt-5 flex cursor-pointer items-start gap-3 rounded-2xl border border-line p-3 text-[13px]">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} className="mt-0.5 accent-[var(--accent)]" />
          <span><b className="font-semibold">Применить ко всем операциям {op.merchant}</b><br /><span className="text-muted">и запомнить правило — в следующих выписках агент разнесёт сам</span></span>
        </label>
        <div className="mt-auto flex gap-2 pt-6">
          <Button variant="ghost" className="flex-1" onClick={onClose}>Отмена</Button>
          <Button variant="primary" className="flex-1" disabled={busy || (opType !== "Перевод себе" && !category)} onClick={save}>Сохранить</Button>
        </div>
      </motion.aside>
    </motion.div>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex items-start justify-between gap-4"><span className="shrink-0 text-muted">{k}</span><span className="text-right">{v}</span></div>;
}

import clsx from "clsx";
import { ArrowRight, Bot, Building2, Check, Keyboard, PartyPopper, SkipForward } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { CategoryPicker } from "../components/CategoryPicker";
import { Topbar } from "../components/Shell";
import { Badge, Button, Card, CategoryIcon, Empty, MerchantAvatar, Skeleton } from "../components/ui";
import { api, type Question } from "../lib/api";
import { plural, shortDate, signed } from "../lib/format";
import { useApi, useStore } from "../lib/store";

const cardVariants = {
  exit: (d: number) => ({ opacity: 0, x: d * 140, rotate: d * 4, transition: { duration: 0.28 } }),
};

export function Questions() {
  const { bump, go } = useStore();
  const { data, loading } = useApi<Question[]>("/api/questions");
  const [done, setDone] = useState<string[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [other, setOther] = useState(false);
  const [busy, setBusy] = useState(false);
  const [dir, setDir] = useState(1);

  const queue = useMemo(() => {
    const open = (data ?? []).filter((q) => !done.includes(q.id));
    return [...open.filter((q) => !skipped.includes(q.id)), ...open.filter((q) => skipped.includes(q.id))];
  }, [data, done, skipped]);
  const q = queue[0];
  const total = done.length + queue.length;  // после ответа список перечитывается — считаем от уже отвеченных

  const answer = async (choice: string) => {
    if (!q || busy) return;
    setBusy(true); setDir(1);
    try {
      const r = await api.post<{ updated: number }>(`/api/questions/${q.id}`, { answer: choice });
      setDone((d) => [...d, q.id]);
      setOther(false);
      toast.success(`${q.merchant} → ${choice}`, { description: `${r.updated} ${plural(r.updated, "операция", "операции", "операций")}, правило сохранено` });
      bump();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const skip = () => { if (q) { setDir(-1); setSkipped((s) => [...s.filter((x) => x !== q.id), q.id]); setOther(false); } };

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (!q || other || (e.target as HTMLElement)?.tagName === "INPUT") return;
      const n = Number(e.key);
      if (n >= 1 && n <= q.options.length) answer(q.options[n - 1]);
      if (e.key === "0" || e.key.toLowerCase() === "o" || e.key.toLowerCase() === "щ") { e.preventDefault(); setOther(true); }
      if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); skip(); }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  });

  const transfer = q?.options.includes("Перевод себе");
  const progress = total ? done.length / total : 0;

  return (
    <>
      <Topbar title="Вопросы агента" subtitle="Агент спрашивает, только когда не уверен. Каждый ответ становится правилом." />
      {loading && !data ? <Skeleton className="mx-auto h-[420px] max-w-2xl" /> : !q ? (
        <Card className="mx-auto max-w-2xl">
          <Empty icon={<PartyPopper />} title={done.length ? `Готово! Разобрано ${done.length}` : "Вопросов нет"}
            text={done.length ? "Агент запомнил ответы — эти продавцы больше не будут спрашиваться." : "Все операции разнесены. Новые вопросы появятся после загрузки выписки."}
            action={<Button variant="primary" onClick={() => go("overview")}>К обзору <ArrowRight size={16} /></Button>} />
        </Card>
      ) : (
        <div className="mx-auto max-w-2xl">
          <div className="mb-4 flex items-center gap-3">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-panel-2">
              <motion.div className="h-full rounded-full bg-gradient-to-r from-accent-2 to-accent" animate={{ width: `${progress * 100}%` }} />
            </div>
            <span className="text-[13px] text-muted num">{done.length} / {total}</span>
          </div>

          <div className="relative">
            {queue[1] && <div className="card absolute inset-x-6 -bottom-3 h-full opacity-50" />}
            {queue[2] && <div className="card absolute inset-x-12 -bottom-6 h-full opacity-25" />}
            <AnimatePresence mode="popLayout" custom={dir}>
              <motion.div key={q.id} custom={dir} variants={cardVariants}
                initial={{ opacity: 0, y: 24, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit="exit"
                transition={{ type: "spring", bounce: 0.2, duration: 0.5 }}>
                <Card className="relative !bg-panel-solid p-6 sm:p-8">
                  <div className="flex items-start gap-4">
                    <MerchantAvatar name={q.merchant} size={52} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[22px] font-bold leading-tight tracking-tight">{q.merchant}</div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px] text-muted">
                        <span className="num">{q.tx_count} {plural(q.tx_count, "операция", "операции", "операций")}</span>
                        <span className="size-1 rounded-full bg-faint" />
                        <span className={clsx("num font-semibold", q.total > 0 ? "text-good" : "text-fg")}>{signed(q.total)}</span>
                        {q.bank_category && <Badge><Building2 size={11} /> Сбер: {q.bank_category}</Badge>}
                      </div>
                    </div>
                  </div>

                  <div className="mt-5 space-y-1.5 rounded-2xl bg-panel-2 p-3">
                    {q.examples.map((e, i) => (
                      <div key={i} className="flex items-center gap-3 text-[13px]">
                        <span className="w-14 shrink-0 text-muted num">{shortDate(e.date)}</span>
                        <span className="flex-1 truncate">{e.description}</span>
                        <span className="num font-medium">{signed(e.amount)}</span>
                      </div>
                    ))}
                  </div>

                  {q.ai_guess && (
                    <div className="mt-4 flex gap-2.5 text-[13.5px]">
                      <Bot size={17} className="mt-0.5 shrink-0 text-accent" />
                      <p className="text-muted"><span className="font-medium text-fg">Агент думает: </span>{q.ai_guess}</p>
                    </div>
                  )}

                  <div className="mt-6 text-[13px] font-medium text-muted">{transfer ? "Кому ушли деньги?" : "Что это за трата?"}</div>
                  {!other ? (
                    <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                      {q.options.map((o, i) => (
                        <motion.button key={o} whileHover={{ y: -2 }} whileTap={{ scale: 0.97 }} disabled={busy} onClick={() => answer(o)}
                          className="group flex items-center gap-3 rounded-2xl border border-line bg-panel-2 p-3 text-left transition-colors hover:border-accent/60 hover:bg-accent/8 cursor-pointer">
                          <CategoryIcon category={o} size={34} />
                          <span className="flex-1 text-[14px] font-medium">{o}</span>
                          <kbd className="group-hover:border-accent/50 group-hover:text-accent">{i + 1}</kbd>
                        </motion.button>
                      ))}
                      <button onClick={() => setOther(true)}
                        className="flex items-center gap-3 rounded-2xl border border-dashed border-line-strong p-3 text-left text-[14px] text-muted hover:text-fg cursor-pointer sm:col-span-2">
                        <span className="flex size-[34px] items-center justify-center rounded-xl bg-panel-2">…</span>
                        <span className="flex-1">Другая категория</span><kbd>0</kbd>
                      </button>
                    </div>
                  ) : (
                    <div className="mt-2.5">
                      <CategoryPicker onPick={answer} income={q.total > 0} extra={transfer ? ["Перевод себе"] : []} />
                      <Button size="sm" variant="ghost" className="mt-2" onClick={() => setOther(false)}>← Назад к вариантам</Button>
                    </div>
                  )}

                  <div className="mt-6 flex items-center justify-between border-t border-line pt-4 text-[12px] text-muted">
                    <span className="hidden items-center gap-2 sm:flex"><Keyboard size={14} /> <kbd>1</kbd>–<kbd>{q.options.length}</kbd> ответ · <kbd>0</kbd> другая · <kbd>→</kbd> позже</span>
                    <Button size="sm" variant="ghost" onClick={skip}><SkipForward size={14} /> Позже</Button>
                  </div>
                </Card>
              </motion.div>
            </AnimatePresence>
          </div>
          {done.length > 0 && (
            <p className="mt-8 flex items-center justify-center gap-1.5 text-[12.5px] text-muted"><Check size={14} className="text-good" /> Ответы сразу применяются ко всем операциям продавца</p>
          )}
        </div>
      )}
    </>
  );
}

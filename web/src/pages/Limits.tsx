import clsx from "clsx";
import { Pencil, Save, Sparkles, Target } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Topbar } from "../components/Shell";
import { Badge, Button, Card, CategoryIcon, Empty, item, Ring, Skeleton, Stagger } from "../components/ui";
import { api, type LimitStatus } from "../lib/api";
import { catColor } from "../lib/colors";
import { monthIn, rub } from "../lib/format";
import { useApi, useStore } from "../lib/store";

type LimitsT = { limits: { category: string; monthly_limit: number; updated_at: string }[]; status: LimitStatus[]; proposal: Record<string, number> };

export function Limits() {
  const { meta, bump } = useStore();
  const { data, loading } = useApi<LimitsT>("/api/limits");
  const [edit, setEdit] = useState(false);
  const [draft, setDraft] = useState<Record<string, number>>({});

  useEffect(() => {
    if (data) setDraft(Object.fromEntries(data.limits.map((l) => [l.category, l.monthly_limit])));
  }, [data]);

  const status = useMemo(() => new Map((data?.status ?? []).map((s) => [s["Категория"], s])), [data]);
  const totals = useMemo(() => {
    const s = data?.status ?? [];
    return { limit: s.reduce((a, x) => a + x["Лимит"], 0), spent: s.reduce((a, x) => a + x["Потрачено"], 0), forecast: s.reduce((a, x) => a + x["Прогноз"], 0) };
  }, [data]);

  const save = async () => {
    try {
      const r = await api.post<{ saved: number }>("/api/limits", { limits: draft }, "PUT");
      toast.success(`Лимиты сохранены: ${r.saved}`);
      setEdit(false);
      bump();
    } catch (e) { toast.error((e as Error).message); }
  };
  const propose = () => {
    if (!data) return;
    setDraft({ ...data.proposal });
    setEdit(true);
    toast("Агент предложил лимиты по медиане трат за 3 месяца", { description: "Поправьте, если нужно, и сохраните" });
  };

  const month = meta?.today.slice(0, 7) ?? "";
  const cats = edit ? [...new Set([...Object.keys(draft), ...Object.keys(data?.proposal ?? {})])] : (data?.limits.map((l) => l.category) ?? []);
  const day = Number(meta?.today.slice(8, 10) ?? 1), days = new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate() || 30;

  return (
    <>
      <Topbar title="Лимиты" subtitle={month ? `План на месяц и прогноз ${monthIn(month)}` : " "}
        right={edit ? <><Button variant="ghost" onClick={() => setEdit(false)}>Отмена</Button><Button variant="primary" onClick={save}><Save size={16} /> Сохранить</Button></> :
          <><Button onClick={propose}><Sparkles size={16} /> Предложить</Button><Button onClick={() => setEdit(true)}><Pencil size={15} /> Изменить</Button></>} />
      {loading && !data ? <Skeleton className="h-[400px]" /> : !cats.length ? (
        <Card><Empty icon={<Target />} title="Лимиты не заданы" text="Агент посчитает их по медиане ваших трат за последние месяцы — останется поправить и утвердить."
          action={<Button variant="primary" onClick={propose}><Sparkles size={16} /> Предложить лимиты</Button>} /></Card>
      ) : (
        <>
          {!edit && data!.status.length > 0 && (
            <Card className="mb-4 flex flex-wrap items-center gap-6 p-6">
              <Ring value={totals.spent / totals.limit} size={92} stroke={9} color={totals.forecast > totals.limit ? "var(--warn)" : "var(--accent-2)"}>
                <span className="text-[17px] font-bold num">{Math.round((totals.spent / totals.limit) * 100)}%</span>
              </Ring>
              <div className="flex-1">
                <div className="text-[13px] text-muted">Потрачено из лимитов</div>
                <div className="text-[28px] font-bold tracking-tight num">{rub(totals.spent)} <span className="text-[17px] font-medium text-muted">из {rub(totals.limit)}</span></div>
                <div className="mt-1 text-[13px] text-muted">Прошло {day} из {days} дней · прогноз на конец месяца <b className={clsx("num", totals.forecast > totals.limit ? "text-warn" : "text-fg")}>{rub(totals.forecast)}</b></div>
              </div>
              <div className="flex gap-2">
                {(["в норме", "риск", "превышен"] as const).map((s) => {
                  const n = data!.status.filter((x) => x["Статус"] === s).length;
                  return <Badge key={s} tone={s === "в норме" ? "good" : s === "риск" ? "warn" : "bad"}>{s} · {n}</Badge>;
                })}
              </div>
            </Card>
          )}
          <Stagger className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {cats.map((c) => {
              const s = status.get(c);
              const used = s?.["Использовано"] ?? 0;
              const tone = s?.["Статус"] === "превышен" ? "var(--bad)" : s?.["Статус"] === "риск" ? "var(--warn)" : catColor(c);
              return (
                <motion.div variants={item} key={c}>
                  <Card className="p-5">
                    <div className="flex items-center gap-3">
                      <CategoryIcon category={c} size={40} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[14.5px] font-semibold">{c}</div>
                        {!edit && s && <div className="text-[12.5px] text-muted num">можно {rub(s["Можно в день"])} в день</div>}
                        {edit && data?.proposal[c] != null && <div className="text-[12px] text-muted num">медиана: {rub(data.proposal[c])}</div>}
                      </div>
                      {!edit && s && <Badge tone={s["Статус"] === "в норме" ? "good" : s["Статус"] === "риск" ? "warn" : "bad"}>{s["Статус"]}</Badge>}
                    </div>
                    {edit ? (
                      <div className="mt-4 flex h-11 items-center rounded-xl border border-line bg-panel-2 px-3 focus-within:border-accent">
                        <input type="number" min={0} step={500} value={draft[c] ?? ""} placeholder="без лимита"
                          onChange={(e) => setDraft({ ...draft, [c]: Number(e.target.value) })}
                          className="flex-1 bg-transparent text-[16px] font-semibold outline-none num" />
                        <span className="text-muted">₽</span>
                      </div>
                    ) : s ? (
                      <>
                        <div className="mt-4 flex items-baseline justify-between num">
                          <span className="text-[20px] font-bold">{rub(s["Потрачено"])}</span>
                          <span className="text-[13px] text-muted">из {rub(s["Лимит"])}</span>
                        </div>
                        <div className="relative mt-2 h-2.5 overflow-hidden rounded-full bg-panel-2">
                          <motion.div className="absolute inset-y-0 left-0 rounded-full opacity-30" style={{ background: tone }}
                            initial={{ width: 0 }} animate={{ width: `${Math.min(s["Прогноз"] / s["Лимит"], 1) * 100}%` }} transition={{ duration: 0.9 }} />
                          <motion.div className="absolute inset-y-0 left-0 rounded-full" style={{ background: tone }}
                            initial={{ width: 0 }} animate={{ width: `${Math.min(used, 1) * 100}%` }} transition={{ duration: 0.9 }} />
                          <div className="absolute inset-y-0 w-px bg-fg/50" style={{ left: `${(day / days) * 100}%` }} title="Сегодня" />
                        </div>
                        <div className="mt-2 flex justify-between text-[12px] text-muted num">
                          <span>{Math.round(used * 100)}% лимита</span>
                          <span>прогноз {rub(s["Прогноз"])}</span>
                        </div>
                      </>
                    ) : <div className="mt-4 text-[13px] text-muted">Трат в этом месяце пока нет</div>}
                  </Card>
                </motion.div>
              );
            })}
          </Stagger>
        </>
      )}
    </>
  );
}

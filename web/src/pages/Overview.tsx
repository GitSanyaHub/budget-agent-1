import { ArrowRight, ArrowUpRight, CheckCircle2, Inbox, PiggyBank, ShieldCheck, TrendingUp, Upload } from "lucide-react";
import { motion } from "motion/react";
import { useMemo } from "react";
import { Chart, tooltipBase } from "../components/Chart";
import { MonthSwitcher, Topbar } from "../components/Shell";
import {
  Badge, Button, Card, CardHeader, CategoryIcon, CountUp, Delta, Empty, item, MerchantAvatar, Progress, Ring, Skeleton, Stagger,
} from "../components/ui";
import type { Overview as OverviewT } from "../lib/api";
import { catColor, SOURCE_COLOR, SOURCE_LABEL } from "../lib/colors";
import { monthIn, monthName, pct, rub, shortDate, signed, timeOf } from "../lib/format";
import { useApi, useChartTheme, useStore } from "../lib/store";

const change = (a: number, b: number) => (b > 0 ? (a - b) / b : null);

export function Overview() {
  const { month, meta, go } = useStore();
  const { data, loading } = useApi<OverviewT>(month ? `/api/overview?month=${month}` : null);
  const t = useChartTheme();

  const curve = useMemo(() => {
    if (!data) return null;
    const isCurrent = meta?.today.slice(0, 7) === data.month;
    const upto = isCurrent ? Number(meta!.today.slice(8, 10)) : data.days;
    const acc = (xs: number[]) => xs.reduce<number[]>((a, x) => [...a, (a.at(-1) ?? 0) + x], []);
    return { cur: acc(data.daily).slice(0, upto), prev: acc(data.prev_daily), upto };
  }, [data, meta]);

  if (!meta) return <Loading />;
  if (meta.operations === 0) {
    return (
      <>
        <Topbar title="Добро пожаловать" subtitle="Загрузите первую выписку — агент сам всё разложит" />
        <Card><Empty icon={<Upload />} title="Пока нет операций" text="Скачайте в СберБанк Онлайн выписку по карте в PDF и перетащите её на страницу загрузки."
          action={<Button variant="primary" onClick={() => go("upload")}>Загрузить выписку <ArrowRight size={16} /></Button>} /></Card>
      </>
    );
  }

  const option = curve && {
    grid: { left: 4, right: 4, top: 10, bottom: 0 },
    xAxis: { type: "category" as const, show: false, data: Array.from({ length: Math.max(data!.days, curve.prev.length) }, (_, i) => i + 1), boundaryGap: false },
    yAxis: { type: "value" as const, show: false },
    tooltip: {
      trigger: "axis" as const, ...tooltipBase(t),
      formatter: (ps: any) => {
        const day = ps[0]?.axisValue;
        return `<div style="color:${t.muted};margin-bottom:4px">${day} число</div>` +
          ps.map((p: any) => `<div style="display:flex;gap:10px;justify-content:space-between"><span>${p.marker}${p.seriesName}</span><b>${rub(p.value)}</b></div>`).join("");
      },
    },
    series: [
      { name: monthName(data!.prev_month), type: "line" as const, data: curve.prev, smooth: true, symbol: "none",
        lineStyle: { width: 1.5, type: "dashed" as const, color: t.faint } },
      { name: monthName(data!.month), type: "line" as const, data: curve.cur, smooth: true, symbol: "none",
        lineStyle: { width: 3, color: t.accent },
        areaStyle: { color: { type: "linear" as const, x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${t.accent}55` }, { offset: 1, color: `${t.accent}00` }] } },
        endLabel: { show: true, formatter: () => "●", color: t.accent, fontSize: 14, offset: [-6, 0] } },
    ],
  };

  const left = data ? data.income - data.spent : 0;
  const maxCat = Math.max(...(data?.categories.map((c) => c.spent) ?? [1]));
  const risky = data?.limits.filter((l) => l["Статус"] !== "в норме") ?? [];

  return (
    <>
      <Topbar title="Обзор" subtitle={data ? `${data.operations} операций ${monthIn(data.month)}` : " "} right={<MonthSwitcher />} />
      {!data || loading && !data ? <Loading /> : (
        <Stagger className="grid grid-cols-1 gap-4 xl:grid-cols-3">
          {/* герой: траты месяца */}
          <motion.div variants={item} className="xl:col-span-2">
            <Card className="relative overflow-hidden">
              <div className="pointer-events-none absolute -right-24 -top-24 size-72 rounded-full bg-accent/20 blur-3xl" />
              <div className="relative flex flex-wrap items-start justify-between gap-4 p-6 pb-2">
                <div>
                  <div className="text-[13px] font-medium text-muted">Потрачено {monthIn(data.month)}</div>
                  <div className="mt-1 flex items-baseline gap-3">
                    <CountUp value={data.spent} format={rub} className="text-[44px] font-bold tracking-tight leading-none" />
                    <Delta value={change(data.spent, data.prev_spent)} inverse />
                  </div>
                  <div className="mt-2 text-[13px] text-muted num">
                    {monthName(data.prev_month)}: {rub(data.prev_spent)}{data.own_transfers > 0 && ` · переводы себе не в счёт (${rub(data.own_transfers)})`}
                  </div>
                </div>
                <div className="flex gap-2">
                  <LegendDot color={t.accent} label={monthName(data.month)} />
                  <LegendDot color={t.faint} label={monthName(data.prev_month)} dashed />
                </div>
              </div>
              {option && <Chart option={option} height={190} />}
            </Card>
          </motion.div>

          {/* колонка показателей */}
          <motion.div variants={item} className="grid grid-cols-2 gap-4 xl:grid-cols-1">
            <Card className="p-5">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-[13px] text-muted">Доходы</div>
                  <CountUp value={data.income} format={rub} className="mt-1 block text-[26px] font-bold tracking-tight" />
                </div>
                <div className="flex size-11 items-center justify-center rounded-2xl bg-good/12 text-good"><TrendingUp size={20} /></div>
              </div>
              <div className="mt-2"><Delta value={change(data.income, data.prev_income)} /></div>
            </Card>
            <Card className="p-5">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-[13px] text-muted">Осталось</div>
                  <CountUp value={left} format={rub} className={`mt-1 block text-[26px] font-bold tracking-tight ${left < 0 ? "text-bad" : ""}`} />
                  <div className="text-[12.5px] text-muted">норма сбережений</div>
                </div>
                <Ring value={Math.max(data.savings_rate ?? 0, 0)} size={68} color={left < 0 ? "var(--bad)" : "var(--accent-2)"}>
                  <span className="text-[13px] font-bold num">{pct(data.savings_rate)}</span>
                </Ring>
              </div>
            </Card>
            <QuestionsCard />
          </motion.div>

          {/* категории */}
          <motion.div variants={item} className="xl:col-span-2">
            <Card>
              <CardHeader title="Категории" hint="Полоса — доля лимита, справа — изменение к прошлому месяцу"
                right={<Button size="sm" variant="ghost" onClick={() => go("analytics")}>Подробнее <ArrowUpRight size={14} /></Button>} />
              <div className="grid gap-x-8 gap-y-1 p-3 pt-3 md:grid-cols-2">
                {data.categories.slice(0, 12).map((c) => (
                  <button key={c.category} onClick={() => c.category === "На разборе" ? go("questions") : go("operations", { category: c.category, month: data.month })}
                    className="group flex items-center gap-3 rounded-xl p-2 text-left transition-colors hover:bg-panel-2 cursor-pointer">
                    <CategoryIcon category={c.category} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="truncate text-[13.5px] font-medium">{c.category}</span>
                        <span className="num text-[13.5px] font-semibold">{rub(c.spent)}</span>
                      </div>
                      <div className="mt-1.5 flex items-center gap-2">
                        <Progress value={c.limit ? c.spent / c.limit : c.spent / maxCat}
                          color={c.limit && c.spent > c.limit ? "var(--bad)" : catColor(c.category)} />
                        <span className="w-[52px] shrink-0 text-right text-[11.5px] text-muted num">
                          {c.limit ? `${Math.round((c.spent / c.limit) * 100)}%` : c.prev ? `${c.spent >= c.prev ? "+" : "−"}${Math.abs(Math.round(((c.spent - c.prev) / c.prev) * 100))}%` : "новое"}
                        </span>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </Card>
          </motion.div>

          {/* топ продавцов */}
          <motion.div variants={item}>
            <Card className="h-full">
              <CardHeader title="Где больше всего" hint="Топ продавцов месяца" />
              <div className="space-y-0.5 p-3">
                {data.top_merchants.map((m, i) => (
                  <button key={m.merchant} onClick={() => go("operations", { q: m.merchant })}
                    className="flex w-full items-center gap-3 rounded-xl p-2 text-left hover:bg-panel-2 cursor-pointer">
                    <span className="w-4 text-[12px] text-faint num">{i + 1}</span>
                    <MerchantAvatar name={m.merchant} size={32} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13.5px] font-medium">{m.merchant}</div>
                      <div className="text-[12px] text-muted">{m.category || "—"} · {m.count} шт</div>
                    </div>
                    <span className="num text-[13.5px] font-semibold">{rub(m.spent)}</span>
                  </button>
                ))}
              </div>
            </Card>
          </motion.div>

          {/* последние операции */}
          <motion.div variants={item} className="xl:col-span-2">
            <Card>
              <CardHeader title="Последние операции" right={<Button size="sm" variant="ghost" onClick={() => go("operations")}>Все операции <ArrowUpRight size={14} /></Button>} />
              <div className="divide-y divide-line p-2">
                {data.recent.map((o) => (
                  <div key={o.id} className="flex items-center gap-3 px-3 py-2.5">
                    <MerchantAvatar name={o.merchant} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[14px] font-medium">{o.merchant}</div>
                      <div className="flex items-center gap-2 text-[12px] text-muted">
                        <span className="num">{shortDate(o.date)}, {timeOf(o.date)}</span>
                        <span className="size-1 rounded-full bg-faint" />
                        <span className="truncate">{o.category || o.op_type}</span>
                      </div>
                    </div>
                    <span className="hidden sm:inline-flex"><SourceTag source={o.source} /></span>
                    <span className={`num w-[120px] text-right text-[14px] font-semibold ${o.amount > 0 ? "text-good" : ""}`}>{signed(o.amount)}</span>
                  </div>
                ))}
              </div>
            </Card>
          </motion.div>

          {/* лимиты и сверка */}
          <motion.div variants={item} className="flex flex-col gap-4">
            <Card className="p-5">
              <div className="flex items-center gap-2 text-[15px] font-semibold"><ShieldCheck size={17} className="text-accent" /> Последняя загрузка</div>
              {data.last_upload ? (
                <div className="mt-3 space-y-2 text-[13px]">
                  <div className="flex items-center justify-between"><span className="text-muted">Сверка с банком</span>
                    {data.last_upload.reconciliation === "сошлось" ? <Badge tone="good"><CheckCircle2 size={12} /> сошлось</Badge> : <Badge tone="bad">{data.last_upload.reconciliation}</Badge>}</div>
                  <div className="flex justify-between"><span className="text-muted">Период</span><span className="num">{data.last_upload.period || "—"}</span></div>
                  <div className="flex justify-between"><span className="text-muted">Новых операций</span><span className="num">{data.last_upload.ops_new}</span></div>
                  <div className="flex justify-between"><span className="text-muted">Загружено</span><span className="num">{data.last_upload.ts.slice(0, 16)}</span></div>
                </div>
              ) : <div className="mt-3 text-[13px] text-muted">Ещё не было</div>}
            </Card>
            <Card className="flex-1 p-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-[15px] font-semibold"><PiggyBank size={17} className="text-accent-2" /> Лимиты</div>
                <Button size="sm" variant="ghost" onClick={() => go("limits")}>Открыть</Button>
              </div>
              {data.limits.length === 0 ? (
                <p className="mt-2 text-[13px] text-muted">{data.month === meta.today.slice(0, 7) ? "Лимиты не заданы — агент предложит их по медиане трат." : "Прогноз по лимитам считается для текущего месяца."}</p>
              ) : risky.length === 0 ? (
                <p className="mt-2 text-[13px] text-muted">Все {data.limits.length} категорий в норме 🎉</p>
              ) : (
                <div className="mt-3 space-y-3">
                  {risky.slice(0, 4).map((l) => (
                    <div key={l["Категория"]}>
                      <div className="mb-1 flex justify-between text-[13px]"><span>{l["Категория"]}</span>
                        <Badge tone={l["Статус"] === "превышен" ? "bad" : "warn"}>{l["Статус"]}</Badge></div>
                      <Progress value={l["Использовано"]} color={l["Статус"] === "превышен" ? "var(--bad)" : "var(--warn)"} marker={l["Прогноз"] / l["Лимит"]} />
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </motion.div>
        </Stagger>
      )}
    </>
  );
}

function QuestionsCard() {
  const { meta, go } = useStore();
  const n = meta?.open_questions ?? 0;
  return (
    <Card className="col-span-2 overflow-hidden xl:col-span-1">
      <button onClick={() => go(n ? "questions" : "upload")} className="group relative flex w-full items-center gap-4 p-5 text-left cursor-pointer">
        <div className={`flex size-11 items-center justify-center rounded-2xl ${n ? "bg-gradient-to-br from-rose-500 to-orange-400 text-white shadow-lg shadow-rose-500/30" : "bg-panel-2 text-muted"}`}>
          <Inbox size={20} />
        </div>
        <div className="flex-1">
          <div className="text-[15px] font-semibold">{n ? `${n} ${n === 1 ? "вопрос" : n < 5 ? "вопроса" : "вопросов"} от агента` : "Вопросов нет"}</div>
          <div className="text-[12.5px] text-muted">{n ? "Пара секунд на каждый — дальше агент запомнит" : "Всё разнесено. Загрузите новую выписку"}</div>
        </div>
        <ArrowRight size={18} className="text-muted transition-transform group-hover:translate-x-1" />
      </button>
    </Card>
  );
}

export function SourceTag({ source }: { source: string }) {
  if (!source) return null;
  const color = SOURCE_COLOR[source] ?? "#888";
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line px-2 py-0.5 text-[11.5px] text-muted">
      <span className="size-1.5 rounded-full" style={{ background: color }} />{SOURCE_LABEL[source] ?? source}
    </span>
  );
}

function LegendDot({ color, label, dashed }: { color: string; label: string; dashed?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-muted">
      <span className="h-0.5 w-4 rounded" style={{ background: dashed ? `repeating-linear-gradient(90deg, ${color} 0 4px, transparent 4px 7px)` : color }} />
      {label}
    </span>
  );
}

function Loading() {
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <Skeleton className="h-[300px] xl:col-span-2" />
      <Skeleton className="h-[300px]" />
      <Skeleton className="h-[360px] xl:col-span-2" />
      <Skeleton className="h-[360px]" />
    </div>
  );
}

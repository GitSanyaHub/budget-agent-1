import { motion } from "motion/react";
import { useMemo } from "react";
import { Chart, tooltipBase } from "../components/Chart";
import { MonthSwitcher, Topbar } from "../components/Shell";
import { Card, CardHeader, item, MerchantAvatar, Skeleton, Stagger } from "../components/ui";
import type { Analytics as AnalyticsT } from "../lib/api";
import { catColor, hashColor } from "../lib/colors";
import { compact, monthIn, monthShort, rub, WEEKDAYS } from "../lib/format";
import { useApi, useChartTheme, useStore } from "../lib/store";

export function Analytics() {
  const { month, go } = useStore();
  const { data } = useApi<AnalyticsT>(month ? `/api/analytics?month=${month}` : null);
  const t = useChartTheme();

  const sankey = useMemo(() => data && {
    tooltip: { trigger: "item" as const, ...tooltipBase(t),
      formatter: (p: any) => p.dataType === "edge" ? `${p.data.source.trim()} → ${p.data.target.trim()}<br/><b>${rub(p.data.value)}</b>` : `${p.name.trim()}<br/><b>${rub(p.value)}</b>` },
    series: [{
      type: "sankey" as const, left: 8, right: 150, top: 8, bottom: 8, nodeGap: 9, nodeWidth: 12, draggable: false,
      layoutIterations: 64, emphasis: { focus: "adjacency" as const },
      data: data.sankey.nodes.map((n) => ({
        name: n.name,
        itemStyle: { color: n.kind === "hub" ? t.accent : n.kind === "saved" ? t.accent2 : n.kind === "merchant" ? hashColor(n.name) : catColor(n.name), borderWidth: 0, borderRadius: 3 },
        label: { color: n.kind === "merchant" ? t.muted : t.text, fontSize: n.kind === "merchant" ? 11 : 12, fontWeight: n.kind === "merchant" ? 400 : 600 },
      })),
      links: data.sankey.links,
      lineStyle: { color: "gradient" as const, opacity: 0.28, curveness: 0.5 },
      label: { fontFamily: "Inter Variable", formatter: (p: any) => `${p.name.trim()}  ${compact(p.value)}` },
    }],
  }, [data, t]);

  const monthly = useMemo(() => data && {
    grid: { left: 8, right: 8, top: 36, bottom: 4, containLabel: true },
    legend: { top: 0, type: "scroll" as const, icon: "circle", itemWidth: 8, itemHeight: 8, textStyle: { color: t.muted, fontSize: 11.5 } },
    tooltip: { trigger: "axis" as const, axisPointer: { type: "shadow" as const, shadowStyle: { color: t.empty } }, ...tooltipBase(t),
      valueFormatter: (v: any) => rub(v as number) },
    xAxis: { type: "category" as const, data: data.monthly.months.map(monthShort), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: t.muted } },
    yAxis: { type: "value" as const, splitLine: { lineStyle: { color: t.grid } }, axisLabel: { color: t.faint, formatter: (v: number) => compact(v) } },
    series: [
      ...data.monthly.series.map((s, i, arr) => ({
        name: s.category, type: "bar" as const, stack: "spent", data: s.values, barMaxWidth: 42,
        itemStyle: { color: catColor(s.category), borderRadius: i === arr.length - 1 ? [8, 8, 0, 0] : 0 },
        emphasis: { focus: "series" as const },
      })),
      { name: "Доходы", type: "line" as const, data: data.monthly.income, smooth: true, symbolSize: 7,
        lineStyle: { width: 2.5, color: t.accent2 }, itemStyle: { color: t.accent2 } },
    ],
  }, [data, t]);

  const calendar = useMemo(() => {
    if (!data) return null;
    const max = Math.max(1, ...data.calendar.days.map((d) => d[1]).sort((a, b) => a - b).slice(0, -3));
    return {
      tooltip: { ...tooltipBase(t), formatter: (p: any) => `${p.value[0]}<br/><b>${rub(p.value[1])}</b>` },
      visualMap: { show: false, min: 0, max, inRange: { color: [`${t.accent}30`, t.accent, "#c084fc"] } },
      calendar: {
        range: [data.calendar.start, data.calendar.end], top: 26, left: 34, right: 8, bottom: 4, cellSize: ["auto" as const, 15],
        splitLine: { show: false }, itemStyle: { color: t.empty, borderColor: t.panel, borderWidth: 3, borderRadius: 4 },
        yearLabel: { show: false }, dayLabel: { firstDay: 1, nameMap: WEEKDAYS, color: t.faint, fontSize: 10 },
        monthLabel: { nameMap: ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"], color: t.muted, fontSize: 11 },
      },
      series: [{ type: "heatmap" as const, coordinateSystem: "calendar" as const, data: data.calendar.days,
        itemStyle: { borderRadius: 4, borderColor: t.panel, borderWidth: 3 } }],
    };
  }, [data, t]);

  const heat = useMemo(() => {
    if (!data) return null;
    const max = Math.max(1, ...data.heat.map((h) => h[2]));
    return {
      grid: { left: 30, right: 8, top: 8, bottom: 22 },
      tooltip: { ...tooltipBase(t), formatter: (p: any) => `${WEEKDAYS[p.value[1]]}, ${p.value[0]}:00–${p.value[0] + 1}:00<br/><b>${rub(p.value[2])}</b>` },
      xAxis: { type: "category" as const, data: Array.from({ length: 24 }, (_, i) => i), splitArea: { show: false }, axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: t.faint, fontSize: 10, interval: 2 } },
      yAxis: { type: "category" as const, data: WEEKDAYS, inverse: true, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: t.muted, fontSize: 11 } },
      visualMap: { show: false, min: 0, max, inRange: { color: [t.empty, `${t.accent2}90`, t.accent2] } },
      series: [{ type: "heatmap" as const, data: data.heat, itemStyle: { borderRadius: 4, borderColor: t.panel, borderWidth: 2 } }],
    };
  }, [data, t]);

  const maxTop = Math.max(1, ...(data?.top_merchants.map((m) => m.spent) ?? []));

  return (
    <>
      <Topbar title="Аналитика" subtitle="Куда текут деньги и когда" right={<MonthSwitcher />} />
      {!data ? <div className="grid gap-4"><Skeleton className="h-[440px]" /><Skeleton className="h-[320px]" /></div> : (
        <Stagger className="grid grid-cols-1 gap-4 xl:grid-cols-3">
          <motion.div variants={item} className="xl:col-span-3">
            <Card>
              <CardHeader title={`Поток денег ${monthIn(data.month)}`} hint="Доходы → категории → продавцы. Наведите на поток, чтобы подсветить путь" />
              {sankey && <Chart option={sankey} height={Math.max(440, data.sankey.nodes.length * 21)} className="px-3 pb-3"
                onClick={(p) => { const n = (p.data as any)?.name; if (n && p.dataType === "node") go("operations", { q: n.trim(), month: data.month }); }} />}
            </Card>
          </motion.div>
          <motion.div variants={item} className="xl:col-span-2">
            <Card>
              <CardHeader title="По месяцам" hint="Расходы по категориям и доходы" />
              {monthly && <Chart option={monthly} height={330} className="px-3 pb-3"
                onClick={(p) => p.seriesType === "bar" && go("operations", { category: p.seriesName ?? "", month: data.monthly.months[p.dataIndex] })} />}
            </Card>
          </motion.div>
          <motion.div variants={item}>
            <Card className="h-full">
              <CardHeader title="Где больше всего" hint={`Топ продавцов ${monthIn(data.month)}`} />
              <div className="space-y-2.5 p-5 pt-4">
                {data.top_merchants.slice(0, 9).map((m) => (
                  <button key={m.merchant} onClick={() => go("operations", { q: m.merchant })} className="block w-full text-left cursor-pointer group">
                    <div className="mb-1 flex items-center gap-2.5">
                      <MerchantAvatar name={m.merchant} size={24} />
                      <span className="flex-1 truncate text-[13px] font-medium group-hover:text-accent">{m.merchant}</span>
                      <span className="text-[13px] font-semibold num">{rub(m.spent)}</span>
                    </div>
                    <div className="ml-[34px] h-1.5 overflow-hidden rounded-full bg-panel-2">
                      <motion.div className="h-full rounded-full" style={{ background: catColor(m.category) }} initial={{ width: 0 }} animate={{ width: `${(m.spent / maxTop) * 100}%` }} transition={{ duration: 0.7 }} />
                    </div>
                  </button>
                ))}
              </div>
            </Card>
          </motion.div>
          <motion.div variants={item} className="xl:col-span-2">
            <Card>
              <CardHeader title="Календарь трат" hint="Каждая клетка — день. Ярче — больше потрачено" />
              {calendar && <Chart option={calendar} height={170} className="px-3 pb-3" />}
            </Card>
          </motion.div>
          <motion.div variants={item}>
            <Card>
              <CardHeader title="Когда вы тратите" hint="День недели × час" />
              {heat && <Chart option={heat} height={170} className="px-3 pb-3" />}
            </Card>
          </motion.div>
        </Stagger>
      )}
    </>
  );
}

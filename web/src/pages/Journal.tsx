import clsx from "clsx";
import { AlertTriangle, CheckCircle2, Cpu, XCircle } from "lucide-react";
import { useMemo, useState } from "react";
import { Topbar } from "../components/Shell";
import { Card, Segmented, Skeleton } from "../components/ui";
import type { JournalRow } from "../lib/api";
import { useApi } from "../lib/store";

export function Journal() {
  const { data } = useApi<JournalRow[]>("/api/journal");
  const [filter, setFilter] = useState<"all" | "problems">("all");

  const runs = useMemo(() => {
    const m = new Map<string, JournalRow[]>();
    for (const r of data ?? []) {
      if (filter === "problems" && r.status === "ok") continue;
      m.set(r.run_id, [...(m.get(r.run_id) ?? []), r]);
    }
    return [...m.entries()];
  }, [data, filter]);

  return (
    <>
      <Topbar title="Журнал агента" subtitle="Каждый этап: статус, длительность, токены. Отсюда считаются метрики надёжности" right={
        <Segmented value={filter} onChange={setFilter} options={[{ value: "all", label: "Все" }, { value: "problems", label: "Сбои и предупреждения" }]} />} />
      {!data ? <Skeleton className="h-[400px]" /> : (
        <div className="space-y-3">
          {runs.map(([id, rows]) => {
            const worst = rows.some((r) => r.status === "error") ? "error" : rows.some((r) => r.status === "warning") ? "warning" : "ok";
            const ms = rows.reduce((a, r) => a + (r.duration_ms || 0), 0);
            const tokens = rows.reduce((a, r) => a + (r.tokens || 0), 0);
            return (
              <Card key={id} className="overflow-hidden">
                <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3">
                  <StatusIcon status={worst} />
                  <span className="text-[14px] font-semibold">{rows.at(-1)?.ts.slice(0, 16)}</span>
                  <span className="rounded-md bg-panel-2 px-1.5 py-0.5 font-mono text-[11.5px] text-muted">{id}</span>
                  <span className="ml-auto flex gap-4 text-[12.5px] text-muted num">
                    <span>{rows.length} этапов</span><span>{ms < 1000 ? `${ms} мс` : `${(ms / 1000).toFixed(1)} с`}</span>
                    {tokens > 0 && <span className="inline-flex items-center gap-1"><Cpu size={12} />{tokens.toLocaleString("ru-RU")} ток.</span>}
                  </span>
                </div>
                <div className="divide-y divide-line">
                  {[...rows].reverse().map((r, i) => (
                    <div key={i} className="flex items-start gap-3 px-5 py-2.5 text-[13px]">
                      <StatusIcon status={r.status} small />
                      <span className="w-[170px] shrink-0 font-medium">{r.stage}</span>
                      <span className={clsx("flex-1 break-words", r.status === "error" ? "text-bad" : "text-muted")}>{r.message}</span>
                      <span className="w-16 shrink-0 text-right text-[12px] text-faint num">{r.duration_ms} мс</span>
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
          {runs.length === 0 && <Card className="p-10 text-center text-[14px] text-muted">Записей нет</Card>}
        </div>
      )}
    </>
  );
}

function StatusIcon({ status, small }: { status: string; small?: boolean }) {
  const s = small ? 15 : 18;
  if (status === "error") return <XCircle size={s} className="mt-0.5 shrink-0 text-bad" />;
  if (status === "warning") return <AlertTriangle size={s} className="mt-0.5 shrink-0 text-warn" />;
  return <CheckCircle2 size={s} className="mt-0.5 shrink-0 text-good" />;
}

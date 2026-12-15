import clsx from "clsx";
import { AlertTriangle, ArrowRight, Check, FileText, Loader2, RotateCcw, Sparkles, UploadCloud, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Topbar } from "../components/Shell";
import { Badge, Button, Card, CardHeader, CountUp } from "../components/ui";
import { api, type IngestEvent, type RunReport, type Upload } from "../lib/api";
import { SOURCE_COLOR } from "../lib/colors";
import { plural } from "../lib/format";
import { useApi, useStore } from "../lib/store";

const STAGES = [
  { key: "Разбор выписки", label: "Разбор PDF", hint: "Операции, категории Сбера, остатки" },
  { key: "Автосверка", label: "Сверка с банком", hint: "Итоги и цепочка остатков" },
  { key: "Отсев дублей", label: "Отсев дублей", hint: "Только новые операции" },
  { key: "Явные правила", label: "Правила", hint: "Зарплата, кэшбэк, переводы" },
  { key: "Память правил", label: "Память", hint: "Продавцы, которых агент знает" },
  { key: "Категории банка", label: "Категории Сбера", hint: "Однозначные — без ИИ" },
  { key: "Связь возвратов", label: "Возвраты", hint: "Связь с исходной покупкой" },
  { key: "ИИ-категоризация", label: "ИИ", hint: "DeepSeek с подсказкой банка" },
  { key: "Вопросы человеку", label: "Вопросы вам", hint: "Только то, в чём агент не уверен" },
  { key: "Сохранение", label: "Сохранение", hint: "В базу и журнал" },
];

type StageState = { status: string; message: string; duration_ms: number };

const monthAgo = () => {
  const d = new Date();
  d.setDate(d.getDate() - 35);
  return d.toISOString().slice(0, 10);
};

export function UploadPage() {
  const { bump, go } = useStore();
  const [files, setFiles] = useState<File[]>([]);
  const [since, setSince] = useState(monthAgo);
  const [drag, setDrag] = useState(false);
  const [running, setRunning] = useState(false);
  const [stages, setStages] = useState<Record<string, StageState>>({});
  const [report, setReport] = useState<RunReport | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const history = useApi<Upload[]>("/api/uploads");

  const add = (list: FileList | null) => {
    const pdfs = [...(list ?? [])].filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (list?.length && !pdfs.length) toast.error("Нужен PDF-файл выписки");
    setFiles((cur) => [...cur, ...pdfs.filter((p) => !cur.some((c) => c.name === p.name))]);
  };

  const run = async () => {
    setRunning(true); setStages({}); setReport(null);
    try {
      await api.ingest(files, since, (e: IngestEvent) => {
        if (e.type === "stage") setStages((s) => ({ ...s, [e.stage]: { status: e.status, message: e.message, duration_ms: e.duration_ms } }));
        if (e.type === "done") setReport(e.report);
        if (e.type === "error") toast.error(e.message);
      });
      setFiles([]);
      bump();
      history.reload();
    } catch (e) {
      toast.error(String((e as Error).message));
    } finally {
      setRunning(false);
    }
  };

  const seen = STAGES.filter((s) => stages[s.key]);
  const started = running || report;

  return (
    <>
      <Topbar title="Загрузка выписки" subtitle="СберБанк Онлайн → «Выписки и справки» → «Выписка по счёту дебетовой карты» (PDF)" />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
        <div className="space-y-4 xl:col-span-3">
          <Card className="p-2">
            <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
              onClick={() => input.current?.click()}
              className={clsx("relative flex cursor-pointer flex-col items-center justify-center gap-4 overflow-hidden rounded-[16px] px-6 py-14 text-center transition-colors",
                drag ? "bg-accent/10" : "hover:bg-panel-2")}>
              <svg className="pointer-events-none absolute inset-0 size-full"><rect x="1" y="1" width="calc(100% - 2px)" height="calc(100% - 2px)" rx="15" fill="none"
                stroke={drag ? "var(--accent)" : "var(--border-strong)"} strokeWidth="1.5" className="drop-ring" /></svg>
              <motion.div animate={{ y: drag ? -6 : 0, scale: drag ? 1.08 : 1 }}
                className="flex size-16 items-center justify-center rounded-2xl bg-gradient-to-br from-accent to-violet-500 text-white shadow-xl shadow-accent/40">
                <UploadCloud size={28} />
              </motion.div>
              <div>
                <div className="text-[17px] font-semibold">Перетащите выписку сюда</div>
                <div className="mt-1 text-[13.5px] text-muted">или нажмите, чтобы выбрать файл · можно несколько</div>
              </div>
              <input ref={input} type="file" accept="application/pdf" multiple hidden onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
            </div>
            <AnimatePresence>
              {files.length > 0 && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <div className="space-y-1.5 p-3">
                    {files.map((f) => (
                      <div key={f.name} className="flex items-center gap-3 rounded-xl bg-panel-2 px-3 py-2.5">
                        <FileText size={18} className="text-accent" />
                        <span className="flex-1 truncate text-[13.5px] font-medium">{f.name}</span>
                        <span className="text-[12px] text-muted num">{(f.size / 1024).toFixed(0)} КБ</span>
                        <button onClick={() => setFiles(files.filter((x) => x !== f))} className="text-muted hover:text-fg cursor-pointer"><X size={16} /></button>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3">
              <label className="flex items-center gap-3 text-[13px] text-muted">
                Учитывать операции с
                <input type="date" value={since} onChange={(e) => setSince(e.target.value)}
                  className="h-9 rounded-lg border border-line bg-panel-2 px-2.5 text-[13px] text-fg outline-none focus:border-accent" />
              </label>
              <Button variant="primary" size="lg" disabled={!files.length || running} onClick={run}>
                {running ? <Loader2 size={18} className="animate-spin" /> : <Sparkles size={18} />}
                {running ? "Агент работает…" : "Обработать"}
              </Button>
            </div>
          </Card>

          <AnimatePresence>
            {report && <ReportCard report={report} onQuestions={() => go("questions")} />}
          </AnimatePresence>
        </div>

        <div className="xl:col-span-2">
          <Card className="h-full">
            <CardHeader title={started ? "Конвейер агента" : "Что сделает агент"} hint={started ? `${seen.length} из ${STAGES.length} этапов` : "Около секунды на выписку без ИИ"} />
            <ol className="relative p-5 pt-4">
              {STAGES.map((s, i) => {
                const st = stages[s.key];
                const state = !started ? "idle" : !st ? (running ? "wait" : "skip") : st.status;
                return (
                  <li key={s.key} className="relative flex gap-3 pb-4 last:pb-0">
                    {i < STAGES.length - 1 && <span className={clsx("absolute left-[13px] top-7 h-[calc(100%-20px)] w-px", st && st.status !== "running" ? "bg-accent/50" : "bg-line")} />}
                    <span className={clsx("relative z-10 flex size-[27px] shrink-0 items-center justify-center rounded-full border text-[11px] font-bold num transition-colors",
                      state === "ok" && "border-transparent bg-good text-white",
                      state === "warning" && "border-transparent bg-warn text-white",
                      state === "error" && "border-transparent bg-bad text-white",
                      state === "running" && "border-accent bg-accent/15 text-accent",
                      (state === "idle" || state === "wait" || state === "skip") && "border-line bg-panel-2 text-muted")}>
                      {state === "ok" ? <Check size={14} strokeWidth={3} /> : state === "running" ? <Loader2 size={13} className="animate-spin" /> :
                        state === "warning" || state === "error" ? <AlertTriangle size={13} /> : i + 1}
                    </span>
                    <div className={clsx("min-w-0 flex-1 pt-0.5", state === "skip" && "opacity-40")}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[13.5px] font-medium">{s.label}</span>
                        {st && st.status !== "running" && <span className="text-[11.5px] text-muted num">{st.duration_ms < 1000 ? `${st.duration_ms} мс` : `${(st.duration_ms / 1000).toFixed(1)} с`}</span>}
                      </div>
                      <div className="truncate text-[12px] text-muted">{st?.message || s.hint}</div>
                    </div>
                  </li>
                );
              })}
            </ol>
          </Card>
        </div>

        <Card className="xl:col-span-5">
          <CardHeader title="История загрузок" />
          <div className="overflow-x-auto p-2">
            <table className="w-full text-[13px]">
              <thead className="text-left text-[12px] text-muted"><tr>
                {["Когда", "Файл", "Период", "В файле", "Новых", "Сверка"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}
              </tr></thead>
              <tbody>
                {(history.data ?? []).map((u, i) => (
                  <tr key={i} className="border-t border-line">
                    <td className="px-3 py-2.5 num text-muted">{u.ts.slice(0, 16)}</td>
                    <td className="max-w-[260px] truncate px-3 py-2.5 font-medium">{u.file_name}</td>
                    <td className="px-3 py-2.5 num">{u.period || "—"}</td>
                    <td className="px-3 py-2.5 num">{u.ops_in_file}</td>
                    <td className="px-3 py-2.5 num">{u.ops_new}</td>
                    <td className="px-3 py-2.5">{u.reconciliation === "сошлось" ? <Badge tone="good">сошлось</Badge> :
                      <span title={u.explanation ?? ""}><Badge tone={u.reconciliation.startsWith("ошибка") ? "bad" : "warn"}><span className="max-w-[280px] truncate">{u.reconciliation}</span></Badge>
                      {u.explanation && <span className="mt-1 block max-w-[320px] truncate text-[12px] text-muted">{u.explanation}</span>}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {history.data?.length === 0 && <div className="py-6 text-center text-[13px] text-muted">Загрузок ещё не было</div>}
          </div>
        </Card>
      </div>
    </>
  );
}

function ReportCard({ report, onQuestions }: { report: RunReport; onQuestions: () => void }) {
  const f = report.files;
  const added = f.reduce((a, x) => a + x.ops_new, 0);
  const parts = [
    { label: "Правила", value: report.auto_rules - report.transfers, color: SOURCE_COLOR["правило"] },
    { label: "Переводы себе", value: report.transfers, color: "#64748b" },
    { label: "Память", value: report.from_memory, color: SOURCE_COLOR["память"] },
    { label: "Категории Сбера", value: report.by_bank, color: SOURCE_COLOR["банк"] },
    { label: "ИИ", value: report.by_ai, color: SOURCE_COLOR["ИИ"] },
  ].filter((p) => p.value > 0);
  const total = parts.reduce((a, p) => a + p.value, 0) || 1;
  return (
    <motion.div initial={{ opacity: 0, y: 16, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }} transition={{ type: "spring", bounce: 0.25 }}>
      <Card className="relative overflow-hidden p-6">
        <div className="pointer-events-none absolute -left-20 -top-20 size-64 rounded-full bg-good/20 blur-3xl" />
        <div className="relative">
          <div className="flex flex-wrap items-center gap-2">
            {f.map((x) => x.error ? <Badge key={x.file_name} tone="bad">{x.file_name}: {x.error}</Badge> :
              <Badge key={x.file_name} tone={x.reconciliation === "сошлось" ? "good" : "warn"}>{x.reconciliation === "сошлось" ? <Check size={12} /> : <AlertTriangle size={12} />} {x.file_name} · сверка {x.reconciliation}</Badge>)}
            {report.llm_error && <Badge tone="warn">ИИ недоступен — всё неясное ушло в вопросы</Badge>}
          </div>
          {f.filter((x) => x.explanation?.cause).map((x) => <Discrepancy key={x.file_name} runId={report.run_id} file={x} />)}
          <div className="mt-4 flex items-baseline gap-3">
            <CountUp value={added} format={(n) => String(Math.round(n))} className="text-[44px] font-bold leading-none tracking-tight" />
            <span className="text-[15px] text-muted">{plural(added, "новая операция", "новые операции", "новых операций")}</span>
          </div>
          {added > 0 && (
            <>
              <div className="mt-5 flex h-3 overflow-hidden rounded-full bg-panel-2">
                {parts.map((p, i) => (
                  <motion.div key={p.label} initial={{ width: 0 }} animate={{ width: `${(p.value / total) * 100}%` }}
                    transition={{ delay: 0.15 + i * 0.08, duration: 0.6, ease: [0.16, 1, 0.3, 1] }} style={{ background: p.color }} />
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5">
                {parts.map((p) => (
                  <span key={p.label} className="inline-flex items-center gap-2 text-[13px]">
                    <span className="size-2.5 rounded-full" style={{ background: p.color }} />
                    <span className="text-muted">{p.label}</span><b className="num">{p.value}</b>
                  </span>
                ))}
              </div>
            </>
          )}
          {report.questions > 0 ? (
            <Button variant="primary" className="mt-6" onClick={onQuestions}>
              Ответить на {report.questions} {plural(report.questions, "вопрос", "вопроса", "вопросов")} <ArrowRight size={16} />
            </Button>
          ) : added > 0 && <p className="mt-5 text-[14px] text-good">Всё разнесено без вопросов ✨</p>}
        </div>
      </Card>
    </motion.div>
  );
}


function Discrepancy({ runId, file }: { runId: string; file: RunReport["files"][number] }) {
  const { bump } = useStore();
  const [done, setDone] = useState<string | null>(null);
  const e = file.explanation;
  const decide = async (decision: "accept" | "reupload") => {
    await api.post(`/api/uploads/${runId}/reconciliation`, { file_name: file.file_name, decision });
    setDone(decision);
    bump();
    toast.success(decision === "accept" ? "Загрузка принята как есть, решение записано в журнал" : "Скачайте выписку заново и перетащите её сюда — дубли агент отсеет");
  };
  return (
    <div className="mt-4 rounded-xl border border-warn/40 bg-warn/10 p-4 text-[14px]">
      <div className="flex items-center gap-2 font-semibold"><AlertTriangle size={16} className="text-warn" /> Сверка не сошлась: {file.reconciliation}
        <Badge tone="warn">{e.source === "ИИ" ? "причину нашёл ИИ" : "по разрывам остатков"}</Badge></div>
      <p className="mt-2">{e.cause}</p>
      {e.where && <p className="mt-1 text-muted">Где искать: {e.where}</p>}
      <p className="mt-1 text-muted">Что сделать: {e.action}</p>
      {done ? <p className="mt-3 text-good"><Check size={14} className="inline" /> {done === "accept" ? "Принято как есть" : "Ждём новую выписку"}</p> : (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="primary" onClick={() => decide("reupload")}><RotateCcw size={15} /> Загружу заново</Button>
          <Button onClick={() => decide("accept")}>Принять как есть</Button>
        </div>
      )}
    </div>
  );
}

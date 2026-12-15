import clsx from "clsx";
import { ArrowUp, Bot, Loader2, Wrench } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Topbar } from "../components/Shell";
import { Card } from "../components/ui";
import { api } from "../lib/api";
import { useStore } from "../lib/store";

type Msg = { role: "user" | "assistant"; content: string; tools?: string[]; error?: boolean };

const SUGGEST = [
  "Сколько я потратил на кафе в прошлом месяце?",
  "Какие у меня регулярные списания?",
  "Где я больше всего трачу на продукты?",
  "Какие категории в зоне риска по лимитам?",
];

const TOOL_LABEL: Record<string, string> = { month_summary: "итоги месяца", find_transactions: "поиск операций", limits_status: "лимиты" };

/** Лёгкий markdown: **жирный**, списки, переносы. */
function Md({ text }: { text: string }) {
  const html = text
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/^#{1,3} (.+)$/gm, "<div class='mt-2 font-semibold'>$1</div>")
    .replace(/^[-*] (.+)$/gm, "<div class='flex gap-2'><span class='text-accent'>•</span><span>$1</span></div>")
    .replace(/\n/g, "<br/>").replace(/(<\/div>)<br\/>/g, "$1");
  return <div className="leading-relaxed" dangerouslySetInnerHTML={{ __html: html }} />;
}

export function Chat() {
  const { meta } = useStore();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });  // в новых браузерах возвращает Promise — не отдаём его React как cleanup
  }, [msgs, busy]);

  const send = async (q: string) => {
    if (!q.trim() || busy) return;
    const history = msgs.filter((m) => !m.error).map(({ role, content }) => ({ role, content }));
    setMsgs((m) => [...m, { role: "user", content: q }]);
    setText(""); setBusy(true);
    try {
      const r = await api.post<{ answer: string; tools: string[] }>("/api/chat", { history, question: q });
      setMsgs((m) => [...m, { role: "assistant", content: r.answer, tools: r.tools }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", content: (e as Error).message, error: true }]);
    } finally { setBusy(false); }
  };

  return (
    <>
      <Topbar title="Спросить агента" subtitle="Агент отвечает по вашим данным: сам вызывает поиск операций, итоги месяца и лимиты" />
      <Card className="mx-auto flex h-[calc(100vh-200px)] min-h-[480px] max-w-3xl flex-col overflow-hidden">
        <div className="flex-1 space-y-5 overflow-auto p-6 scroll-thin">
          {msgs.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="flex size-16 items-center justify-center rounded-3xl bg-gradient-to-br from-accent to-violet-500 text-white shadow-xl shadow-accent/40"><Bot size={30} /></div>
              <div className="mt-4 text-[18px] font-semibold">Что хотите узнать о деньгах?</div>
              <div className="mt-1 text-[13.5px] text-muted">{meta?.has_llm ? `Модель ${meta.model} · цифры только из ваших операций` : "Чат недоступен: нет ключа DeepSeek в .env"}</div>
              <div className="mt-6 grid w-full max-w-xl gap-2 sm:grid-cols-2">
                {SUGGEST.map((s) => (
                  <button key={s} onClick={() => send(s)} disabled={!meta?.has_llm}
                    className="rounded-2xl border border-line bg-panel-2 p-3 text-left text-[13.5px] transition-colors hover:border-accent/50 hover:bg-accent/5 disabled:opacity-40 cursor-pointer">{s}</button>
                ))}
              </div>
            </div>
          )}
          <AnimatePresence initial={false}>
            {msgs.map((m, i) => (
              <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={clsx("flex gap-3", m.role === "user" && "justify-end")}>
                {m.role === "assistant" && <div className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-accent"><Bot size={16} /></div>}
                <div className={clsx("max-w-[80%] rounded-2xl px-4 py-3 text-[14px]",
                  m.role === "user" ? "bg-gradient-to-br from-accent to-violet-500 text-white" : m.error ? "bg-bad/10 text-bad" : "bg-panel-2")}>
                  {m.role === "assistant" ? <Md text={m.content} /> : m.content}
                  {!!m.tools?.length && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-line pt-2">
                      {[...new Set(m.tools)].map((t) => <span key={t} className="inline-flex items-center gap-1 rounded-full bg-panel px-2 py-0.5 text-[11px] text-muted"><Wrench size={10} />{TOOL_LABEL[t] ?? t}</span>)}
                    </div>
                  )}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
          {busy && (
            <div className="flex items-center gap-3">
              <div className="flex size-8 items-center justify-center rounded-xl bg-accent/15 text-accent"><Loader2 size={16} className="animate-spin" /></div>
              <div className="flex gap-1">{[0, 1, 2].map((i) => <motion.span key={i} className="size-1.5 rounded-full bg-muted" animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: i * 0.15 }} />)}</div>
            </div>
          )}
          <div ref={end} />
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="border-t border-line p-3">
          <div className="flex items-center gap-2 rounded-2xl border border-line bg-panel-2 p-1.5 pl-4 focus-within:border-accent">
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Например: сколько ушло на такси в ноябре?" disabled={!meta?.has_llm}
              className="flex-1 bg-transparent text-[14px] outline-none placeholder:text-faint" />
            <button disabled={!text.trim() || busy} className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-accent to-violet-500 text-white disabled:opacity-30 cursor-pointer"><ArrowUp size={18} /></button>
          </div>
        </form>
      </Card>
    </>
  );
}

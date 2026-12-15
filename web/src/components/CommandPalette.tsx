import clsx from "clsx";
import { CornerDownLeft, Search } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Op } from "../lib/api";
import { rub } from "../lib/format";
import { useApi, useStore } from "../lib/store";
import { NAV } from "./Shell";
import { MerchantAvatar } from "./ui";

type Item = { key: string; label: string; hint: string; icon: React.ReactNode; run: () => void };

export function CommandPalette() {
  const { palette, setPalette, go, toggleTheme } = useStore();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const { data: ops } = useApi<Op[]>(palette ? "/api/operations" : null);

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(!palette); }
      if (e.key === "Escape") setPalette(false);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [palette, setPalette]);

  useEffect(() => { if (palette) { setQ(""); setSel(0); setTimeout(() => input.current?.focus(), 10); } }, [palette]);

  const merchants = useMemo(() => {
    const m = new Map<string, { total: number; n: number }>();
    for (const o of ops ?? []) {
      const v = m.get(o.merchant) ?? { total: 0, n: 0 };
      v.total += o.amount; v.n += 1; m.set(o.merchant, v);
    }
    return [...m.entries()].sort((a, b) => b[1].n - a[1].n);
  }, [ops]);

  const items: Item[] = useMemo(() => {
    const s = q.trim().toLowerCase();
    const close = (f: () => void) => () => { setPalette(false); f(); };
    const pages = NAV.filter((n) => !s || n.label.toLowerCase().includes(s)).map((n) => ({
      key: n.page, label: n.label, hint: n.hint, icon: <n.icon size={16} />, run: close(() => go(n.page)),
    }));
    const extra = !s || "тема".includes(s) ? [{ key: "theme", label: "Сменить тему", hint: "Светлая / тёмная", icon: <span className="text-[14px]">◐</span>, run: close(toggleTheme) }] : [];
    const ms = s.length >= 2 ? merchants.filter(([name]) => name.toLowerCase().includes(s)).slice(0, 6).map(([name, v]) => ({
      key: `m:${name}`, label: name, hint: `${v.n} операций · ${rub(v.total)}`, icon: <MerchantAvatar name={name} size={22} />,
      run: close(() => go("operations", { q: name })),
    })) : [];
    return [...ms, ...pages, ...extra];
  }, [q, merchants, go, setPalette, toggleTheme]);

  useEffect(() => setSel(0), [q]);

  return (
    <AnimatePresence>
      {palette && (
        <motion.div className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-4 pt-[14vh] backdrop-blur-sm"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setPalette(false)}>
          <motion.div className="card w-full max-w-xl overflow-hidden !bg-panel-solid" onClick={(e) => e.stopPropagation()}
            initial={{ y: -12, scale: 0.98 }} animate={{ y: 0, scale: 1 }} exit={{ y: -8, scale: 0.98 }} transition={{ type: "spring", bounce: 0.2, duration: 0.35 }}>
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search size={18} className="text-muted" />
              <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Раздел или продавец…"
                className="h-14 flex-1 bg-transparent text-[15px] outline-none placeholder:text-faint"
                onKeyDown={(e) => {
                  if (e.key === "ArrowDown") { e.preventDefault(); setSel((x) => Math.min(x + 1, items.length - 1)); }
                  if (e.key === "ArrowUp") { e.preventDefault(); setSel((x) => Math.max(x - 1, 0)); }
                  if (e.key === "Enter") items[sel]?.run();
                }} />
              <kbd>esc</kbd>
            </div>
            <div className="max-h-[52vh] overflow-auto p-2 scroll-thin">
              {items.length === 0 && <div className="px-3 py-8 text-center text-[13px] text-muted">Ничего не нашлось</div>}
              {items.map((it, i) => (
                <button key={it.key} onMouseEnter={() => setSel(i)} onClick={it.run}
                  className={clsx("flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left cursor-pointer", i === sel && "bg-panel-2")}>
                  <span className="flex size-7 items-center justify-center text-muted">{it.icon}</span>
                  <span className="flex-1">
                    <span className="block text-[14px] font-medium">{it.label}</span>
                    <span className="block text-[12px] text-muted">{it.hint}</span>
                  </span>
                  {i === sel && <CornerDownLeft size={14} className="text-muted" />}
                </button>
              ))}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

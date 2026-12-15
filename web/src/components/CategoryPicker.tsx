import clsx from "clsx";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useStore } from "../lib/store";
import { CategoryIcon } from "./ui";

/** Сетка всех категорий с поиском. income=true — показывает категории доходов. */
export function CategoryPicker({ value, onPick, income, extra = [] }: { value?: string; onPick: (c: string) => void; income?: boolean; extra?: string[] }) {
  const { meta } = useStore();
  const [q, setQ] = useState("");
  const all = useMemo(() => {
    const base = income ? meta?.income_categories ?? [] : meta?.categories ?? [];
    return [...new Set([...extra, ...base])];
  }, [meta, income, extra]);
  const list = all.filter((c) => c.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <div className="mb-2 flex h-9 items-center gap-2 rounded-xl border border-line bg-panel-2 px-3">
        <Search size={14} className="text-muted" />
        <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Найти категорию"
          className="flex-1 bg-transparent text-[13px] outline-none placeholder:text-faint"
          onKeyDown={(e) => { if (e.key === "Enter" && list[0]) onPick(list[0]); e.stopPropagation(); }} />
      </div>
      <div className="grid max-h-[280px] grid-cols-2 gap-1.5 overflow-auto pr-1 scroll-thin">
        {list.map((c) => (
          <button key={c} onClick={() => onPick(c)}
            className={clsx("flex items-center gap-2 rounded-xl border px-2 py-1.5 text-left text-[12.5px] font-medium transition-colors cursor-pointer",
              c === value ? "border-accent bg-accent/10" : "border-line hover:border-line-strong hover:bg-panel-2")}>
            <CategoryIcon category={c} size={26} />
            <span className="leading-tight">{c}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

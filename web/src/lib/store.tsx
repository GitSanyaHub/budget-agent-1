import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Meta } from "./api";

export type Page = "overview" | "upload" | "questions" | "operations" | "analytics" | "limits" | "chat" | "journal";
export const PAGES: Page[] = ["overview", "upload", "questions", "operations", "analytics", "limits", "chat", "journal"];

type Store = {
  page: Page; go: (p: Page, params?: Record<string, string>) => void; params: URLSearchParams;
  month: string; setMonth: (m: string) => void;
  meta: Meta | null; version: number; bump: () => void;
  dark: boolean; toggleTheme: () => void;
  palette: boolean; setPalette: (v: boolean) => void;
};

const Ctx = createContext<Store>(null!);

function parseHash(): [Page, URLSearchParams] {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  return [(PAGES as string[]).includes(path) ? (path as Page) : "overview", new URLSearchParams(query ?? "")];
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [[page, params], setRoute] = useState(parseHash);
  const [month, setMonth] = useState("");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [version, setVersion] = useState(0);
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  const [palette, setPalette] = useState(false);

  useEffect(() => {
    const on = () => setRoute(parseHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  useEffect(() => {
    api.get<Meta>("/api/meta").then((m) => {
      setMeta(m);
      setMonth((cur) => (cur && m.months.includes(cur) ? cur : m.months.at(-1) ?? ""));
    }).catch(() => setMeta(null));
  }, [version]);

  const go = useCallback((p: Page, q?: Record<string, string>) => {
    const qs = q ? `?${new URLSearchParams(q)}` : "";
    location.hash = `/${p}${qs}`;
  }, []);
  const bump = useCallback(() => setVersion((v) => v + 1), []);
  const toggleTheme = useCallback(() => {
    setDark((d) => {
      document.documentElement.classList.toggle("dark", !d);
      localStorage.setItem("theme", d ? "light" : "dark");
      return !d;
    });
  }, []);

  return (
    <Ctx.Provider value={{ page, go, params, month, setMonth, meta, version, bump, dark, toggleTheme, palette, setPalette }}>
      {children}
    </Ctx.Provider>
  );
}

export const useStore = () => useContext(Ctx);

export function useApi<T>(url: string | null) {
  const { version } = useStore();
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!url) return;
    let alive = true;
    setState((s) => ({ ...s, loading: true }));
    api.get<T>(url)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((e) => alive && setState((s) => ({ data: s.data, error: String(e.message ?? e), loading: false })));
    return () => { alive = false; };
  }, [url, version, tick]);
  return { ...state, reload: () => setTick((t) => t + 1) };
}

/** Цвета текущей темы для графиков (ECharts не понимает CSS-переменные). */
export function useChartTheme() {
  const { dark } = useStore();
  return dark
    ? { text: "#eef0f6", muted: "#8b90a3", faint: "#5b6072", grid: "rgba(255,255,255,0.06)", panel: "#14161e", tooltip: "rgba(20,22,30,0.96)", border: "rgba(255,255,255,0.1)", accent: "#818cf8", accent2: "#34d399", empty: "rgba(255,255,255,0.035)" }
    : { text: "#0f172a", muted: "#64748b", faint: "#94a3b8", grid: "rgba(15,23,42,0.06)", panel: "#ffffff", tooltip: "rgba(255,255,255,0.98)", border: "rgba(15,23,42,0.1)", accent: "#6366f1", accent2: "#10b981", empty: "rgba(15,23,42,0.04)" };
}
export type ChartTheme = ReturnType<typeof useChartTheme>;

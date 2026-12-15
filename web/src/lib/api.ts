export type Meta = {
  categories: string[]; income_categories: string[]; op_types: string[]; months: string[];
  open_questions: number; operations: number; storage: string; db: string; model: string;
  has_llm: boolean; today: string;
};

export type Op = {
  id: string; date: string; amount: number; merchant: string; description: string; bank_category: string;
  category: string; op_type: string; source: string; confidence: number | null; status: string; month: string;
  account?: string;
};

export type CategoryRow = { category: string; spent: number; prev: number; limit: number | null; count: number };
export type MerchantRow = { merchant: string; spent: number; count: number; category: string };
export type LimitStatus = {
  "Категория": string; "Лимит": number; "Потрачено": number; "Использовано": number; "Прогноз": number;
  "Можно в день": number; "Статус": string;
};
export type Upload = {
  ts: string; run_id: string; bank: string; file_name: string; period: string; ops_in_file: number;
  ops_new: number; reconciliation: string; difference: number; explanation?: string | null;
};

export type Overview = {
  month: string; prev_month: string; days: number; income: number; spent: number; savings_rate: number | null;
  prev_income: number; prev_spent: number; prev_savings_rate: number | null; operations: number;
  own_transfers: number; daily: number[]; prev_daily: number[]; categories: CategoryRow[];
  top_merchants: MerchantRow[]; recent: Op[]; limits: LimitStatus[]; last_upload: Upload | null;
};

export type Analytics = {
  month: string;
  monthly: { months: string[]; income: number[]; series: { category: string; values: number[] }[] };
  sankey: { nodes: { name: string; kind: string }[]; links: { source: string; target: string; value: number }[] };
  calendar: { start: string; end: string; days: [string, number][] };
  heat: [number, number, number][];
  top_merchants: MerchantRow[];
};

export type Question = {
  id: string; merchant: string; tx_count: number; sample: string; options: string[]; status: string;
  ai_guess: string; created_at: string; total: number; bank_category: string;
  examples: { date: string; amount: number; description: string }[];
};

export type JournalRow = {
  ts: string; run_id: string; stage: string; status: string; message: string; duration_ms: number; tokens: number;
};

export type RunReport = {
  run_id: string;
  files: { file_name: string; bank: string; ops_in_file: number; ops_new: number; reconciliation: string; details: string[]; error: string;
    explanation: { cause?: string; action?: string; where?: string; source?: string } }[];
  auto_rules: number; transfers: number; from_memory: number; by_bank: number; by_ai: number; questions: number;
  llm_error: string; tokens: number;
};

export type IngestEvent =
  | ({ type: "stage" } & JournalRow)
  | { type: "done"; report: RunReport }
  | { type: "error"; message: string };

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const j = await r.json();
      msg = j.detail ?? msg;
    } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  get: <T,>(url: string) => fetch(url).then((r) => handle<T>(r)),
  post: <T,>(url: string, body: unknown, method = "POST") =>
    fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => handle<T>(r)),

  async ingest(files: File[], since: string, onEvent: (e: IngestEvent) => void) {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("since", since);
    const r = await fetch("/api/ingest", { method: "POST", body: fd });
    if (!r.ok || !r.body) return handle(r);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i).trim();
        buf = buf.slice(i + 2);
        if (chunk.startsWith("data:")) onEvent(JSON.parse(chunk.slice(5)));
      }
    }
  },
};

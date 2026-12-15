const rubFmt = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const rub2Fmt = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const rub = (x: number | null | undefined) => `${rubFmt.format(Math.round(x ?? 0))} ₽`;
export const rub2 = (x: number) => `${rub2Fmt.format(x)} ₽`;
export const signed = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${rub2Fmt.format(Math.abs(x))} ₽`;
export const compact = (x: number) =>
  Math.abs(x) >= 1e6 ? `${(x / 1e6).toFixed(1).replace(".", ",")} млн` : Math.abs(x) >= 1e3 ? `${Math.round(x / 1e3)} тыс` : `${Math.round(x)}`;
export const pct = (x: number | null | undefined, digits = 0) => (x == null ? "—" : `${(x * 100).toFixed(digits).replace(".", ",")} %`);

const MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
const MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
const MONTHS_PREP = ["январе", "феврале", "марте", "апреле", "мае", "июне", "июле", "августе", "сентябре", "октябре", "ноябре", "декабре"];
export const MONTHS_SHORT = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
export const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export const monthName = (m: string) => MONTHS[Number(m.slice(5, 7)) - 1] ?? m;
export const monthLabel = (m: string) => `${monthName(m)} ${m.slice(0, 4)}`;
export const monthIn = (m: string) => `в ${MONTHS_PREP[Number(m.slice(5, 7)) - 1]}`;
export const monthShort = (m: string) => `${MONTHS_SHORT[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;

export function dayLabel(date: string) {
  const d = new Date(date.replace(" ", "T"));
  const today = new Date();
  const y = new Date(today);
  y.setDate(today.getDate() - 1);
  const same = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  if (same(d, today)) return "Сегодня";
  if (same(d, y)) return "Вчера";
  const wd = d.toLocaleDateString("ru-RU", { weekday: "long" });
  return `${d.getDate()} ${MONTHS_GEN[d.getMonth()]}${d.getFullYear() !== today.getFullYear() ? ` ${d.getFullYear()}` : ""}, ${wd}`;
}
export const timeOf = (date: string) => date.slice(11, 16);
export const shortDate = (date: string) => `${Number(date.slice(8, 10))} ${MONTHS_SHORT[Number(date.slice(5, 7)) - 1]}`;

export function plural(n: number, one: string, few: string, many: string) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b > 1 && b < 5) return few;
  if (b === 1) return one;
  return many;
}

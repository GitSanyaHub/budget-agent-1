import {
  ShoppingBasket, Coffee, TramFront, CarTaxiFront, Wifi, Repeat, Home, HeartPulse, Sparkles, Shirt,
  Package, Ticket, GraduationCap, Gift, Plane, Users, Landmark, CreditCard, Banknote, CircleHelp,
  Wallet, HandCoins, Inbox, Percent, PiggyBank, ArrowLeftRight, Undo2, type LucideIcon,
} from "lucide-react";

type Cat = { color: string; icon: LucideIcon };

export const CATS: Record<string, Cat> = {
  "Продукты": { color: "#34d399", icon: ShoppingBasket },
  "Кафе и рестораны": { color: "#fb923c", icon: Coffee },
  "Транспорт": { color: "#38bdf8", icon: TramFront },
  "Такси": { color: "#facc15", icon: CarTaxiFront },
  "Связь и интернет": { color: "#22d3ee", icon: Wifi },
  "Подписки и сервисы": { color: "#a78bfa", icon: Repeat },
  "Жильё и ЖКХ": { color: "#94a3b8", icon: Home },
  "Здоровье": { color: "#f472b6", icon: HeartPulse },
  "Красота и уход": { color: "#e879f9", icon: Sparkles },
  "Одежда и обувь": { color: "#c084fc", icon: Shirt },
  "Покупки и маркетплейсы": { color: "#818cf8", icon: Package },
  "Досуг и развлечения": { color: "#f87171", icon: Ticket },
  "Образование": { color: "#2dd4bf", icon: GraduationCap },
  "Подарки и благотворительность": { color: "#fda4af", icon: Gift },
  "Путешествия": { color: "#60a5fa", icon: Plane },
  "Переводы людям": { color: "#fbbf24", icon: Users },
  "Банковские услуги": { color: "#a1a1aa", icon: Landmark },
  "Кредиты": { color: "#f43f5e", icon: CreditCard },
  "Снятие наличных": { color: "#a3e635", icon: Banknote },
  "Прочее": { color: "#71717a", icon: CircleHelp },
  "Остальное": { color: "#52525b", icon: CircleHelp },
  "На разборе": { color: "#fb7185", icon: Inbox },
  "Зарплата": { color: "#10b981", icon: Wallet },
  "Переводы от людей": { color: "#14b8a6", icon: HandCoins },
  "Проценты и кэшбэк": { color: "#84cc16", icon: Percent },
  "Прочие доходы": { color: "#22c55e", icon: PiggyBank },
  "Перевод себе": { color: "#64748b", icon: ArrowLeftRight },
  "Возврат": { color: "#0ea5e9", icon: Undo2 },
};

export const catColor = (c: string) => CATS[c]?.color ?? hashColor(c);
export const catIcon = (c: string): LucideIcon => CATS[c]?.icon ?? CircleHelp;

export function hashColor(s: string) {
  let h = 0;
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return `hsl(${h % 360} 70% 62%)`;
}

export const SOURCE_LABEL: Record<string, string> = {
  "правило": "Правило", "банк": "Категория Сбера", "память": "Память", "ИИ": "ИИ", "человек": "Вы",
};
export const SOURCE_COLOR: Record<string, string> = {
  "правило": "#38bdf8", "банк": "#34d399", "память": "#a78bfa", "ИИ": "#f472b6", "человек": "#fbbf24",
};

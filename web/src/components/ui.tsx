import clsx from "clsx";
import { animate, motion, useMotionValue, useTransform } from "motion/react";
import { useEffect, type ButtonHTMLAttributes, type ReactNode } from "react";
import { catColor, catIcon, hashColor } from "../lib/colors";

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx("card", className)} {...rest}>{children}</div>;
}

export function CardHeader({ title, hint, right }: { title: ReactNode; hint?: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 px-5 pt-5">
      <div>
        <h3 className="text-[15px] font-semibold tracking-tight">{title}</h3>
        {hint && <p className="mt-0.5 text-[13px] text-muted">{hint}</p>}
      </div>
      {right}
    </div>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "soft"; size?: "sm" | "md" | "lg" };
export function Button({ variant = "soft", size = "md", className, ...rest }: BtnProps) {
  return (
    <button
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all active:scale-[0.97] disabled:pointer-events-none disabled:opacity-40 cursor-pointer",
        size === "sm" && "h-8 px-3 text-[13px]",
        size === "md" && "h-10 px-4 text-sm",
        size === "lg" && "h-12 px-6 text-[15px]",
        variant === "primary" && "bg-gradient-to-br from-accent to-violet-500 text-white shadow-[0_8px_24px_-8px] shadow-accent/60 hover:brightness-110",
        variant === "soft" && "border border-line bg-panel-2 hover:border-line-strong hover:bg-panel",
        variant === "ghost" && "text-muted hover:bg-panel-2 hover:text-fg",
        className,
      )}
      {...rest}
    />
  );
}

export function CountUp({ value, format, className }: { value: number; format: (n: number) => string; className?: string }) {
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => format(v));
  useEffect(() => {
    const c = animate(mv, value, { duration: 0.9, ease: [0.16, 1, 0.3, 1] });
    return () => c.stop();
  }, [value, mv]);
  return <motion.span className={clsx("num", className)}>{text}</motion.span>;
}

export function Delta({ value, inverse, suffix = "" }: { value: number | null; inverse?: boolean; suffix?: string }) {
  if (value == null || !isFinite(value)) return null;
  const good = inverse ? value < 0 : value > 0;
  const flat = Math.abs(value) < 0.005;
  return (
    <span className={clsx("num inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[12px] font-medium",
      flat ? "bg-panel-2 text-muted" : good ? "bg-good/12 text-good" : "bg-bad/12 text-bad")}>
      {flat ? "≈" : value > 0 ? "↑" : "↓"} {Math.abs(value * 100).toFixed(0)} %{suffix}
    </span>
  );
}

export function CategoryIcon({ category, size = 36, className }: { category: string; size?: number; className?: string }) {
  const Icon = catIcon(category);
  const color = catColor(category);
  return (
    <span className={clsx("inline-flex shrink-0 items-center justify-center rounded-xl", className)}
      style={{ width: size, height: size, background: `color-mix(in srgb, ${color} 16%, transparent)`, color }}>
      <Icon size={size * 0.5} strokeWidth={2.2} />
    </span>
  );
}

export function MerchantAvatar({ name, size = 36 }: { name: string; size?: number }) {
  const clean = name.replace(/^ПЕРЕВОД:\s*/, "").trim();
  const letters = clean.split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  const color = hashColor(clean);
  return (
    <span className="inline-flex shrink-0 items-center justify-center rounded-xl text-[12px] font-bold"
      style={{ width: size, height: size, background: `color-mix(in srgb, ${color} 18%, transparent)`, color }}>
      {letters}
    </span>
  );
}

export function Chip({ children, color, active, onClick, className }: { children: ReactNode; color?: string; active?: boolean; onClick?: () => void; className?: string }) {
  return (
    <button type="button" onClick={onClick}
      className={clsx("inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 text-[12.5px] font-medium transition-colors",
        onClick && "cursor-pointer",
        active ? "border-transparent bg-fg text-bg" : "border-line bg-panel-2 text-muted hover:text-fg hover:border-line-strong", className)}>
      {color && <span className="size-2 rounded-full" style={{ background: color }} />}
      {children}
    </button>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "good" | "warn" | "bad" | "accent" }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11.5px] font-semibold",
      tone === "neutral" && "bg-panel-2 text-muted",
      tone === "good" && "bg-good/14 text-good",
      tone === "warn" && "bg-warn/14 text-warn",
      tone === "bad" && "bg-bad/14 text-bad",
      tone === "accent" && "bg-accent/14 text-accent")}>
      {children}
    </span>
  );
}

export function Progress({ value, color, marker, height = 6 }: { value: number; color: string; marker?: number; height?: number }) {
  return (
    <div className="relative w-full overflow-hidden rounded-full bg-panel-2" style={{ height }}>
      <motion.div className="h-full rounded-full" style={{ background: color }}
        initial={{ width: 0 }} animate={{ width: `${Math.min(value, 1) * 100}%` }} transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }} />
      {marker != null && marker > 0 && (
        <div className="absolute top-0 h-full w-0.5 bg-fg/60" style={{ left: `${Math.min(marker, 1) * 100}%` }} />
      )}
    </div>
  );
}

export function Ring({ value, size = 64, stroke = 7, color = "var(--accent-2)", children }: { value: number; size?: number; stroke?: number; color?: string; children?: ReactNode }) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r;
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--panel-2)" strokeWidth={stroke} />
        <motion.circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={c} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - Math.max(0, Math.min(value, 1))) }}
          transition={{ duration: 1, ease: [0.16, 1, 0.3, 1] }} />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center">{children}</div>
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("skeleton", className)} />;
}

export function Empty({ icon, title, text, action }: { icon: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      <div className="flex size-14 items-center justify-center rounded-2xl bg-panel-2 text-muted">{icon}</div>
      <div className="text-[15px] font-semibold">{title}</div>
      {text && <p className="max-w-sm text-[13.5px] text-muted">{text}</p>}
      {action}
    </div>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-xl border border-line bg-panel-2 p-0.5">
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={clsx("relative h-8 rounded-[10px] px-3 text-[13px] font-medium transition-colors cursor-pointer", value === o.value ? "text-fg" : "text-muted hover:text-fg")}>
          {value === o.value && <motion.span layoutId={`seg-${options.map((x) => x.value).join()}`} className="absolute inset-0 rounded-[10px] bg-panel-solid shadow-card" transition={{ type: "spring", bounce: 0.2, duration: 0.4 }} />}
          <span className="relative">{o.label}</span>
        </button>
      ))}
    </div>
  );
}

export const fadeUp = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.45, ease: [0.16, 1, 0.3, 1] as const },
};

export function Stagger({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div className={className} initial="hidden" animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.05 } } }}>
      {children}
    </motion.div>
  );
}
export const item = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.16, 1, 0.3, 1] as const } },
};

/** Shared UI primitives — Linear/Vercel quality. */
import { ReactNode, ButtonHTMLAttributes, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

// ── Button ──────────────────────────────────────────────────────

type BtnVariant = "primary" | "secondary" | "ghost" | "danger";
type BtnSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: BtnVariant;
  size?: BtnSize;
  loading?: boolean;
  icon?: ReactNode;
}

const SIZE: Record<BtnSize, string> = {
  sm: "h-7 px-2.5 text-[12px]",
  md: "h-9 px-3.5 text-[13px]",
  lg: "h-10 px-5 text-sm",
};

export function Button({
  variant = "secondary",
  size = "md",
  loading,
  icon,
  children,
  className = "",
  disabled,
  ...rest
}: ButtonProps) {
  const base = "inline-flex items-center justify-center gap-2 font-medium rounded-lg transition-all disabled:opacity-50 disabled:cursor-not-allowed select-none";
  const variants: Record<BtnVariant, string> = {
    primary: "btn-primary",
    secondary: "btn-secondary",
    ghost: "btn-ghost",
    danger: "bg-rose-500/10 text-rose-400 ring-1 ring-inset ring-rose-500/20 hover:bg-rose-500/20",
  };
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`${base} ${SIZE[size]} ${variants[variant]} ${className}`}
    >
      {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : icon}
      {children}
    </button>
  );
}

// ── Card / Surface ──────────────────────────────────────────────

export function Card({
  children,
  className = "",
  hover = false,
}: {
  children: ReactNode;
  className?: string;
  hover?: boolean;
}) {
  return (
    <div
      className={`surface ${hover ? "surface-hover cursor-pointer" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

// ── Badge / Pill ────────────────────────────────────────────────

type BadgeTone = "default" | "violet" | "emerald" | "amber" | "rose" | "blue";

const BADGE_TONE: Record<BadgeTone, string> = {
  default: "bg-white/[0.04] text-zinc-400 ring-white/[0.08]",
  violet: "bg-violet-500/10 text-violet-300 ring-violet-500/20",
  emerald: "bg-emerald-500/10 text-emerald-400 ring-emerald-500/20",
  amber: "bg-amber-500/10 text-amber-400 ring-amber-500/20",
  rose: "bg-rose-500/10 text-rose-400 ring-rose-500/20",
  blue: "bg-blue-500/10 text-blue-400 ring-blue-500/20",
};

export function Badge({
  children,
  tone = "default",
  dot,
  className = "",
}: {
  children: ReactNode;
  tone?: BadgeTone;
  dot?: boolean;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 h-5 rounded-md text-[11px] font-medium ring-1 ring-inset ${BADGE_TONE[tone]} ${className}`}
    >
      {dot && (
        <span
          className={`dot ${
            tone === "emerald" ? "bg-emerald-400" :
            tone === "amber" ? "bg-amber-400" :
            tone === "rose" ? "bg-rose-400" :
            tone === "violet" ? "bg-violet-400" :
            tone === "blue" ? "bg-blue-400" : "bg-zinc-400"
          }`}
        />
      )}
      {children}
    </span>
  );
}

// ── Status Pill ─────────────────────────────────────────────────

export function StatusPill({ status }: { status: string }) {
  const map: Record<string, { tone: BadgeTone; label: string; animate?: boolean }> = {
    draft: { tone: "default", label: "Draft" },
    running: { tone: "blue", label: "Running", animate: true },
    done: { tone: "emerald", label: "Done" },
    error: { tone: "rose", label: "Failed" },
    cancelled: { tone: "amber", label: "Cancelled" },
    queued: { tone: "default", label: "Queued" },
  };
  const s = map[status] ?? map.draft;
  return (
    <Badge tone={s.tone} className={s.animate ? "animate-pulse" : ""}>
      {s.animate && (
        <span className="relative flex h-1.5 w-1.5 mr-0.5">
          <span className="absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75 animate-pulse-ring" />
          <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-blue-400" />
        </span>
      )}
      {!s.animate && <span className={`dot bg-current opacity-80`} />}
      {s.label}
    </Badge>
  );
}

// ── Empty State ─────────────────────────────────────────────────

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-16 px-6 text-center">
      <div className="relative mb-4">
        <div className="absolute inset-0 bg-violet-500/10 blur-2xl rounded-full" />
        <div className="relative inline-flex p-4 rounded-2xl bg-white/[0.03] ring-1 ring-white/[0.06] text-zinc-400">
          {icon}
        </div>
      </div>
      <h3 className="text-base font-semibold text-zinc-100">{title}</h3>
      {description && (
        <p className="text-sm text-zinc-500 mt-1 max-w-md text-balance">
          {description}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

// ── Section header ──────────────────────────────────────────────

export function SectionHeader({
  title,
  description,
  action,
}: {
  title: ReactNode;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between mb-4">
      <div>
        <h2 className="text-[15px] font-semibold text-zinc-100 tracking-tight">
          {title}
        </h2>
        {description && (
          <p className="text-[13px] text-zinc-500 mt-0.5">{description}</p>
        )}
      </div>
      {action}
    </div>
  );
}

// ── Skeleton ────────────────────────────────────────────────────

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} />;
}

// ── Stat ────────────────────────────────────────────────────────

export function Stat({
  label,
  value,
  delta,
  icon,
  loading,
}: {
  label: string;
  value: ReactNode;
  delta?: { value: string; positive?: boolean };
  icon?: ReactNode;
  loading?: boolean;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between">
        <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
          {label}
        </div>
        {icon && <div className="text-zinc-600">{icon}</div>}
      </div>
      {loading ? (
        <Skeleton className="h-8 w-24 mt-2" />
      ) : (
        <div className="mt-1 text-2xl font-semibold text-zinc-100 tnum tracking-tight">
          {value}
        </div>
      )}
      {delta && (
        <div
          className={`mt-1 text-[12px] font-medium ${
            delta.positive ? "text-emerald-400" : "text-rose-400"
          }`}
        >
          {delta.positive ? "↑" : "↓"} {delta.value}
        </div>
      )}
    </Card>
  );
}

// ── Toast system ────────────────────────────────────────────────

type Toast = { id: number; title: string; description?: string; tone?: BadgeTone };
let toasts: Toast[] = [];
let listeners: Array<(t: Toast[]) => void> = [];
let nextId = 1;

export function toast(t: Omit<Toast, "id">) {
  const id = nextId++;
  toasts = [...toasts, { ...t, id }];
  listeners.forEach((l) => l(toasts));
  setTimeout(() => {
    toasts = toasts.filter((x) => x.id !== id);
    listeners.forEach((l) => l(toasts));
  }, 4000);
}

export function ToastViewport() {
  const [items, setItems] = useState<Toast[]>([]);
  useEffect(() => {
    listeners.push(setItems);
    return () => {
      listeners = listeners.filter((l) => l !== setItems);
    };
  }, []);
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
      {items.map((t) => (
        <div
          key={t.id}
          className="glass-strong rounded-xl px-4 py-3 shadow-2xl pointer-events-auto min-w-[280px] animate-in"
        >
          <div className="flex items-start gap-2">
            <span
              className={`dot mt-1.5 ${
                t.tone === "rose" ? "bg-rose-400" :
                t.tone === "emerald" ? "bg-emerald-400" :
                t.tone === "amber" ? "bg-amber-400" :
                "bg-violet-400"
              }`}
            />
            <div>
              <div className="text-[13px] font-medium text-zinc-100">{t.title}</div>
              {t.description && (
                <div className="text-[12px] text-zinc-400 mt-0.5">
                  {t.description}
                </div>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Tabs ────────────────────────────────────────────────────────

export function Tabs({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: { id: string; label: string; count?: number }[];
}) {
  return (
    <div className="inline-flex p-1 bg-white/[0.02] ring-1 ring-inset ring-white/[0.06] rounded-lg">
      {options.map((opt) => (
        <button
          key={opt.id}
          onClick={() => onChange(opt.id)}
          className={`px-3 h-7 rounded-md text-[12px] font-medium transition-all flex items-center gap-1.5 ${
            value === opt.id
              ? "bg-white/[0.06] text-zinc-100 shadow-sm"
              : "text-zinc-500 hover:text-zinc-300"
          }`}
        >
          {opt.label}
          {opt.count !== undefined && (
            <span className="text-zinc-600 tnum">{opt.count}</span>
          )}
        </button>
      ))}
    </div>
  );
}

// ── Progress bar ────────────────────────────────────────────────

export function Progress({ value }: { value: number }) {
  return (
    <div className="h-1 w-full bg-white/[0.04] rounded-full overflow-hidden">
      <div
        className="h-full bg-gradient-to-r from-violet-500 to-violet-400 rounded-full transition-all duration-500"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  );
}

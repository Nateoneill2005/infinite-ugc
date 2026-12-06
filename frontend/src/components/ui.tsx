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
  default: "bg-zinc-100 text-zinc-600 ring-zinc-200",
  violet: "bg-zinc-100 text-zinc-700 ring-zinc-200",
  emerald: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  amber: "bg-amber-50 text-amber-700 ring-amber-200",
  rose: "bg-rose-50 text-rose-700 ring-rose-200",
  blue: "bg-blue-50 text-blue-700 ring-blue-200",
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
            tone === "violet" ? "bg-zinc-600" :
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
        <div className="relative inline-flex rounded-2xl border border-zinc-200 bg-zinc-50 p-4 text-zinc-500">
          {icon}
        </div>
      </div>
      <h3 className="text-base font-semibold text-zinc-900">{title}</h3>
      {description && (
        <p className="text-sm text-zinc-600 mt-1 max-w-md text-balance">
          {description}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

// ── Page header (top-level) ─────────────────────────────────────

export function PageHeader({
  title,
  description,
  icon,
  action,
}: {
  title: string;
  description?: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 mb-6">
      <div className="flex items-start gap-3">
        {icon && (
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-700">
            {icon}
          </div>
        )}
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            {title}
          </h1>
          {description && (
            <p className="text-[13px] text-zinc-600 mt-0.5">{description}</p>
          )}
        </div>
      </div>
      {action}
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
        <h2 className="text-[15px] font-semibold text-zinc-900 tracking-tight">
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
        <div className="mt-1 text-2xl font-semibold text-zinc-900 tnum tracking-tight">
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
          className="glass-strong rounded-xl px-4 py-3 pointer-events-auto min-w-[280px] animate-in"
        >
          <div className="flex items-start gap-2">
            <span
              className={`dot mt-1.5 ${
                t.tone === "rose" ? "bg-rose-500" :
                t.tone === "emerald" ? "bg-emerald-500" :
                t.tone === "amber" ? "bg-amber-500" :
                "bg-zinc-900"
              }`}
            />
            <div>
              <div className="text-[13px] font-medium text-zinc-900">{t.title}</div>
              {t.description && (
                <div className="text-[12px] text-zinc-600 mt-0.5">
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
    <div className="inline-flex rounded-lg border border-zinc-200 bg-zinc-50 p-1">
      {options.map((opt) => (
        <button
          key={opt.id}
          onClick={() => onChange(opt.id)}
          className={`px-3 h-7 rounded-md text-[12px] font-medium transition-all flex items-center gap-1.5 ${
            value === opt.id
              ? "bg-white text-zinc-900 shadow-sm"
              : "text-zinc-600 hover:text-zinc-900"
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
    <div className="h-1 w-full bg-zinc-100 rounded-full overflow-hidden">
      <div
        className="h-full bg-zinc-900 rounded-full transition-all duration-500"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  );
}

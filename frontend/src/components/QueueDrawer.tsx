/** Live queue drawer — bottom panel showing all active renders. */
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ChevronUp,
  ChevronDown,
  Loader2,
  CheckCircle2,
  XCircle,
  Activity,
  X,
} from "lucide-react";
import { episodes as api, type Episode } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { Progress, StatusPill } from "./ui";

const STORAGE_HIDDEN = "drama_queue_drawer_hidden";
const STORAGE_COLLAPSED = "drama_queue_drawer_collapsed";

function readHidden(): boolean {
  try {
    return localStorage.getItem(STORAGE_HIDDEN) === "1";
  } catch {
    return false;
  }
}

function readCollapsed(): boolean {
  try {
    const v = localStorage.getItem(STORAGE_COLLAPSED);
    if (v === null) return true;
    return v === "1";
  } catch {
    return true;
  }
}

export function QueueDrawer() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const isStudio = pathname.startsWith("/studio");
  const [hidden, setHidden] = useState(readHidden);
  const [expanded, setExpanded] = useState(() => !readCollapsed());
  const [eps, setEps] = useState<Episode[]>([]);

  const anchorClass = isStudio
    ? "pointer-events-none fixed top-[4.75rem] right-4 z-30"
    : "pointer-events-none fixed bottom-4 right-4 z-30";

  useAuthPoll(async () => {
    const list = await api.list();
    setEps(list);
  }, 3000, !!user);

  const active = eps.filter((e) => e.status === "running" || e.status === "queued");
  const recent = eps
    .filter((e) => ["done", "error", "failed", "cancelled"].includes(e.status))
    .slice(0, 10);

  if (active.length === 0 && recent.length === 0) return null;

  function persistHidden(next: boolean) {
    try {
      if (next) localStorage.setItem(STORAGE_HIDDEN, "1");
      else localStorage.removeItem(STORAGE_HIDDEN);
    } catch {}
  }

  function persistCollapsed(next: boolean) {
    try {
      if (next) localStorage.setItem(STORAGE_COLLAPSED, "1");
      else localStorage.removeItem(STORAGE_COLLAPSED);
    } catch {}
  }

  function hide() {
    setHidden(true);
    setExpanded(false);
    persistHidden(true);
    persistCollapsed(true);
  }

  function show() {
    setHidden(false);
    setExpanded(true);
    persistHidden(false);
    persistCollapsed(false);
  }

  function toggleExpanded() {
    const next = !expanded;
    setExpanded(next);
    persistCollapsed(!next);
  }

  const pillLabel =
    active.length > 0
      ? `${active.length} rendering`
      : recent.length > 0
        ? "Render queue"
        : "Queue";

  if (hidden || !expanded) {
    return (
      <div className={anchorClass}>
        <button
          type="button"
          onClick={() => (hidden ? show() : toggleExpanded())}
          className="pointer-events-auto glass-strong flex items-center gap-2 rounded-full px-3 py-2 shadow-sm transition hover:bg-zinc-50"
          title={hidden ? "Show render queue" : "Expand render queue"}
        >
          <Activity className="h-3.5 w-3.5 shrink-0 text-[#1e40af]" />
          <span className="text-[11px] font-medium text-zinc-700">{pillLabel}</span>
          {active.length > 0 && (
            <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[#1e40af] px-1 text-[10px] font-medium text-white tnum">
              {active.length}
            </span>
          )}
          {!hidden && <ChevronUp className="h-3.5 w-3.5 text-zinc-500" />}
        </button>
      </div>
    );
  }

  return (
    <div className={anchorClass}>
      <div className="pointer-events-auto glass-strong max-w-md overflow-hidden rounded-xl shadow-lg">
        <div className="flex h-10 items-center gap-2 px-3">
          <button
            type="button"
            onClick={toggleExpanded}
            className="flex min-w-0 flex-1 items-center gap-2 transition hover:opacity-80"
          >
            <Activity className="h-3.5 w-3.5 shrink-0 text-[#1e40af]" />
            <span className="truncate text-[12px] font-medium text-zinc-900">
              Render Queue
            </span>
            {active.length > 0 && (
              <span className="inline-flex h-4 shrink-0 items-center rounded-full bg-zinc-100 px-1.5 text-[10px] font-medium text-zinc-700 tnum">
                {active.length} running
              </span>
            )}
            <ChevronDown className="ml-auto h-4 w-4 shrink-0 text-zinc-500" />
          </button>
          <button
            type="button"
            onClick={hide}
            className="shrink-0 rounded-md p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
            title="Hide render queue"
            aria-label="Hide render queue"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-60 divide-y divide-zinc-100 overflow-y-auto border-t border-zinc-200">
          {active.map((ep) => (
            <QueueRow key={ep.id} ep={ep} active />
          ))}
          {recent.map((ep) => (
            <QueueRow key={ep.id} ep={ep} />
          ))}
        </div>
      </div>
    </div>
  );
}

function QueueRow({ ep, active }: { ep: Episode; active?: boolean }) {
  const progress = ep.status === "running" ? 45 : ep.status === "done" ? 100 : 0;

  const icon =
    ep.status === "running" ? (
      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1e40af]" />
    ) : ep.status === "done" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
    ) : ep.status === "error" || ep.status === "failed" ? (
      <XCircle className="h-3.5 w-3.5 text-rose-600" />
    ) : (
      <div className="h-3.5 w-3.5 rounded-full bg-amber-400" />
    );

  return (
    <Link
      to={`/episodes/${ep.id}`}
      className="group flex items-center gap-3 px-4 py-2.5 transition hover:bg-zinc-50"
    >
      <div className="shrink-0">{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-[13px] text-zinc-800 transition group-hover:text-zinc-900">
            {ep.title}
          </span>
          <span className="tnum text-[11px] text-zinc-400">#{ep.id}</span>
        </div>
        {active && (
          <div className="mt-1.5">
            <Progress value={progress} />
          </div>
        )}
      </div>
      <div className="shrink-0">
        <StatusPill status={ep.status} />
      </div>
    </Link>
  );
}

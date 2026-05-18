/** Live queue drawer — bottom panel showing all active renders. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronUp, ChevronDown, Loader2, CheckCircle2, XCircle, Activity } from "lucide-react";
import { episodes as api, type Episode } from "@/lib/api";
import { Progress, StatusPill } from "./ui";

export function QueueDrawer() {
  const [open, setOpen] = useState(true);
  const [eps, setEps] = useState<Episode[]>([]);

  // Poll every 3s while there are running jobs
  useEffect(() => {
    let cancelled = false;
    async function tick() {
      try {
        const list = await api.list();
        if (!cancelled) setEps(list);
      } catch {}
    }
    tick();
    const id = setInterval(tick, 3000);
    return () => { cancelled = true; clearInterval(id); };
  }, []);

  const active = eps.filter((e) => e.status === "running" || e.status === "queued");
  const recent = eps
    .filter((e) => ["done", "error", "cancelled"].includes(e.status))
    .slice(0, 3);

  if (active.length === 0 && recent.length === 0) return null;

  return (
    <div className="fixed bottom-0 left-56 right-0 z-30 pointer-events-none">
      <div className="px-6 pb-4 pointer-events-auto">
        <div className="glass-strong rounded-xl overflow-hidden shadow-2xl max-w-3xl ml-auto">
          {/* Header */}
          <button
            onClick={() => setOpen(!open)}
            className="w-full flex items-center gap-3 px-4 h-10 hover:bg-white/[0.02] transition"
          >
            <div className="flex items-center gap-2">
              <Activity className="h-3.5 w-3.5 text-violet-400" />
              <span className="text-[12px] font-medium text-zinc-200">
                Render Queue
              </span>
            </div>
            {active.length > 0 && (
              <span className="px-1.5 h-4 inline-flex items-center text-[10px] font-medium bg-violet-500/20 text-violet-300 rounded-full ring-1 ring-violet-500/30 tnum">
                {active.length} running
              </span>
            )}
            <div className="flex-1" />
            {open ? (
              <ChevronDown className="h-4 w-4 text-zinc-500" />
            ) : (
              <ChevronUp className="h-4 w-4 text-zinc-500" />
            )}
          </button>

          {open && (
            <div className="border-t border-white/[0.06] max-h-72 overflow-y-auto divide-y divide-white/[0.04]">
              {active.map((ep) => (
                <QueueRow key={ep.id} ep={ep} active />
              ))}
              {recent.map((ep) => (
                <QueueRow key={ep.id} ep={ep} />
              ))}
              {active.length === 0 && recent.length === 0 && (
                <div className="px-4 py-6 text-center text-[12px] text-zinc-500">
                  No active renders
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function QueueRow({ ep, active }: { ep: Episode; active?: boolean }) {
  // Estimate progress from status (no real progress field on episodes endpoint yet)
  const progress = ep.status === "running" ? 45 : ep.status === "done" ? 100 : 0;

  const icon =
    ep.status === "running" ? (
      <Loader2 className="h-3.5 w-3.5 text-violet-400 animate-spin" />
    ) : ep.status === "done" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    ) : ep.status === "error" ? (
      <XCircle className="h-3.5 w-3.5 text-rose-400" />
    ) : (
      <div className="h-3.5 w-3.5 rounded-full bg-amber-400/40" />
    );

  return (
    <Link
      to={`/episodes/${ep.id}`}
      className="flex items-center gap-3 px-4 py-2.5 hover:bg-white/[0.02] transition group"
    >
      <div className="shrink-0">{icon}</div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-[13px] text-zinc-200 truncate group-hover:text-white transition">
            {ep.title}
          </span>
          <span className="text-[11px] text-zinc-600 tnum">#{ep.id}</span>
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

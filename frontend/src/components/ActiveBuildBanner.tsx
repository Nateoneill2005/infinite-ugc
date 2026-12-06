/** Surfaces in-progress UGC renders with a link to the episode. */
import { Link } from "react-router-dom";
import { Loader2, CheckCircle2, XCircle, ArrowRight } from "lucide-react";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useAuth } from "@/hooks/useAuth";
import { episodes as episodesApi, type Episode } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

function pickActiveBuild(eps: Episode[]): Episode | null {
  const running = eps.filter((e) => e.status === "running" || e.status === "queued");
  if (!running.length) return null;
  return running.sort((a, b) => b.created_at - a.created_at)[0];
}

export function useEpisodeStatus() {
  const { user } = useAuth();
  const [episodes, setEpisodes] = useState<Episode[] | null>(null);

  const load = useCallback(async () => {
    const list = await episodesApi.list();
    setEpisodes(list);
  }, []);

  useAuthPoll(load, 5000, !!user);

  useEffect(() => {
    const onChanged = () => void load();
    window.addEventListener("ds:episodes-changed", onChanged);
    return () => window.removeEventListener("ds:episodes-changed", onChanged);
  }, [load]);

  useEffect(() => {
    if (!user) setEpisodes(null);
  }, [user]);

  const active = episodes ? pickActiveBuild(episodes) : null;
  const lastDone = episodes
    ? [...episodes]
        .filter((e) => e.status === "done")
        .sort((a, b) => b.created_at - a.created_at)[0] ?? null
    : null;
  const lastFailed = episodes
    ? [...episodes]
        .filter((e) => e.status === "error")
        .sort((a, b) => b.created_at - a.created_at)[0] ?? null
    : null;

  return { episodes, active, lastDone, lastFailed, loading: !!user && episodes === null };
}

export function ActiveBuildBanner({ className = "" }: { className?: string }) {
  const { active } = useEpisodeStatus();
  if (!active) return null;

  return (
    <div
      className={`flex items-center gap-3 border-b border-[#1e40af]/20 bg-[#eff6ff] px-5 py-2 text-[12px] ${className}`}
      role="status"
    >
      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#1e40af]" />
      <span className="min-w-0 flex-1 truncate text-zinc-800">
        <span className="font-medium text-zinc-900">Building your ad</span>
        {" — "}
        <span className="text-zinc-600">{active.title}</span>
      </span>
      <Link
        to={`/episodes/${active.id}`}
        className="inline-flex shrink-0 items-center gap-1 font-medium text-[#1e40af] transition hover:text-[#1e3a8a]"
      >
        View progress
        <ArrowRight className="h-3 w-3" />
      </Link>
    </div>
  );
}

export function LastVideoStatusCard({
  className = "",
  showFailed = true,
}: {
  className?: string;
  showFailed?: boolean;
}) {
  const { lastDone, lastFailed, loading } = useEpisodeStatus();

  if (loading) {
    return (
      <div className={`rounded-xl border border-zinc-200 bg-white p-4 ${className}`}>
        <p className="text-[11px] text-zinc-500">Loading recent renders…</p>
      </div>
    );
  }

  if (lastDone) {
    return (
      <div className={`rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 ${className}`}>
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-800">
              Last finished video
            </p>
            <p className="mt-1 truncate text-[13px] font-medium text-zinc-900">{lastDone.title}</p>
            <p className="mt-0.5 text-[11px] text-zinc-600">
              Ready to download or publish
            </p>
          </div>
          <Link
            to={`/episodes/${lastDone.id}`}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-[11px] font-medium text-zinc-900 ring-1 ring-emerald-200 transition hover:bg-emerald-50"
          >
            Open
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>
    );
  }

  if (showFailed && lastFailed) {
    return (
      <div className={`rounded-xl border border-rose-200 bg-rose-50/60 p-4 ${className}`}>
        <div className="flex items-start gap-3">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-rose-800">
              Last render failed
            </p>
            <p className="mt-1 truncate text-[13px] font-medium text-zinc-900">{lastFailed.title}</p>
            <p className="mt-0.5 text-[11px] text-zinc-600">
              Open the video for logs and retry options
            </p>
          </div>
          <Link
            to={`/episodes/${lastFailed.id}`}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-[11px] font-medium text-zinc-900 ring-1 ring-rose-200 transition hover:bg-rose-50"
          >
            Fix
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>
    );
  }

  return null;
}

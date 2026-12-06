import { useCallback, useEffect, useState, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Sparkles, Film, Search, LayoutGrid, List, Play, Wand2 } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { episodes as api, type Episode } from "@/lib/api";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useAuth } from "@/hooks/useAuth";
import { useUgcBuildActive } from "@/hooks/useUgcBuildActive";
import {
  Button,
  Card,
  EmptyState,
  Skeleton,
  StatusPill,
  Tabs,
} from "@/components/ui";
import { VideoCard } from "@/components/VideoCard";
import { EpisodeFeed } from "@/components/EpisodeFeed";
import { MarkWinningButton } from "@/components/MarkWinningButton";
import { STUDIO_BUILD_PATH } from "@/lib/studioHandoff";

type View = "grid" | "list" | "feed";

function isFailedEpisode(status: string): boolean {
  return status === "error" || status === "failed";
}

export default function Episodes() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const ugcBuilding = useUgcBuildActive();
  const [eps, setEps] = useState<Episode[] | null>(null);
  const [tab, setTab] = useState("all");
  const [view, setView] = useState<View>("grid");
  const [q, setQ] = useState("");

  const load = useCallback(() => {
    api.list().then(setEps).catch(() => setEps([]));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const onChanged = () => load();
    window.addEventListener("ds:episodes-changed", onChanged);
    return () => window.removeEventListener("ds:episodes-changed", onChanged);
  }, [load]);

  const hasRunning = (eps ?? []).some(
    (e) => e.status === "running" || e.status === "queued",
  );
  useAuthPoll(load, 4000, !!user && (hasRunning || ugcBuilding));

  const counts = useMemo(() => {
    if (!eps) return { all: 0, running: 0, done: 0, draft: 0, error: 0 };
    return {
      all: eps.length,
      running: eps.filter((e) => e.status === "running").length,
      done: eps.filter((e) => e.status === "done").length,
      draft: eps.filter((e) => e.status === "draft").length,
      error: eps.filter((e) => isFailedEpisode(e.status)).length,
    };
  }, [eps]);

  const filtered = useMemo(() => {
    if (!eps) return [];
    return eps
      .filter((e) => tab === "all" || (tab === "error" ? isFailedEpisode(e.status) : e.status === tab))
      .filter((e) =>
        q ? e.title.toLowerCase().includes(q.toLowerCase()) : true
      );
  }, [eps, tab, q]);

  return (
    <div className="px-6 py-6 max-w-[1400px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-100 to-zinc-50 ring-1 ring-zinc-200 text-[#1e40af] mt-0.5">
            <Film className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">My Videos</h1>
            <p className="text-[13px] text-zinc-500 mt-0.5">All your generated content</p>
          </div>
        </div>
        <Button
          variant="primary"
          icon={<Wand2 className="h-3.5 w-3.5" />}
          onClick={() => navigate(STUDIO_BUILD_PATH)}
        >
          New UGC ad
        </Button>
      </div>
      </BlurFade>

      {/* Toolbar */}
      <div className="flex items-center gap-3 flex-wrap">
        <Tabs
          value={tab}
          onChange={setTab}
          options={[
            { id: "all", label: "All", count: counts.all },
            { id: "running", label: "Running", count: counts.running },
            { id: "done", label: "Done", count: counts.done },
            { id: "draft", label: "Draft", count: counts.draft },
            { id: "error", label: "Failed", count: counts.error },
          ]}
        />

        <div className="flex-1 max-w-sm relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by title..."
            className="input pl-8"
          />
        </div>

        <div className="inline-flex p-0.5 bg-zinc-50 ring-1 ring-inset ring-zinc-200 rounded-lg">
          <button
            onClick={() => setView("grid")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "grid"
                ? "bg-zinc-100 text-zinc-900"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
            title="Grid view"
          >
            <LayoutGrid className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setView("list")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "list"
                ? "bg-zinc-100 text-zinc-900"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
            title="List view"
          >
            <List className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setView("feed")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "feed"
                ? "bg-zinc-100 text-zinc-800"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
            title="TikTok-style feed"
          >
            <Play className="h-3.5 w-3.5" fill="currentColor" />
          </button>
        </div>
      </div>

      {/* Feed overlay */}
      {view === "feed" && eps && (
        <EpisodeFeed eps={filtered} onClose={() => setView("grid")} />
      )}

      {/* Results */}
      {eps === null ? (
        <div className={view === "grid" ? "grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3" : "space-y-2"}>
          {Array.from({ length: view === "grid" ? 12 : 6 }).map((_, i) => (
            <Skeleton key={i} className={view === "grid" ? "aspect-[9/16]" : "h-14"} />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Film className="h-6 w-6" />}
            title={q ? "No matches" : "No videos yet"}
            description={
              q
                ? `Nothing matches "${q}"`
                : "Build your first UGC ad in Studio — walking selfie, POV unboxing, or testimonial."
            }
            action={
              !q && (
                <div className="flex flex-wrap justify-center gap-2">
                  <Button
                    variant="primary"
                    icon={<Wand2 className="h-3.5 w-3.5" />}
                    onClick={() => navigate(STUDIO_BUILD_PATH)}
                  >
                    Open UGC Studio Build
                  </Button>
                  <Button
                    variant="secondary"
                    icon={<Sparkles className="h-3.5 w-3.5" />}
                    onClick={() => navigate("/drama")}
                  >
                    AI Drama
                  </Button>
                </div>
              )
            }
          />
        </Card>
      ) : view === "grid" ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
          {filtered.map((ep) => (
            <VideoCard key={ep.id} ep={ep} />
          ))}
        </div>
      ) : (
        <Card className="p-0 overflow-hidden">
          <div className="divide-y divide-zinc-100">
            {filtered.map((ep) => (
              <Link
                key={ep.id}
                to={`/episodes/${ep.id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-zinc-50 transition group"
              >
                <div className="text-[11px] text-zinc-600 tnum w-8">
                  #{ep.id}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] text-zinc-800 truncate group-hover:text-white">
                    {ep.title}
                  </div>
                  <div className="text-[11px] text-zinc-500 mt-0.5">
                    {new Date(ep.created_at * 1000).toLocaleString()}
                  </div>
                </div>
                <div className="flex items-center gap-2" onClick={(e) => e.preventDefault()}>
                  <MarkWinningButton
                    sourceType="episode"
                    episodeId={ep.id}
                    sourceId={ep.id}
                    title={ep.title}
                    size="xs"
                  />
                </div>
                <StatusPill status={ep.status} />
              </Link>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

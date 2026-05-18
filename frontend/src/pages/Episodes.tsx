import { useEffect, useState, useMemo } from "react";
import { Link } from "react-router-dom";
import { Sparkles, Film, Search, LayoutGrid, List, Play } from "lucide-react";
import { episodes as api, type Episode } from "@/lib/api";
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

type View = "grid" | "list" | "feed";

export default function Episodes() {
  const [eps, setEps] = useState<Episode[] | null>(null);
  const [tab, setTab] = useState("all");
  const [view, setView] = useState<View>("grid");
  const [q, setQ] = useState("");

  useEffect(() => {
    api.list().then(setEps).catch(() => setEps([]));
  }, []);

  const counts = useMemo(() => {
    if (!eps) return { all: 0, running: 0, done: 0, draft: 0, error: 0 };
    return {
      all: eps.length,
      running: eps.filter((e) => e.status === "running").length,
      done: eps.filter((e) => e.status === "done").length,
      draft: eps.filter((e) => e.status === "draft").length,
      error: eps.filter((e) => e.status === "error").length,
    };
  }, [eps]);

  const filtered = useMemo(() => {
    if (!eps) return [];
    return eps
      .filter((e) => tab === "all" || e.status === tab)
      .filter((e) =>
        q ? e.title.toLowerCase().includes(q.toLowerCase()) : true
      );
  }, [eps, tab, q]);

  return (
    <div className="px-6 py-6 max-w-[1400px] mx-auto space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Episodes
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            All your generated content
          </p>
        </div>
        <Link to="/generate">
          <Button variant="primary" icon={<Sparkles className="h-3.5 w-3.5" />}>
            New generation
          </Button>
        </Link>
      </div>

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

        <div className="inline-flex p-0.5 bg-white/[0.02] ring-1 ring-inset ring-white/[0.06] rounded-lg">
          <button
            onClick={() => setView("grid")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "grid"
                ? "bg-white/[0.06] text-zinc-100"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
            title="Grid view"
          >
            <LayoutGrid className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setView("list")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "list"
                ? "bg-white/[0.06] text-zinc-100"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
            title="List view"
          >
            <List className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setView("feed")}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-md transition ${
              view === "feed"
                ? "bg-violet-500/20 text-violet-200"
                : "text-zinc-500 hover:text-zinc-300"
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
            title={q ? "No matches" : "No episodes"}
            description={
              q
                ? `Nothing matches "${q}"`
                : "Generate your first video to get started"
            }
            action={
              !q && (
                <Link to="/generate">
                  <Button variant="primary" icon={<Sparkles className="h-3.5 w-3.5" />}>
                    Create first episode
                  </Button>
                </Link>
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
          <div className="divide-y divide-white/[0.04]">
            {filtered.map((ep) => (
              <Link
                key={ep.id}
                to={`/episodes/${ep.id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-white/[0.02] transition group"
              >
                <div className="text-[11px] text-zinc-600 tnum w-8">
                  #{ep.id}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] text-zinc-200 truncate group-hover:text-white">
                    {ep.title}
                  </div>
                  <div className="text-[11px] text-zinc-500 mt-0.5">
                    {new Date(ep.created_at * 1000).toLocaleString()}
                  </div>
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

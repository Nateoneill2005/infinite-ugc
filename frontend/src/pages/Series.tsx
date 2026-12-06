/** Series management — group episodes into recurring content series. */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Plus,
  Film,
  Zap,
  ChevronRight,
  Layers,
  Search,
  Clock,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  series as api,
  type Series,
  type Episode,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  StatusPill,
  toast,
} from "@/components/ui";

export default function SeriesPage() {
  const navigate = useNavigate();
  const [list, setList] = useState<Series[] | null>(null);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [episodeMap, setEpisodeMap] = useState<Record<number, Episode[]>>({});

  useEffect(() => {
    api.list().then(setList).catch(() => setList([]));
  }, []);

  async function loadEpisodes(sid: number) {
    if (episodeMap[sid]) return;
    try {
      const eps = await api.episodes(sid);
      setEpisodeMap((m) => ({ ...m, [sid]: eps }));
    } catch {
      setEpisodeMap((m) => ({ ...m, [sid]: [] }));
    }
  }

  async function handleCreate() {
    if (!name.trim()) return;
    try {
      await api.create(name.trim(), desc.trim(), {});
      toast({ title: "Series created", tone: "emerald" });
      setCreating(false);
      setName("");
      setDesc("");
      api.list().then(setList);
    } catch (e) {
      toast({
        title: "Create failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  async function handleAutoEpisode(sid: number) {
    try {
      const r = await api.autoEpisode(sid);
      toast({
        title: "Episode created",
        description: r.title,
        tone: "violet",
      });
      navigate(`/episodes/${r.episode_id}`);
    } catch (e) {
      toast({
        title: "Auto-episode failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  const filtered = list?.filter(
    (s) =>
      !search ||
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      (s.description || "").toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Series
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Group episodes into recurring content series
          </p>
        </div>
        <Button
          variant="primary"
          size="md"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => setCreating(true)}
        >
          New series
        </Button>
      </div>
      </BlurFade>

      {/* Create form */}
      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New series" />
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Series name (e.g. 'Hood Shrek Daily')"
            className="input w-full"
            autoFocus
          />
          <input
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Description (optional)"
            className="input w-full"
          />
          <div className="flex items-center justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setCreating(false);
                setName("");
                setDesc("");
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!name.trim()}
              onClick={handleCreate}
            >
              Create series
            </Button>
          </div>
        </Card>
      )}

      {/* Search */}
      {list && list.length > 3 && (
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500 pointer-events-none" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search series..."
            className="input w-full pl-9"
          />
        </div>
      )}

      {/* Series list */}
      {list === null ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20 rounded-xl" />
          ))}
        </div>
      ) : filtered && filtered.length === 0 ? (
        <EmptyState
          icon={<Layers className="h-5 w-5" />}
          title={search ? "No matching series" : "No series yet"}
          description={
            search
              ? "Try a different search"
              : "Create a series to group related episodes together"
          }
        />
      ) : (
        <div className="space-y-2">
          {filtered?.map((s) => {
            const isExpanded = expanded === s.id;
            const eps = episodeMap[s.id];
            return (
              <Card key={s.id} className="overflow-hidden">
                <button
                  onClick={() => {
                    if (isExpanded) {
                      setExpanded(null);
                    } else {
                      setExpanded(s.id);
                      loadEpisodes(s.id);
                    }
                  }}
                  className="w-full flex items-center gap-4 px-4 py-3 hover:bg-zinc-50 transition text-left"
                >
                  <div className="p-2 rounded-lg bg-zinc-100 text-[#1e40af]">
                    <Layers className="h-4 w-4" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[13px] font-semibold text-zinc-900">
                      {s.name}
                    </div>
                    {s.description && (
                      <div className="text-[11px] text-zinc-500 truncate mt-0.5">
                        {s.description}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <span className="inline-flex items-center gap-1 text-[11px] text-zinc-500 tnum">
                      <Film className="h-3 w-3" />
                      {s.episode_count}
                    </span>
                    <ChevronRight
                      className={`h-3.5 w-3.5 text-zinc-600 transition-transform ${
                        isExpanded ? "rotate-90" : ""
                      }`}
                    />
                  </div>
                </button>

                {isExpanded && (
                  <div className="border-t border-white/[0.04] px-4 py-3 space-y-2">
                    {/* Generate next episode */}
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[11px] text-zinc-500">
                        Episodes in this series
                      </span>
                      <Button
                        variant="primary"
                        size="sm"
                        icon={<Zap className="h-3 w-3" />}
                        onClick={() => handleAutoEpisode(s.id)}
                      >
                        Generate next
                      </Button>
                    </div>

                    {!eps ? (
                      <div className="text-[11px] text-zinc-600 italic py-2 text-center">
                        Loading...
                      </div>
                    ) : eps.length === 0 ? (
                      <div className="text-[11px] text-zinc-600 italic py-2 text-center">
                        No episodes yet
                      </div>
                    ) : (
                      eps.map((ep) => (
                        <Link
                          key={ep.id}
                          to={`/episodes/${ep.id}`}
                          className="flex items-center gap-3 p-2 rounded-lg hover:bg-zinc-100 transition"
                        >
                          <span className="text-[10px] text-zinc-600 tnum w-6 text-right">
                            #{ep.id}
                          </span>
                          <span className="text-[12px] text-zinc-700 flex-1 truncate">
                            {ep.title}
                          </span>
                          <StatusPill status={ep.status} />
                          <span className="text-[10px] text-zinc-600 tnum">
                            {new Date(ep.created_at * 1000).toLocaleDateString()}
                          </span>
                        </Link>
                      ))
                    )}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
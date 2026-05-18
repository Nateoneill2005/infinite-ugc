import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  DollarSign,
  Film,
  TrendingUp,
  Zap,
  Sparkles,
  ArrowUpRight,
  Wand2,
  Loader2,
} from "lucide-react";
import {
  system,
  episodes as episodesApi,
  scripts,
  type Episode,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Stat,
  Skeleton,
  toast,
} from "@/components/ui";
import { VideoCard } from "@/components/VideoCard";
import { SpendChart } from "@/components/SpendChart";
import {
  AnimatedGradientText,
  NumberTicker,
  GridPattern,
  PulseDot,
  BorderBeam,
} from "@/components/magic";
import type { CostItem } from "@/lib/api";

export default function Dashboard() {
  const navigate = useNavigate();
  const [costs, setCosts] = useState<{
    total_usd: number;
    episode_count: number;
    avg_per_episode: number;
    by_provider: { provider: string; cost_usd: number }[];
    recent: CostItem[];
  } | null>(null);
  const [episodes, setEpisodes] = useState<Episode[] | null>(null);
  const [env, setEnv] = useState<Record<string, boolean>>({});
  const [concept, setConcept] = useState("");
  const [busy, setBusy] = useState(false);
  const [phIdx, setPhIdx] = useState(0);

  // Cycling placeholder examples — keeps the input alive
  const PLACEHOLDERS = [
    'e.g. "Shrek catches Fiona texting Donkey at 2am"',
    'e.g. "Bart Simpson runs a Ponzi scheme on Springfield"',
    'e.g. "Patrick Star steals SpongeBob\'s girl"',
    'e.g. "Peter Griffin secretly works at Tesla"',
    'e.g. "Donkey\'s ex pulls up to the swamp"',
  ];
  useEffect(() => {
    if (busy || concept) return;
    const t = setInterval(() => {
      setPhIdx((i) => (i + 1) % PLACEHOLDERS.length);
    }, 3500);
    return () => clearInterval(t);
  }, [busy, concept]);

  useEffect(() => {
    system.costs().then(setCosts).catch(() => {});
    system.env().then(setEnv).catch(() => {});
    episodesApi.list().then(setEpisodes).catch(() => setEpisodes([]));
  }, []);

  async function quickGenerate() {
    if (!concept.trim()) return;
    setBusy(true);
    try {
      const r = await scripts.generate(concept.trim(), undefined, false);
      toast({ title: "Script created", description: r.title, tone: "emerald" });
      navigate(`/episodes/${r.episode_id}`);
    } catch (e) {
      toast({
        title: "Failed",
        description: e instanceof Error ? e.message : "Unknown",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  const done = episodes?.filter((e) => e.status === "done") ?? [];
  const running = episodes?.filter((e) => e.status === "running") ?? [];
  const keysOk = Object.values(env).filter(Boolean).length;
  const keysTotal = Object.keys(env).length;

  return (
    <div className="px-6 py-6 max-w-[1400px] mx-auto space-y-8">
      {/* Hero */}
      <div className="relative overflow-hidden rounded-2xl ring-1 ring-white/[0.06] bg-gradient-to-br from-violet-500/[0.04] via-ink-900/40 to-ink-900/40 p-6">
        <GridPattern className="opacity-50" />
        <div className="relative flex items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-zinc-100">
              Welcome back to{" "}
              <AnimatedGradientText>Drama Studio</AnimatedGradientText>
            </h1>
            <p className="text-[13px] text-zinc-400 mt-2 flex items-center gap-3">
              {episodes ? (
                <>
                  <span className="flex items-center gap-1.5">
                    <PulseDot color="emerald" />
                    <span className="tnum">{done.length}</span> ready
                  </span>
                  {running.length > 0 && (
                    <>
                      <span className="text-zinc-700">·</span>
                      <span className="flex items-center gap-1.5">
                        <PulseDot color="violet" />
                        <span className="tnum">{running.length}</span> rendering
                      </span>
                    </>
                  )}
                </>
              ) : (
                "Loading workspace..."
              )}
            </p>
          </div>
          <Button
            variant="primary"
            size="md"
            icon={<Sparkles className="h-3.5 w-3.5" />}
            onClick={() => navigate("/generate")}
          >
            New generation
          </Button>
        </div>
      </div>

      {/* Quick generate */}
      <Card className="relative overflow-hidden p-5">
        {busy && <BorderBeam duration={4} size={300} />}
        <div className="flex items-center gap-2 mb-3">
          <div className="p-1.5 rounded-md bg-violet-500/10 ring-1 ring-violet-500/20">
            <Wand2 className="h-3.5 w-3.5 text-violet-400" />
          </div>
          <div>
            <div className="text-[13px] font-semibold text-zinc-100">
              Quick Generate
            </div>
            <div className="text-[11.5px] text-zinc-500">
              Type a concept — we'll route it to the right studio
            </div>
          </div>
        </div>
        <div className="flex gap-2">
          <input
            value={concept}
            onChange={(e) => setConcept(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && quickGenerate()}
            placeholder={PLACEHOLDERS[phIdx]}
            className="input transition-all"
          />
          <Button
            variant="primary"
            onClick={quickGenerate}
            loading={busy}
            disabled={!concept.trim()}
            icon={!busy && <Sparkles className="h-3.5 w-3.5" />}
          >
            Generate
          </Button>
        </div>
      </Card>

      {/* Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat
          label="Total Renders"
          value={
            episodes ? (
              <NumberTicker value={episodes.length} />
            ) : (
              "—"
            )
          }
          icon={<Film className="h-3.5 w-3.5" />}
          loading={!episodes}
        />
        <Stat
          label="Total Spend"
          value={
            costs ? (
              <NumberTicker value={costs.total_usd} prefix="$" decimals={2} />
            ) : (
              "—"
            )
          }
          icon={<DollarSign className="h-3.5 w-3.5" />}
          loading={!costs}
        />
        <Stat
          label="Avg / Episode"
          value={
            costs ? (
              <NumberTicker
                value={costs.avg_per_episode}
                prefix="$"
                decimals={2}
              />
            ) : (
              "—"
            )
          }
          icon={<TrendingUp className="h-3.5 w-3.5" />}
          loading={!costs}
        />
        <Stat
          label="API Health"
          value={keysTotal ? `${keysOk}/${keysTotal}` : "—"}
          icon={<Zap className="h-3.5 w-3.5" />}
          loading={!keysTotal}
        />
      </div>

      {/* Spend chart — recharts */}
      {costs && costs.recent && costs.recent.length > 0 && (
        <section>
          <SectionHeader
            title="Spend Trend"
            description="Last 7 days · all providers"
          />
          <Card className="p-4">
            <SpendChart items={costs.recent} days={7} />
          </Card>
        </section>
      )}

      {/* Recent renders */}
      <section>
        <SectionHeader
          title="Recent Renders"
          description="Hover any card to preview"
          action={
            episodes && episodes.length > 0 && (
              <Link
                to="/episodes"
                className="text-[12px] text-zinc-400 hover:text-zinc-100 flex items-center gap-1 transition"
              >
                View all
                <ArrowUpRight className="h-3 w-3" />
              </Link>
            )
          }
        />
        {episodes === null ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="aspect-[9/16]" />
            ))}
          </div>
        ) : episodes.length === 0 ? (
          <Card className="p-0">
            <EmptyState
              icon={<Film className="h-6 w-6" />}
              title="No renders yet"
              description="Generate your first video to get started. Pick a studio from the sidebar or use Quick Generate above."
              action={
                <Button
                  variant="primary"
                  icon={<Sparkles className="h-3.5 w-3.5" />}
                  onClick={() => navigate("/generate")}
                >
                  Create first render
                </Button>
              }
            />
          </Card>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {episodes.slice(0, 12).map((ep) => (
              <VideoCard key={ep.id} ep={ep} />
            ))}
          </div>
        )}
      </section>

      {/* Cost breakdown */}
      {costs && costs.by_provider.length > 0 && (
        <section>
          <SectionHeader title="Spend by Provider" />
          <Card className="p-5">
            <div className="space-y-3">
              {costs.by_provider.map((p) => {
                const pct = (p.cost_usd / costs.total_usd) * 100;
                return (
                  <div key={p.provider}>
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[12.5px] text-zinc-300 capitalize">
                        {p.provider}
                      </span>
                      <span className="text-[12.5px] text-zinc-400 tnum font-medium">
                        ${p.cost_usd.toFixed(2)}
                        <span className="text-zinc-600 ml-2">
                          {pct.toFixed(1)}%
                        </span>
                      </span>
                    </div>
                    <div className="h-1 bg-white/[0.04] rounded-full overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-violet-500 to-violet-400 rounded-full"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>
        </section>
      )}
    </div>
  );
}

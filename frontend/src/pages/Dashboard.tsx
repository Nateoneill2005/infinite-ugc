import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  DollarSign,
  Film,
  TrendingUp,
  Zap,
  Sparkles,
  ArrowUpRight,
  Wand2,
  PanelTop,
} from "lucide-react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Balancer from "react-wrap-balancer";
import { Drawer } from "vaul";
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
import { AppPage } from "@/components/layout/AppPage";
import { LastVideoStatusCard } from "@/components/ActiveBuildBanner";
import { STUDIO_BUILD_PATH, saveStudioConcept } from "@/lib/studioHandoff";

const PLACEHOLDERS = [
  'e.g. "Skincare testimonial — walking selfie, native audio"',
  'e.g. "Supplement POV unboxing with ingredient callouts"',
  'e.g. "SaaS demo — founder POV, screen overlay, shop CTA"',
  'e.g. "Fitness app testimonial — post-workout selfie"',
  'e.g. "Protein powder taste test — kitchen counter POV"',
];

const EXAMPLE_CONCEPTS = [
  {
    label: "Skincare testimonial",
    concept:
      "Walking selfie skincare testimonial — creator shares morning routine, before/after glow, ends with shop-now CTA",
  },
  {
    label: "Supplement unboxing",
    concept:
      "POV supplement unboxing — handheld camera, genuine reaction, ingredient callouts, 15s native audio",
  },
  {
    label: "SaaS POV demo",
    concept:
      "SaaS founder POV — pain-point hook, quick dashboard demo overlay, ends with free-trial CTA",
  },
  {
    label: "Fitness app",
    concept:
      "Fitness app UGC — post-workout selfie, show app tracking stats, motivational hook",
  },
] as const;
import type { CostItem } from "@/lib/api";

export default function Dashboard() {
  const navigate = useNavigate();
  const rootRef = useRef<HTMLDivElement>(null);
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
  const [snapshotOpen, setSnapshotOpen] = useState(false);

  useEffect(() => {
    if (busy || concept) return;
    const t = setInterval(() => {
      setPhIdx((i) => (i + 1) % PLACEHOLDERS.length);
    }, 3500);
    return () => clearInterval(t);
  }, [busy, concept]);

  const loadEpisodes = useCallback(() => {
    episodesApi.list().then(setEpisodes).catch(() => setEpisodes([]));
  }, []);

  useEffect(() => {
    system.myCosts().then(setCosts).catch(() => {});
    system.env().then(setEnv).catch(() => {});
    loadEpisodes();
  }, [loadEpisodes]);

  useEffect(() => {
    const onChanged = () => loadEpisodes();
    window.addEventListener("ds:episodes-changed", onChanged);
    return () => window.removeEventListener("ds:episodes-changed", onChanged);
  }, [loadEpisodes]);

  useLayoutEffect(() => {
    if (typeof window === "undefined" || !rootRef.current) return;
    gsap.registerPlugin(ScrollTrigger);
    const ctx = gsap.context(() => {
      gsap.fromTo(
        "[data-stat-card]",
        { opacity: 0, y: 18 },
        {
          opacity: 1,
          y: 0,
          duration: 0.6,
          stagger: 0.08,
          ease: "power3.out",
          scrollTrigger: {
            trigger: "[data-stat-grid]",
            start: "top 90%",
            once: true,
          },
        },
      );

      gsap.utils.toArray<HTMLElement>("[data-dash-reveal]").forEach((el) => {
        gsap.fromTo(
          el,
          { opacity: 0, y: 20 },
          {
            opacity: 1,
            y: 0,
            duration: 0.65,
            ease: "power2.out",
            scrollTrigger: {
              trigger: el,
              start: "top 90%",
              once: true,
            },
          },
        );
      });
    }, rootRef);
    return () => ctx.revert();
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
    <div ref={rootRef}>
    <AppPage className="space-y-8">
      <div
        data-dash-reveal
        className="relative overflow-hidden rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm"
      >
        <div className="relative flex items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-zinc-900">
              Welcome back
            </h1>
            <p className="mt-2 flex items-center gap-3 text-[13px] text-zinc-600">
              {episodes ? (
                <>
                  <span className="flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    <span className="tnum">{done.length}</span> ready
                  </span>
                  {running.length > 0 && (
                    <>
                      <span className="text-zinc-700">·</span>
                      <span className="flex items-center gap-1.5">
                        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#1e40af]" />
                        <span className="tnum">{running.length}</span> rendering
                      </span>
                    </>
                  )}
                </>
              ) : (
                "Loading workspace..."
              )}
            </p>
            <p className="mt-3 max-w-xl text-[12.5px] leading-6 text-zinc-600">
              <Balancer>
                Your fastest path from concept to a publish-ready ad — start in UGC Studio Build, then track renders here.
              </Balancer>
            </p>
            <LastVideoStatusCard className="mt-4 max-w-lg" />
          </div>
          <div className="flex items-center gap-2">
            <Drawer.Root open={snapshotOpen} onOpenChange={setSnapshotOpen} shouldScaleBackground={false}>
              <Drawer.Trigger asChild>
                <Button variant="secondary" size="md" icon={<PanelTop className="h-3.5 w-3.5" />} className="lg:hidden">
                  Workspace snapshot
                </Button>
              </Drawer.Trigger>
              <Drawer.Portal>
                <Drawer.Overlay className="fixed inset-0 z-50 bg-zinc-900/40 backdrop-blur-sm lg:hidden" />
                <Drawer.Content className="fixed inset-x-0 bottom-0 z-50 rounded-t-2xl border border-zinc-200 bg-white p-6 lg:hidden">
                  <div className="mx-auto mb-4 h-1 w-12 rounded-full bg-zinc-200" />
                  <Drawer.Title className="text-sm font-semibold text-zinc-900">Workspace snapshot</Drawer.Title>
                  <Drawer.Description className="mt-1 text-xs text-zinc-600">Quick status before you launch the next batch.</Drawer.Description>
                  <div className="mt-5 grid grid-cols-2 gap-3">
                    <Card className="p-3">
                      <p className="text-[11px] uppercase tracking-wide text-zinc-500">Renders</p>
                      <p className="mt-1 text-lg font-semibold text-zinc-900">{episodes ? episodes.length : "—"}</p>
                    </Card>
                    <Card className="p-3">
                      <p className="text-[11px] uppercase tracking-wide text-zinc-500">Spend</p>
                      <p className="mt-1 text-lg font-semibold text-zinc-900">{costs ? `$${costs.total_usd.toFixed(2)}` : "—"}</p>
                    </Card>
                    <Card className="col-span-2 p-3">
                      <p className="text-[11px] uppercase tracking-wide text-zinc-500">Next action</p>
                      <button
                        type="button"
                        onClick={() => {
                          setSnapshotOpen(false);
                          navigate(STUDIO_BUILD_PATH);
                        }}
                        className="mt-2 w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-left text-[12px] font-medium text-zinc-900 transition hover:bg-zinc-100"
                      >
                        New UGC ad
                      </button>
                    </Card>
                  </div>
                </Drawer.Content>
              </Drawer.Portal>
            </Drawer.Root>
            <Button
              variant="secondary"
              size="md"
              icon={<Sparkles className="h-3.5 w-3.5" />}
              onClick={() => navigate("/generate")}
            >
              Create hub
            </Button>
            <Button
              variant="primary"
              size="md"
              icon={<Wand2 className="h-3.5 w-3.5" />}
              onClick={() => navigate(STUDIO_BUILD_PATH)}
            >
              New UGC ad
            </Button>
          </div>
        </div>
      </div>

      <Card data-dash-reveal className="p-5">
        <div className="mb-3 flex items-center gap-2">
          <div className="rounded-md border border-zinc-200 bg-zinc-50 p-1.5">
            <Wand2 className="h-3.5 w-3.5 text-zinc-700" />
          </div>
          <div>
            <div className="text-[13px] font-semibold text-zinc-900">Quick drama script</div>
            <div className="text-[11.5px] text-zinc-600">
              One-line concept → episodic script. For UGC ads, use{" "}
              <button
                type="button"
                onClick={() => navigate(STUDIO_BUILD_PATH)}
                className="font-medium text-zinc-900 underline-offset-2 hover:underline"
              >
                UGC Studio Build
              </button>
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

      <Card data-dash-reveal className="p-5">
        <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div>
            <div className="text-[13px] font-semibold text-zinc-900">Try these concepts</div>
            <div className="text-[11.5px] text-zinc-600">
              Trusted by performance marketers — tap a concept to open UGC Studio Build
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {EXAMPLE_CONCEPTS.map((ex) => (
            <button
              key={ex.label}
              type="button"
              onClick={() => {
                saveStudioConcept(ex.concept);
                navigate(STUDIO_BUILD_PATH);
              }}
              className="rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-[11.5px] font-medium text-zinc-700 transition hover:border-[#1e40af]/30 hover:bg-[#eff6ff] hover:text-[#1e40af]"
            >
              {ex.label}
            </button>
          ))}
        </div>
      </Card>

      <div data-stat-grid className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div data-stat-card>
          <Stat
            label="Total Renders"
            value={episodes ? episodes.length : "—"}
            icon={<Film className="h-3.5 w-3.5" />}
            loading={!episodes}
          />
        </div>
        <div data-stat-card>
          <Stat
            label="Total Spend"
            value={costs ? `$${costs.total_usd.toFixed(2)}` : "—"}
            icon={<DollarSign className="h-3.5 w-3.5" />}
            loading={!costs}
          />
        </div>
        <div data-stat-card>
          <Stat
            label="Avg / Video"
            value={costs ? `$${costs.avg_per_episode.toFixed(2)}` : "—"}
            icon={<TrendingUp className="h-3.5 w-3.5" />}
            loading={!costs}
          />
        </div>
        <div data-stat-card>
          <Stat
            label="API Health"
            value={keysTotal ? `${keysOk}/${keysTotal}` : "—"}
            icon={<Zap className="h-3.5 w-3.5" />}
            loading={!keysTotal}
          />
        </div>
      </div>

      {costs && costs.recent && costs.recent.length > 0 && (
        <section data-dash-reveal>
          <SectionHeader
            title="Spend Trend"
            description="Last 7 days · all providers"
          />
          <Card className="p-4">
            <SpendChart items={costs.recent} days={7} />
          </Card>
        </section>
      )}

      <section data-dash-reveal>
        <SectionHeader
          title="Recent Renders"
          description="Hover any card to preview"
          action={
            episodes && episodes.length > 0 && (
              <Link
                to="/episodes"
                className="flex items-center gap-1 text-[12px] text-zinc-600 transition hover:text-zinc-900"
              >
                View all
                <ArrowUpRight className="h-3 w-3" />
              </Link>
            )
          }
        />
        {episodes === null ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="aspect-[9/16]" />
            ))}
          </div>
        ) : episodes.length === 0 ? (
          <Card className="p-0">
            <EmptyState
              icon={<Film className="h-6 w-6" />}
              title="No renders yet"
              description="Start in UGC Studio for ads, or AI Drama for episodic shorts."
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Button
                    variant="primary"
                    icon={<Wand2 className="h-3.5 w-3.5" />}
                    onClick={() => navigate(STUDIO_BUILD_PATH)}
                  >
                    New UGC ad
                  </Button>
                  <Button
                    variant="secondary"
                    icon={<Sparkles className="h-3.5 w-3.5" />}
                    onClick={() => navigate("/drama")}
                  >
                    AI Drama
                  </Button>
                </div>
              }
            />
          </Card>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
            {episodes.slice(0, 12).map((ep) => (
              <VideoCard key={ep.id} ep={ep} />
            ))}
          </div>
        )}
      </section>

    </AppPage>
    </div>
  );
}

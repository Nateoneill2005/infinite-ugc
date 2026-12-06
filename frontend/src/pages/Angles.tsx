/** Marketing Angles — AI-powered product analysis with hooks, segments, and content strategy. */
import { useEffect, useState } from "react";
import {
  Plus,
  ArrowLeft,
  Trash2,
  Sparkles,
  Target,
  Lightbulb,
  Users,
  TrendingUp,
  Copy,
  ChevronRight,
  Loader2,
  BarChart3,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  angles as api,
  type AngleRecord,
  type AngleAnalysis,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  toast,
} from "@/components/ui";

type View = "list" | "detail" | "analyze";

const ANGLE_TYPE_COLORS: Record<string, string> = {
  emotional: "bg-rose-500/10 text-rose-400 ring-rose-500/20",
  logical: "bg-blue-500/10 text-blue-400 ring-blue-500/20",
  social_proof: "bg-amber-500/10 text-amber-400 ring-amber-500/20",
  urgency: "bg-red-500/10 text-red-400 ring-red-500/20",
  curiosity: "bg-zinc-100 text-[#1e40af] ring-zinc-200",
  authority: "bg-emerald-500/10 text-emerald-400 ring-emerald-500/20",
};

export default function AnglesPage() {
  const [view, setView] = useState<View>("list");
  const [list, setList] = useState<AngleRecord[] | null>(null);

  // Analyze form
  const [productName, setProductName] = useState("");
  const [productDesc, setProductDesc] = useState("");
  const [targetAudience, setTargetAudience] = useState("");
  const [analyzing, setAnalyzing] = useState(false);

  // Detail view
  const [active, setActive] = useState<AngleRecord | null>(null);
  const [expandedAngle, setExpandedAngle] = useState<number | null>(null);

  useEffect(() => {
    loadList();
  }, []);

  function loadList() {
    api.list().then(setList).catch(() => setList([]));
  }

  async function handleAnalyze() {
    if (!productName.trim()) return;
    setAnalyzing(true);
    try {
      const r = await api.analyze(
        productName.trim(),
        productDesc.trim() || undefined,
        targetAudience.trim() || undefined,
      );
      toast({ title: "Analysis complete", tone: "emerald" });
      // Open the result
      setActive({
        id: r.id,
        product_name: productName.trim(),
        product_description: productDesc.trim(),
        target_audience: targetAudience.trim(),
        analysis: r.analysis,
        created_at: Date.now() / 1000,
      });
      setView("detail");
      loadList();
    } catch (e) {
      toast({
        title: "Analysis failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setAnalyzing(false);
    }
  }

  async function openDetail(id: number) {
    try {
      const a = await api.get(id);
      setActive(a);
      setView("detail");
      setExpandedAngle(null);
    } catch {
      toast({ title: "Failed to load", tone: "rose" });
    }
  }

  async function handleDelete(id: number) {
    try {
      await api.delete(id);
      setList((prev) => prev?.filter((a) => a.id !== id) ?? null);
      toast({ title: "Deleted", tone: "amber" });
    } catch {
      toast({ title: "Delete failed", tone: "rose" });
    }
  }

  function copyHook(text: string) {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied!", tone: "emerald" });
  }

  // ── Analyze view ──────────────────────────────────────────
  if (view === "analyze") {
    return (
      <BlurFade delay={0.05} inView>
      <div className="px-6 py-6 max-w-[800px] mx-auto space-y-6">
        <div>
          <button
            onClick={() => setView("list")}
            className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-3 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </button>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Analyze product
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            AI will generate target segments, marketing angles, hooks, and content strategy
          </p>
        </div>

        <Card className="p-5 space-y-4">
          <div>
            <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1.5 block">
              Product name *
            </label>
            <input
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              placeholder="e.g. 'Coaqua Coconut Water' or 'SkinGlow Retinol Serum'"
              className="input w-full"
              autoFocus
            />
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1.5 block">
              Product description
            </label>
            <textarea
              value={productDesc}
              onChange={(e) => setProductDesc(e.target.value)}
              placeholder="What does it do? Key features, price range, what makes it different..."
              rows={4}
              className="input w-full resize-none"
            />
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1.5 block">
              Target audience (optional)
            </label>
            <input
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
              placeholder="e.g. 'Gen Z women interested in clean beauty' or 'SaaS founders'"
              className="input w-full"
            />
          </div>

          <div className="flex justify-end pt-2">
            <Button
              variant="primary"
              size="lg"
              onClick={handleAnalyze}
              loading={analyzing}
              disabled={!productName.trim()}
              icon={!analyzing && <Sparkles className="h-3.5 w-3.5" />}
            >
              {analyzing ? "Analyzing..." : "Run deep analysis"}
            </Button>
          </div>
        </Card>
      </div>
      </BlurFade>
    );
  }

  // ── Detail view ───────────────────────────────────────────
  if (view === "detail" && active?.analysis) {
    const a = active.analysis;
    const mix = a.recommended_content_mix;
    return (
      <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
        <div>
          <button
            onClick={() => {
              setView("list");
              setActive(null);
            }}
            className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-3 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> All analyses
          </button>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            {active.product_name}
          </h1>
          {a.summary && (
            <p className="text-[13px] text-zinc-400 mt-1 max-w-[700px]">
              {a.summary}
            </p>
          )}
        </div>

        {/* Competitive positioning */}
        {a.competitive_positioning && (
          <Card className="p-4">
            <div className="flex items-start gap-3">
              <div className="p-2 rounded-lg bg-blue-500/10 shrink-0">
                <TrendingUp className="h-4 w-4 text-blue-400" />
              </div>
              <div>
                <h3 className="text-[12px] font-semibold text-zinc-800 mb-1">
                  Competitive positioning
                </h3>
                <p className="text-[12px] text-zinc-400 leading-relaxed">
                  {a.competitive_positioning}
                </p>
              </div>
            </div>
          </Card>
        )}

        {/* Content mix */}
        {mix && (
          <Card className="p-4">
            <div className="flex items-center gap-3 mb-3">
              <BarChart3 className="h-4 w-4 text-[#1e40af]" />
              <h3 className="text-[12px] font-semibold text-zinc-800">
                Recommended content mix
              </h3>
            </div>
            <div className="flex items-center gap-2 h-6 rounded-lg overflow-hidden">
              <div
                className="h-full bg-zinc-900/40 rounded-l-lg flex items-center justify-center text-[9px] font-bold text-zinc-800"
                style={{ width: `${mix.video_pct}%` }}
              >
                Video {mix.video_pct}%
              </div>
              <div
                className="h-full bg-emerald-500/40 flex items-center justify-center text-[9px] font-bold text-emerald-200"
                style={{ width: `${mix.carousel_pct}%` }}
              >
                Carousel {mix.carousel_pct}%
              </div>
              <div
                className="h-full bg-amber-500/40 rounded-r-lg flex items-center justify-center text-[9px] font-bold text-amber-200"
                style={{ width: `${mix.static_pct}%` }}
              >
                Static {mix.static_pct}%
              </div>
            </div>
          </Card>
        )}

        {/* Target segments */}
        {a.target_segments?.length > 0 && (
          <div>
            <SectionHeader
              title="Target segments"
              description={`${a.target_segments.length} audience segments identified`}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-3">
              {a.target_segments.map((seg, i) => (
                <Card key={i} className="p-4 space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="p-1.5 rounded-md bg-amber-500/10">
                      <Users className="h-3.5 w-3.5 text-amber-400" />
                    </div>
                    <h4 className="text-[12px] font-semibold text-zinc-900">
                      {seg.name}
                    </h4>
                  </div>
                  <p className="text-[11px] text-zinc-400">{seg.description}</p>
                  {seg.pain_points?.length > 0 && (
                    <div>
                      <div className="text-[9px] uppercase tracking-wider text-rose-400 font-semibold mb-1">
                        Pain points
                      </div>
                      {seg.pain_points.map((p, j) => (
                        <div
                          key={j}
                          className="text-[10px] text-zinc-500 pl-2 border-l border-rose-500/20 mb-1"
                        >
                          {p}
                        </div>
                      ))}
                    </div>
                  )}
                  {seg.desires?.length > 0 && (
                    <div>
                      <div className="text-[9px] uppercase tracking-wider text-emerald-400 font-semibold mb-1">
                        Desires
                      </div>
                      {seg.desires.map((d, j) => (
                        <div
                          key={j}
                          className="text-[10px] text-zinc-500 pl-2 border-l border-emerald-500/20 mb-1"
                        >
                          {d}
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              ))}
            </div>
          </div>
        )}

        {/* Marketing angles */}
        {a.angles?.length > 0 && (
          <div>
            <SectionHeader
              title="Marketing angles"
              description={`${a.angles.length} angles with hooks and scripts`}
            />
            <div className="space-y-2 mt-3">
              {a.angles.map((angle, i) => {
                const isExpanded = expandedAngle === i;
                const colorCls =
                  ANGLE_TYPE_COLORS[angle.type] ||
                  "bg-zinc-500/10 text-zinc-400 ring-zinc-500/20";
                return (
                  <Card key={i} className="overflow-hidden">
                    <button
                      onClick={() =>
                        setExpandedAngle(isExpanded ? null : i)
                      }
                      className="w-full flex items-center gap-3 px-4 py-3 hover:bg-zinc-50 transition text-left"
                    >
                      <div className="p-1.5 rounded-md bg-zinc-100">
                        <Lightbulb className="h-3.5 w-3.5 text-[#1e40af]" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-[13px] font-semibold text-zinc-900">
                            {angle.name}
                          </span>
                          <span
                            className={`text-[8px] px-1.5 py-0.5 rounded-full ring-1 font-semibold ${colorCls}`}
                          >
                            {angle.type.replace("_", " ")}
                          </span>
                        </div>
                        <div className="text-[11px] text-zinc-500 truncate mt-0.5">
                          {angle.description}
                        </div>
                      </div>
                      <ChevronRight
                        className={`h-3.5 w-3.5 text-zinc-600 transition-transform ${
                          isExpanded ? "rotate-90" : ""
                        }`}
                      />
                    </button>

                    {isExpanded && (
                      <div className="px-4 pb-4 pt-1 border-t border-white/[0.04] space-y-3">
                        {/* Hooks */}
                        <div>
                          <div className="text-[9px] uppercase tracking-wider text-[#1e40af] font-semibold mb-1.5">
                            Hooks ({angle.hooks.length})
                          </div>
                          <div className="space-y-1.5">
                            {angle.hooks.map((hook, j) => (
                              <div
                                key={j}
                                className="group flex items-start gap-2 p-2 rounded-lg bg-zinc-50"
                              >
                                <span className="flex-1 text-[12px] text-zinc-800 leading-relaxed">
                                  &ldquo;{hook}&rdquo;
                                </span>
                                <button
                                  onClick={() => copyHook(hook)}
                                  className="p-1 text-zinc-600 hover:text-zinc-700 opacity-0 group-hover:opacity-100 transition shrink-0"
                                >
                                  <Copy className="h-3 w-3" />
                                </button>
                              </div>
                            ))}
                          </div>
                        </div>

                        {/* Content formats */}
                        {angle.content_formats?.length > 0 && (
                          <div>
                            <div className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">
                              Best formats
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {angle.content_formats.map((f, j) => (
                                <span
                                  key={j}
                                  className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-100 text-zinc-400 ring-1 ring-zinc-200"
                                >
                                  {f.replace("_", " ")}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Example script */}
                        {angle.example_script && (
                          <div>
                            <div className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">
                              Example script
                            </div>
                            <div className="text-[11px] text-zinc-400 bg-zinc-50 rounded-lg p-3 italic leading-relaxed">
                              {angle.example_script}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </Card>
                );
              })}
            </div>
          </div>
        )}
      </div>
    );
  }

  // ── List view ─────────────────────────────────────────────
  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Marketing Angles
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            AI-powered product analysis — segments, angles, hooks, and content strategy
          </p>
        </div>
        <Button
          variant="primary"
          size="md"
          icon={<Sparkles className="h-3.5 w-3.5" />}
          onClick={() => {
            setProductName("");
            setProductDesc("");
            setTargetAudience("");
            setView("analyze");
          }}
        >
          Analyze product
        </Button>
      </div>

      {list === null ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 ? (
        <EmptyState
          icon={<Target className="h-5 w-5" />}
          title="No analyses yet"
          description="Analyze a product to generate marketing angles, hooks, and content strategy"
        />
      ) : (
        <div className="space-y-2">
          {list.map((a) => (
            <Card key={a.id} className="group">
              <button
                onClick={() => openDetail(a.id)}
                className="w-full flex items-center gap-4 px-4 py-3 hover:bg-zinc-50 transition text-left"
              >
                <div className="p-2 rounded-lg bg-gradient-to-br from-violet-500/10 to-rose-500/10">
                  <Target className="h-4 w-4 text-[#1e40af]" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-zinc-900">
                    {a.product_name}
                  </div>
                  <div className="text-[11px] text-zinc-500 truncate mt-0.5">
                    {a.analysis?.summary?.slice(0, 120) || a.product_description?.slice(0, 120)}
                  </div>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span className="text-[11px] text-zinc-500 tnum">
                    {a.analysis?.angles?.length || 0} angles
                  </span>
                  <span className="text-[10px] text-zinc-600 tnum">
                    {new Date(a.created_at * 1000).toLocaleDateString()}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(a.id);
                    }}
                    className="p-1.5 text-zinc-600 hover:text-rose-400 opacity-0 group-hover:opacity-100 transition"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
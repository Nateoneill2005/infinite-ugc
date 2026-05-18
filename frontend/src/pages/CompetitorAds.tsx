/** Competitor Ads — research and analyze competitor ad creatives. */
import { useState, useEffect, useCallback } from "react";
import {
  Plus, Trash2, Sparkles, Search, ExternalLink, ChevronDown, ChevronUp,
} from "lucide-react";
import {
  competitorAds, clients,
  type CompetitorAd, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

export default function CompetitorAdsPage() {
  const [list, setList] = useState<CompetitorAd[]>([]);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [filterClient, setFilterClient] = useState<number | undefined>();
  const [analyzing, setAnalyzing] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [form, setForm] = useState({
    competitor_name: "",
    ad_url: "",
    hook_text: "",
    script_text: "",
    client_id: undefined as number | undefined,
    platform: "meta",
  });

  const load = useCallback(async () => {
    const [a, c] = await Promise.all([
      competitorAds.list(filterClient),
      clients.list(),
    ]);
    setList(a);
    setClientList(c);
  }, [filterClient]);

  useEffect(() => { load(); }, [load]);

  async function handleAnalyze() {
    if (!form.competitor_name.trim()) return;
    setAnalyzing(true);
    try {
      await competitorAds.analyze({
        competitor_name: form.competitor_name,
        ad_url: form.ad_url || undefined,
        hook_text: form.hook_text || undefined,
        script_text: form.script_text || undefined,
        client_id: form.client_id,
      });
      setForm({
        competitor_name: "", ad_url: "", hook_text: "",
        script_text: "", client_id: undefined, platform: "meta",
      });
      toast({ title: "Analysis complete", tone: "emerald" });
      load();
    } catch {
      toast({ title: "Analysis failed", tone: "amber" });
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleDelete(id: number) {
    await competitorAds.delete(id);
    setExpanded(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Competitor Ad Research
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Analyze competitor ads — hooks, scripts, strategy, counter-moves
          </p>
        </div>
        <select
          className="px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
          value={filterClient ?? ""}
          onChange={(e) =>
            setFilterClient(e.target.value ? Number(e.target.value) : undefined)
          }
        >
          <option value="">All clients</option>
          {clientList.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
      </div>

      {/* Analysis form */}
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Analyze Competitor"
          description="Paste ad details — AI breaks down strategy + generates counter hooks"
        />
        <div className="grid grid-cols-2 gap-3">
          <input
            className="px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
            placeholder="Competitor name"
            value={form.competitor_name}
            onChange={(e) => setForm({ ...form, competitor_name: e.target.value })}
          />
          <input
            className="px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
            placeholder="Ad URL (optional)"
            value={form.ad_url}
            onChange={(e) => setForm({ ...form, ad_url: e.target.value })}
          />
        </div>
        <input
          className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
          placeholder="Their hook text (first line of ad)"
          value={form.hook_text}
          onChange={(e) => setForm({ ...form, hook_text: e.target.value })}
        />
        <textarea
          className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px] h-24"
          placeholder="Their full ad script (paste everything)"
          value={form.script_text}
          onChange={(e) => setForm({ ...form, script_text: e.target.value })}
        />
        <Button onClick={handleAnalyze} disabled={analyzing || !form.competitor_name.trim()}>
          <Sparkles className="h-3.5 w-3.5 mr-1" />
          {analyzing ? "Analyzing..." : "Analyze Competitor"}
        </Button>
      </Card>

      {/* Results */}
      <div className="space-y-3">
        {list.map((ad) => {
          const isExpanded = expanded === ad.id;
          const analysis = ad.analysis as Record<string, unknown>;
          return (
            <Card key={ad.id} className="overflow-hidden">
              <div
                role="button"
                tabIndex={0}
                className="flex items-center justify-between p-4 cursor-pointer hover:bg-white/[0.02] transition"
                onClick={() => setExpanded(isExpanded ? null : ad.id)}
                onKeyDown={(e) => e.key === "Enter" && setExpanded(isExpanded ? null : ad.id)}
              >
                <div className="flex items-center gap-3">
                  <Search className="h-4 w-4 text-red-400" />
                  <div>
                    <h3 className="text-[13px] font-semibold text-zinc-100">
                      {ad.competitor_name}
                    </h3>
                    <p className="text-[10px] text-zinc-500">
                      {ad.platform} · {ad.media_type} ·{" "}
                      {new Date(ad.scraped_at * 1000).toLocaleDateString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {ad.ad_url && (
                    <a
                      href={ad.ad_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(e) => e.stopPropagation()}
                      className="p-1 text-zinc-600 hover:text-blue-400 transition"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                  <button
                    onClick={(e) => { e.stopPropagation(); handleDelete(ad.id); }}
                    className="p-1 text-zinc-600 hover:text-red-400 transition"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                  {isExpanded ? (
                    <ChevronUp className="h-4 w-4 text-zinc-500" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-zinc-500" />
                  )}
                </div>
              </div>

              {isExpanded && (
                <div className="border-t border-white/[0.04] p-4 space-y-4">
                  {ad.hook_text && (
                    <div>
                      <Label>Their Hook</Label>
                      <p className="text-[13px] text-zinc-200 font-medium">&ldquo;{ad.hook_text}&rdquo;</p>
                    </div>
                  )}

                  {analysis && !analysis.error && (
                    <div className="grid grid-cols-2 gap-4">
                      <AnalysisBlock label="Hook Type" value={String(analysis.hook_type || "—")} />
                      <AnalysisBlock label="Target Audience" value={String(analysis.target_audience || "—")} />
                      <AnalysisBlock label="Est. CTR" value={String(analysis.estimated_ctr_range || "—")} />
                      <AnalysisBlock label="CTA Analysis" value={String(analysis.cta_analysis || "—")} />

                      {Array.isArray(analysis.emotional_triggers) && (
                        <div className="col-span-2">
                          <Label>Emotional Triggers</Label>
                          <div className="flex flex-wrap gap-1 mt-1">
                            {(analysis.emotional_triggers as string[]).map((t, i) => (
                              <span key={i} className="text-[10px] px-2 py-0.5 rounded-full bg-pink-500/15 text-pink-300">
                                {t}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      <ListBlock label="Strengths" items={analysis.strengths as string[]} color="emerald" />
                      <ListBlock label="Weaknesses" items={analysis.weaknesses as string[]} color="red" />

                      {typeof analysis.counter_strategy === "string" && (
                        <div className="col-span-2">
                          <Label>Counter Strategy</Label>
                          <p className="text-[12px] text-zinc-300 mt-1">{String(analysis.counter_strategy)}</p>
                        </div>
                      )}

                      {Array.isArray(analysis.suggested_hooks) && (
                        <div className="col-span-2">
                          <Label>Counter Hooks (to outperform)</Label>
                          <div className="space-y-1 mt-1">
                            {(analysis.suggested_hooks as string[]).map((h, i) => (
                              <div key={i} className="flex items-start gap-2 text-[12px]">
                                <span className="text-violet-400 font-bold">#{i + 1}</span>
                                <span className="text-zinc-300">{h}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider block">
      {children}
    </span>
  );
}

function AnalysisBlock({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <Label>{label}</Label>
      <p className="text-[12px] text-zinc-300 mt-0.5">{value}</p>
    </div>
  );
}

function ListBlock({
  label, items, color,
}: { label: string; items?: string[]; color: string }) {
  if (!items || !Array.isArray(items)) return null;
  return (
    <div>
      <Label>{label}</Label>
      <ul className="space-y-0.5 mt-1">
        {items.map((item, i) => (
          <li key={i} className={`text-[11px] text-zinc-300 flex items-start gap-1`}>
            <span className={`text-${color}-400 mt-0.5`}>&bull;</span> {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Competitor Ads — research and analyze competitor ad creatives. */
import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  Plus, Trash2, Sparkles, Search, ExternalLink, ChevronDown, ChevronUp, Wand2, Loader2, X,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { saveStudioConcept, STUDIO_BUILD_PATH } from "@/lib/studioHandoff";
import {
  competitorAds, clients,
  type CompetitorAd, type ClientWorkspace, type MetaAdLibraryAd,
  type ConfiguredCompetitorTarget,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";
import { BrandFilterSelect } from "@/components/BrandSelect";
import { useClientContext } from "@/hooks/useClientContext";
import { brandDisplayName } from "@/lib/brandLabels";
import { MetaAdCreativePreview } from "@/components/MetaAdCreativePreview";
import { metaAdHasMedia } from "@/lib/metaAdPreview";

type CompetitorScrapeResponse = {
  count?: number;
  persisted?: boolean;
  auto_analyze?: boolean;
  analyzed_count?: number;
  analyze_failed_count?: number;
  analyze_errors?: string[];
  analyze_blocked?: boolean;
  message?: string;
  blocked?: boolean;
  saved_ids?: number[];
  items?: MetaAdLibraryAd[];
};

function mapSavedIdsByAdId(items: MetaAdLibraryAd[], savedIds?: number[]) {
  const map: Record<string, number> = {};
  if (!savedIds?.length || !items?.length) return map;
  items.forEach((item, i) => {
    const id = savedIds[i];
    if (id != null && item.ad_id) map[item.ad_id] = id;
  });
  return map;
}

function competitorHasAnalysis(analysis: Record<string, unknown>) {
  return Boolean(
    analysis &&
    !analysis.error &&
    (analysis.hook_type || analysis.why_it_works || analysis.counter_strategy),
  );
}

function competitorWatchedVideo(analysis: Record<string, unknown>) {
  return (
    analysis.watched_video === true ||
    analysis.video_analyzed === true ||
    analysis.analysis_source === "video"
  );
}

function scrapeAnalyzeToastTitle(res: CompetitorScrapeResponse) {
  const scraped = res.count ?? 0;
  const analyzed = res.analyzed_count ?? 0;
  const failed = res.analyze_failed_count ?? 0;
  if (scraped > 0 && res.auto_analyze) {
    return `${scraped} scraped · ${analyzed} analyzed${failed ? ` · ${failed} failed` : ""}`;
  }
  return scraped > 0 ? `Found ${scraped} competitor ads` : "Scrape complete";
}

export default function CompetitorAdsPage() {
  const navigate = useNavigate();
  const { clientId: globalClientId, clientList: contextClientList } = useClientContext();
  const [list, setList] = useState<CompetitorAd[]>([]);
  const [remixingId, setRemixingId] = useState<number | null>(null);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [filterClient, setFilterClient] = useState<number | undefined>();
  const activeFilter = globalClientId ?? filterClient;
  const [configuredTargets, setConfiguredTargets] = useState<ConfiguredCompetitorTarget[]>([]);
  const [filterCompetitor, setFilterCompetitor] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzingLabel, setAnalyzingLabel] = useState("Analyzing...");
  const [scraping, setScraping] = useState(false);
  const [scrapingConfigured, setScrapingConfigured] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [scrapeResults, setScrapeResults] = useState<MetaAdLibraryAd[]>([]);
  const [savedIdByAdId, setSavedIdByAdId] = useState<Record<string, number>>({});
  const [form, setForm] = useState({
    competitor_name: "",
    ad_url: "",
    hook_text: "",
    script_text: "",
    client_id: undefined as number | undefined,
    platform: "meta",
  });
  const [scrapeForm, setScrapeForm] = useState({
    brand_name: "",
    direct_competitor: "",
    page_id: "",
    country: "US",
    limit: "8",
    persist: true,
    creative_type: "video,image",
  });
  const [scrapeCompetitors, setScrapeCompetitors] = useState<string[]>([]);
  const [scrapeSource, setScrapeSource] = useState<"config" | "llm" | "manual" | "none" | "">("");
  const [scrapeSearchQueries, setScrapeSearchQueries] = useState<Record<string, string>>({});
  const [resolvingCompetitors, setResolvingCompetitors] = useState(false);
  const [competitorDraft, setCompetitorDraft] = useState("");
  const [suggestionsBrandKey, setSuggestionsBrandKey] = useState("");
  const [showDirectScrape, setShowDirectScrape] = useState(false);
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3>(1);
  const [pickScrapeAttempted, setPickScrapeAttempted] = useState(false);
  const [showManualAnalyze, setShowManualAnalyze] = useState(false);

  const wizardLabels = ["Who to copy", "Scrape", "Pick & remix"] as const;

  const load = useCallback(async () => {
    try {
      const [a, c, cfg] = await Promise.all([
        competitorAds.list(activeFilter),
        clients.list(),
        competitorAds.configured(activeFilter).catch(() => ({ targets: [] })),
      ]);
      setList(a);
      setClientList(c.length ? c : contextClientList);
      setConfiguredTargets(cfg.targets || []);
    } catch {
      setList([]);
      setConfiguredTargets([]);
    }
  }, [activeFilter, contextClientList]);

  useEffect(() => {
    setFilterClient(globalClientId);
  }, [globalClientId]);

  useEffect(() => { load(); }, [load]);

  const activeBrand = activeFilter
    ? clientList.find((c) => c.id === activeFilter)
    : undefined;

  useEffect(() => {
    if (!activeBrand) return;
    setScrapeForm((prev) => ({
      ...prev,
      brand_name: prev.brand_name.trim() ? prev.brand_name : activeBrand.name,
    }));
  }, [activeBrand?.id, activeBrand?.name]);

  const brandKey = `${activeFilter ?? ""}:${scrapeForm.brand_name.trim().toLowerCase()}`;

  const refreshResolvedCompetitors = useCallback(async () => {
    const brand = scrapeForm.brand_name.trim();
    if (!brand && !activeFilter) {
      setScrapeCompetitors([]);
      setScrapeSource("");
      setScrapeSearchQueries({});
      setSuggestionsBrandKey("");
      return;
    }
    const requestKey = `${activeFilter ?? ""}:${brand.toLowerCase()}`;
    setResolvingCompetitors(true);
    try {
      const res = await competitorAds.resolveCompetitors({
        brand_name: brand || undefined,
        client_id: activeFilter,
        allow_llm: true,
      });
      if (requestKey !== `${activeFilter ?? ""}:${scrapeForm.brand_name.trim().toLowerCase()}`) {
        return;
      }
      setScrapeCompetitors(res.competitors || res.keywords || []);
      setScrapeSource((res.source as typeof scrapeSource) || "");
      setSuggestionsBrandKey(requestKey);
      const q: Record<string, string> = {};
      for (const t of res.targets || []) {
        const name = (t.competitor || t.name || "").trim();
        const meta = (t.meta_search_query || "").trim();
        if (name && meta) q[name] = meta;
      }
      setScrapeSearchQueries(q);
    } catch {
      if (requestKey !== `${activeFilter ?? ""}:${scrapeForm.brand_name.trim().toLowerCase()}`) {
        return;
      }
      const fromConfig = configuredTargets
        .filter((t) => !activeFilter || t.client_id === activeFilter)
        .map((t) => t.competitor);
      setScrapeCompetitors(fromConfig);
      setScrapeSource(fromConfig.length ? "config" : "");
      setScrapeSearchQueries({});
      setSuggestionsBrandKey(requestKey);
    } finally {
      setResolvingCompetitors(false);
    }
  }, [scrapeForm.brand_name, activeFilter, configuredTargets]);

  useEffect(() => {
    const brand = scrapeForm.brand_name.trim();
    if (!brand && !activeFilter) {
      setScrapeCompetitors([]);
      setScrapeSource("");
      setScrapeSearchQueries({});
      setSuggestionsBrandKey("");
      return;
    }
    if (brandKey !== suggestionsBrandKey) {
      setScrapeCompetitors([]);
      setScrapeSource("");
      setScrapeSearchQueries({});
    }
    const timer = window.setTimeout(() => {
      refreshResolvedCompetitors();
    }, 450);
    return () => window.clearTimeout(timer);
  }, [brandKey, activeFilter, refreshResolvedCompetitors]);

  function removeScrapeCompetitor(name: string) {
    setScrapeCompetitors((prev) => prev.filter((c) => c !== name));
    setScrapeSearchQueries((prev) => {
      const next = { ...prev };
      delete next[name];
      return next;
    });
    if (scrapeSource && scrapeSource !== "manual") setScrapeSource("manual");
  }

  function addScrapeCompetitor(name: string) {
    const trimmed = name.trim();
    if (!trimmed) return;
    setScrapeCompetitors((prev) => {
      if (prev.some((c) => c.toLowerCase() === trimmed.toLowerCase())) return prev;
      return [...prev, trimmed];
    });
    setScrapeSearchQueries((prev) => ({
      ...prev,
      [trimmed]: prev[trimmed] || trimmed,
    }));
    if (scrapeSource && scrapeSource !== "manual") setScrapeSource("manual");
  }

  const scrapeCompetitorPayload = scrapeCompetitors.length > 0 ? scrapeCompetitors : undefined;

  const competitorNames = Array.from(
    new Set(list.map((ad) => ad.competitor_name).filter(Boolean)),
  ).sort();
  const visibleList = filterCompetitor
    ? list.filter(
        (ad) => ad.competitor_name.toLowerCase() === filterCompetitor.toLowerCase(),
      )
    : list;

  async function handleAnalyze() {
    if (!form.competitor_name.trim()) return;
    setAnalyzing(true);
    setAnalyzingLabel("Analyzing...");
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

  async function handleRemix(ad: CompetitorAd) {
    setRemixingId(ad.id);
    trackProductEvent("competitor_remix", {
      feature: "competitor_ads",
      metadata: { ad_id: ad.id, competitor: ad.competitor_name },
    });
    try {
      const res = await competitorAds.remix(ad.id);
      const concept = res.concept || res.navigate?.concept;
      if (concept) saveStudioConcept(concept);
      toast({
        title: "Remix ready",
        description: res.navigate?.message || "Opening Infinite UGC studio",
        tone: "emerald",
      });
      navigate(res.navigate?.path || STUDIO_BUILD_PATH);
    } catch {
      toast({ title: "Remix failed", tone: "rose" });
    } finally {
      setRemixingId(null);
    }
  }

  async function handleScrapeCompetitors(navigateToPick = false) {
    const brand = scrapeForm.brand_name.trim() || activeBrand?.name || "";
    if (!brand && !activeFilter) {
      toast({ title: "Enter your brand name", tone: "amber" });
      return;
    }
    if (navigateToPick) {
      setWizardStep(3);
      setPickScrapeAttempted(true);
      setScrapeResults([]);
      setSavedIdByAdId({});
    }
    setScraping(true);
    trackProductEvent("competitor_search", {
      feature: "competitor_ads",
      metadata: {
        brand: brand || undefined,
        client_id: activeFilter,
        competitor_count: scrapeCompetitorPayload?.length ?? 0,
        source: "configured",
      },
    });
    try {
      const res = await competitorAds.scrapeConfigured({
        brand_name: brand || undefined,
        client_id: activeFilter,
        country: (scrapeForm.country || "US").trim() || "US",
        limit: Number(scrapeForm.limit) || 8,
        persist: scrapeForm.persist,
        auto_analyze: scrapeForm.persist,
        allow_llm: true,
        creative_type: scrapeForm.creative_type,
        competitors: scrapeCompetitorPayload,
      });
      const names = res.competitors || res.keywords || [];
      if (names.length) setScrapeCompetitors(names);
      setScrapeSource((res.source as typeof scrapeSource) || scrapeSource);
      setScrapeResults(res.items || []);
      setSavedIdByAdId(mapSavedIdsByAdId(res.items || [], res.saved_ids));
      setScrapeSearchQueries(res.search_queries || {});
      if (res.persisted) load();
      if (res.filtered?.text_only) {
        toast({
          title: "Filtered text-only ads",
          description: `${res.filtered.text_only} Meta ads were skipped because they had no image/video/thumbnail.`,
          tone: "amber",
        });
      }
      toast({
        title: scrapeAnalyzeToastTitle(res),
        description: res.analyze_blocked
          ? res.message || "Set GEMINI_API_KEY or ANTHROPIC/OPENAI keys to auto-analyze."
          : res.blocked
            ? "Meta blocked this server — set META_AD_LIBRARY_PROXY (residential proxy)."
            : [
                names.length ? `Scraped: ${names.join(", ")}` : null,
                res.analyze_errors?.length ? res.analyze_errors.slice(0, 2).join("; ") : null,
                res.message,
              ]
                .filter(Boolean)
                .join(" · ") || undefined,
        tone:
          res.analyze_blocked || (res.analyze_failed_count ?? 0) > 0
            ? "amber"
            : res.blocked
              ? "amber"
              : res.count
                ? "emerald"
                : "amber",
      });
    } catch (e) {
      toast({
        title: "Could not scrape competitors",
        description:
          e instanceof Error
            ? e.message
            : "Add competitors on the brand workspace or check LLM API keys.",
        tone: "amber",
      });
    } finally {
      setScraping(false);
    }
  }

  async function handleScrapeDirectCompetitor() {
    const q = scrapeForm.direct_competitor.trim();
    const pageId = scrapeForm.page_id.trim();
    if (!q && !pageId) {
      toast({ title: "Enter a competitor name or Page ID", tone: "amber" });
      return;
    }
    setScraping(true);
    trackProductEvent("competitor_search", {
      feature: "competitor_ads",
      metadata: {
        query: q || undefined,
        page_id: pageId || undefined,
        client_id: activeFilter,
        source: "direct",
      },
    });
    try {
      const res = await competitorAds.scrapeMeta({
        query: q || undefined,
        page_id: pageId || undefined,
        country: (scrapeForm.country || "US").trim() || "US",
        limit: Number(scrapeForm.limit) || 12,
        client_id: activeFilter,
        persist: scrapeForm.persist,
        auto_analyze: scrapeForm.persist,
        creative_type: scrapeForm.creative_type,
      });
      setScrapeResults(res.items || []);
      setSavedIdByAdId(mapSavedIdsByAdId(res.items || [], res.saved_ids));
      if (res.persisted) load();
      if (res.filtered?.text_only) {
        toast({
          title: "Filtered text-only ads",
          description: `${res.filtered.text_only} Meta ads were skipped because they had no image/video/thumbnail.`,
          tone: "amber",
        });
      }
      toast({
        title: scrapeAnalyzeToastTitle(res),
        description: res.analyze_blocked
          ? res.message || "Set GEMINI_API_KEY or ANTHROPIC/OPENAI keys to auto-analyze."
          : res.blocked
            ? "Meta blocked this server — set META_AD_LIBRARY_PROXY (residential proxy)."
            : [
                res.sources?.join(" + "),
                res.analyze_errors?.length ? res.analyze_errors.slice(0, 2).join("; ") : null,
                res.message,
              ]
                .filter(Boolean)
                .join(" · ") || undefined,
        tone:
          res.analyze_blocked || (res.analyze_failed_count ?? 0) > 0
            ? "amber"
            : res.blocked
              ? "amber"
              : res.count
                ? "emerald"
                : "amber",
      });
    } catch {
      toast({ title: "Scrape failed", tone: "rose" });
    } finally {
      setScraping(false);
    }
  }

  async function handleAnalyzeScraped(ad: MetaAdLibraryAd) {
    const competitor = (ad.page_name || scrapeForm.direct_competitor || "Competitor").trim();
    if (!competitor) return;
    setAnalyzing(true);
    setAnalyzingLabel(ad.media_type === "video" ? "Analyzing video..." : "Analyzing image...");
    try {
      await competitorAds.analyze({
        competitor_name: competitor,
        competitor_ad_id: savedIdByAdId[ad.ad_id],
        ad_url: ad.ad_snapshot_url || undefined,
        hook_text: ad.hook || undefined,
        script_text: ad.text || undefined,
        client_id: activeFilter,
        media_url: ad.media_url || undefined,
        media_type: ad.media_type || undefined,
        raw: ad.raw || undefined,
      });
      toast({ title: "Analysis complete", tone: "emerald" });
      load();
    } catch {
      toast({ title: "Analysis failed", tone: "amber" });
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleScrapeConfigured() {
    const brand = scrapeForm.brand_name.trim() || activeBrand?.name || "";
    setScrapingConfigured(true);
    try {
      const res = await competitorAds.scrapeConfigured({
        brand_name: brand || undefined,
        client_id: activeFilter,
        country: (scrapeForm.country || "US").trim() || "US",
        limit: Number(scrapeForm.limit) || 8,
        persist: scrapeForm.persist,
        auto_analyze: scrapeForm.persist,
        allow_llm: true,
        creative_type: scrapeForm.creative_type,
        competitors: scrapeCompetitorPayload,
      });
      const names = res.competitors || res.keywords || [];
      if (names.length) setScrapeCompetitors(names);
      setScrapeResults(res.items || []);
      setSavedIdByAdId(mapSavedIdsByAdId(res.items || [], res.saved_ids));
      setScrapeSearchQueries(res.search_queries || {});
      if (res.persisted) load();
      if (res.filtered?.text_only) {
        toast({
          title: "Filtered text-only ads",
          description: `${res.filtered.text_only} Meta ads were skipped because they had no image/video/thumbnail.`,
          tone: "amber",
        });
      }
      toast({
        title: scrapeAnalyzeToastTitle(res),
        description: res.analyze_blocked
          ? res.message || "Set GEMINI_API_KEY or ANTHROPIC/OPENAI keys to auto-analyze."
          : res.blocked
            ? "Meta blocked this server — set META_AD_LIBRARY_PROXY."
            : [
                names.length ? names.join(", ") : null,
                res.analyze_errors?.length ? res.analyze_errors.slice(0, 2).join("; ") : null,
                res.message,
              ]
                .filter(Boolean)
                .join(" · ") || undefined,
        tone:
          res.analyze_blocked || (res.analyze_failed_count ?? 0) > 0
            ? "amber"
            : res.blocked
              ? "amber"
              : res.count
                ? "emerald"
                : "amber",
      });
    } catch (e) {
      toast({
        title: "Could not scrape competitors",
        description:
          e instanceof Error
            ? e.message
            : 'Add config.competitors or a notes line "Competitors: A, B" on the brand.',
        tone: "amber",
      });
    } finally {
      setScrapingConfigured(false);
    }
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Competitor Ad Research
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            3 steps — brand, scrape Meta ads, remix a winner into UGC Studio
          </p>
        </div>
        <BrandFilterSelect
          value={globalClientId ?? filterClient}
          onChange={setFilterClient}
          brands={clientList}
          disabled={globalClientId !== undefined}
        />
      </div>
      </BlurFade>

      <Card className="p-4">
        <div className="flex items-center gap-1">
          {wizardLabels.map((label, i) => {
            const step = (i + 1) as 1 | 2 | 3;
            return (
              <button
                key={label}
                type="button"
                onClick={() => setWizardStep(step)}
                className={`flex-1 rounded-md px-2 py-2 text-[10px] font-semibold uppercase tracking-wide transition ${
                  wizardStep === step
                    ? "bg-zinc-900 text-white"
                    : wizardStep > step
                      ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                      : "bg-zinc-100 text-zinc-500"
                }`}
              >
                {i + 1}. {label}
              </button>
            );
          })}
        </div>
      </Card>

      {configuredTargets.length > 0 && wizardStep >= 2 && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="Configured competitors"
            description={
              activeFilter
                ? "Tracked for this brand workspace (from brand config or notes)"
                : "Tracked across all brand workspaces — scrape to refresh the library"
            }
          />
          <div className="flex flex-wrap gap-2">
            {Array.from(
              new Map(
                configuredTargets.map((t) => [t.competitor.toLowerCase(), t]),
              ).values(),
            ).map((t) => (
              <span
                key={`${t.client_id}-${t.competitor}`}
                className="text-[11px] px-2 py-1 rounded-full bg-zinc-100 text-zinc-700 border border-zinc-200"
              >
                {t.competitor}
                {!activeFilter && (
                  <span className="text-zinc-400 ml-1">
                    · {brandDisplayName(t.client_id, clientList)}
                  </span>
                )}
              </span>
            ))}
          </div>
          <Button
            variant="secondary"
            onClick={handleScrapeConfigured}
            disabled={scrapingConfigured || scraping}
          >
            <Search className="h-3.5 w-3.5 mr-1" />
            {scrapingConfigured ? "Scraping all..." : "Scrape all configured competitors"}
          </Button>
        </Card>
      )}

      {competitorNames.length > 1 && wizardStep === 3 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] text-zinc-500 font-medium">
            Previously scraped · filter library:
          </span>
          <button
            type="button"
            onClick={() => setFilterCompetitor("")}
            className={`text-[11px] px-2 py-1 rounded-full border transition ${
              !filterCompetitor
                ? "bg-zinc-900 text-white border-zinc-900"
                : "bg-white text-zinc-600 border-zinc-200 hover:border-zinc-300"
            }`}
          >
            All
          </button>
          {competitorNames.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => setFilterCompetitor(name)}
              className={`text-[11px] px-2 py-1 rounded-full border transition ${
                filterCompetitor === name
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-white text-zinc-600 border-zinc-200 hover:border-zinc-300"
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      )}

      {wizardStep === 1 && (
      <Card className="p-4 space-y-4">
        <SectionHeader
          title="Step 1 — Who to copy"
          description="Pick your brand workspace and confirm which competitors we'll track."
        />
        <div>
          <label className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider mb-1 block">
            Your brand
          </label>
          <input
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="e.g. Klover"
            value={scrapeForm.brand_name}
            onChange={(e) => setScrapeForm({ ...scrapeForm, brand_name: e.target.value })}
          />
        </div>
        <SuggestedCompetitorsEditor
          competitors={scrapeCompetitors}
          source={scrapeSource}
          resolving={resolvingCompetitors}
          searchQueries={scrapeSearchQueries}
          draft={competitorDraft}
          onDraftChange={setCompetitorDraft}
          onRemove={removeScrapeCompetitor}
          onAdd={addScrapeCompetitor}
        />
        <Button
          onClick={() => setWizardStep(2)}
          disabled={
            (!scrapeForm.brand_name.trim() && !activeFilter)
            || resolvingCompetitors
            || (scrapeCompetitors.length === 0 && !resolvingCompetitors)
          }
        >
          Next: scrape ads
        </Button>
      </Card>
      )}

      {wizardStep === 2 && (
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Step 2 — Scrape competitor ads"
          description="We pull competitors' Meta ads (not your own). Text-only ads are filtered out."
        />
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider mb-1 block">
              Your brand
            </label>
            <p className="w-full px-3 py-2 rounded-lg bg-zinc-50 border border-zinc-200 text-zinc-900 text-[13px]">
              {scrapeForm.brand_name.trim() || activeBrand?.name || "—"}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3 items-end">
            <div>
              <label className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider mb-1 block">
                Country
              </label>
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="US"
                value={scrapeForm.country}
                onChange={(e) => setScrapeForm({ ...scrapeForm, country: e.target.value })}
              />
            </div>
            <div>
              <label className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider mb-1 block">
                Max ads / competitor
              </label>
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="8"
                value={scrapeForm.limit}
                onChange={(e) => setScrapeForm({ ...scrapeForm, limit: e.target.value })}
              />
            </div>
          </div>
        </div>

        <SuggestedCompetitorsEditor
          competitors={scrapeCompetitors}
          source={scrapeSource}
          resolving={resolvingCompetitors}
          searchQueries={scrapeSearchQueries}
          draft={competitorDraft}
          onDraftChange={setCompetitorDraft}
          onRemove={removeScrapeCompetitor}
          onAdd={addScrapeCompetitor}
          showMetaQueries
        />

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-[12px] text-zinc-700 select-none">
            <input
              type="checkbox"
              checked={scrapeForm.persist}
              onChange={(e) => setScrapeForm({ ...scrapeForm, persist: e.target.checked })}
            />
            Save to Competitor Ads
          </label>
          <button
            type="button"
            className="text-[12px] text-zinc-500 hover:text-zinc-800 underline-offset-2 hover:underline"
            onClick={() => setShowDirectScrape((v) => !v)}
          >
            {showDirectScrape ? "Hide" : "Advanced: scrape one competitor"}
          </button>
        </div>

        {showDirectScrape && (
          <div className="pt-2 border-t border-zinc-100 space-y-3">
            <p className="text-[12px] text-zinc-500">
              Use this only when you already know the exact competitor page to pull.
            </p>
            <div className="grid grid-cols-2 gap-3">
              <input
                className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="Competitor to scrape (e.g. Earnin)"
                value={scrapeForm.direct_competitor}
                onChange={(e) =>
                  setScrapeForm({ ...scrapeForm, direct_competitor: e.target.value })
                }
              />
              <input
                className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="Meta Page ID (optional)"
                value={scrapeForm.page_id}
                onChange={(e) => setScrapeForm({ ...scrapeForm, page_id: e.target.value })}
              />
            </div>
            <Button
              variant="secondary"
              onClick={handleScrapeDirectCompetitor}
              disabled={scraping}
            >
              <Search className="h-3.5 w-3.5 mr-1" />
              {scraping ? "Scraping..." : "Scrape this competitor only"}
            </Button>
          </div>
        )}

        <div className="flex gap-2 pt-2">
          <Button variant="secondary" onClick={() => setWizardStep(1)} disabled={scraping}>
            Back
          </Button>
          <Button
            onClick={() => handleScrapeCompetitors(true)}
            disabled={
              scraping
              || scrapingConfigured
              || resolvingCompetitors
              || scrapeCompetitors.length === 0
              || (!scrapeForm.brand_name.trim() && !activeFilter)
            }
          >
            {scraping ? "Scraping..." : "Next: pick an ad"}
          </Button>
        </div>
      </Card>
      )}

      {wizardStep === 3 && (
      <>
      <SectionHeader
        title="Step 3 — Pick an ad to remix"
        description="Remix a saved competitor ad into UGC Studio Build, or analyze a fresh scrape first."
      />
      {scraping && (
        <Card className="p-10 flex flex-col items-center justify-center gap-3">
          <Loader2 className="h-8 w-8 animate-spin text-zinc-400" />
          <p className="text-[13px] text-zinc-600">Scraping competitor ads from Meta…</p>
          <p className="text-[11px] text-zinc-400">
            {scrapeCompetitors.length > 0
              ? `Checking ${scrapeCompetitors.join(", ")}`
              : "Finding competitors and pulling creatives"}
          </p>
        </Card>
      )}
      {!scraping && pickScrapeAttempted && scrapeResults.length === 0 && (
        <Card className="p-6 text-center">
          <p className="text-[13px] text-zinc-600">No ads found in this scrape.</p>
          <p className="text-[11px] text-zinc-400 mt-1">
            Try different competitors on step 1, or use Advanced scrape on step 2.
          </p>
        </Card>
      )}
      {!scraping && scrapeResults.length > 0 && (
          <div className="pt-2">
            <div className="text-[11px] text-zinc-500 font-semibold uppercase tracking-wider mb-2">
              Latest scrape results
            </div>
            <div className="grid grid-cols-3 gap-3">
              {scrapeResults.slice(0, 12).map((ad) => (
                <Card key={ad.ad_id} className="p-3 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[12px] font-semibold text-zinc-900 truncate">
                        {ad.page_name || "Meta Ad"}
                      </div>
                      <div className="text-[10px] text-zinc-500">
                        {ad.media_type} {ad.start_date ? `· ${ad.start_date}` : ""}
                      </div>
                    </div>
                    {ad.ad_snapshot_url && (
                      <a
                        href={ad.ad_snapshot_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-1 text-zinc-600 hover:text-blue-400 transition"
                        title="Open in Ad Library"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>

                  <MetaAdCreativePreview ad={ad} alt={ad.page_name || "Meta ad"} />
                  {!metaAdHasMedia(ad) && (
                    <span className="text-[10px] text-amber-700 font-medium">
                      Caption only — no creative URL from Meta
                    </span>
                  )}

                  <div className="text-[11px] text-zinc-700 line-clamp-3">
                    {ad.hook || ad.text || "—"}
                  </div>

                  <div className="flex items-center gap-2 pt-1">
                    <Button
                      size="sm"
                      onClick={() => handleAnalyzeScraped(ad)}
                      disabled={analyzing}
                      icon={<Sparkles className="h-3 w-3" />}
                    >
                      {analyzing ? analyzingLabel : "Analyze"}
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          </div>
        )}

      <div className="flex gap-2 mb-3">
        <Button variant="secondary" onClick={() => setWizardStep(2)} disabled={scraping}>
          Back to scrape
        </Button>
      </div>

      {/* Analysis form — advanced */}
      {!showManualAnalyze ? (
        <button
          type="button"
          className="text-[12px] text-zinc-500 hover:text-zinc-800 underline-offset-2 hover:underline mb-3"
          onClick={() => setShowManualAnalyze(true)}
        >
          Advanced: paste hook / script manually
        </button>
      ) : (
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Analyze Competitor (manual)"
          description="Paste ad details — AI breaks down strategy + generates counter hooks"
        />
        <div className="grid grid-cols-2 gap-3">
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Competitor name"
            value={form.competitor_name}
            onChange={(e) => setForm({ ...form, competitor_name: e.target.value })}
          />
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Ad URL (optional)"
            value={form.ad_url}
            onChange={(e) => setForm({ ...form, ad_url: e.target.value })}
          />
        </div>
        <input
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
          placeholder="Their hook text (first line of ad)"
          value={form.hook_text}
          onChange={(e) => setForm({ ...form, hook_text: e.target.value })}
        />
        <textarea
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-24"
          placeholder="Their full ad script (paste everything)"
          value={form.script_text}
          onChange={(e) => setForm({ ...form, script_text: e.target.value })}
        />
        <Button onClick={handleAnalyze} disabled={analyzing || !form.competitor_name.trim()}>
          <Sparkles className="h-3.5 w-3.5 mr-1" />
          {analyzing ? analyzingLabel : "Analyze Competitor"}
        </Button>
      </Card>
      )}

      {/* Results */}
      <div className="space-y-3">
        {visibleList.map((ad) => {
          const isExpanded = expanded === ad.id;
          const analysis = ad.analysis as Record<string, unknown>;
          const analyzed = competitorHasAnalysis(analysis);
          return (
            <Card key={ad.id} className="overflow-hidden">
              <div
                role="button"
                tabIndex={0}
                className="flex items-center justify-between p-4 cursor-pointer hover:bg-zinc-50 transition"
                onClick={() => setExpanded(isExpanded ? null : ad.id)}
                onKeyDown={(e) => e.key === "Enter" && setExpanded(isExpanded ? null : ad.id)}
              >
                <div className="flex items-center gap-3">
                  <Search className="h-4 w-4 text-red-400" />
                  <div>
                    <h3 className="text-[13px] font-semibold text-zinc-900">
                      {ad.competitor_name}
                    </h3>
                    <p className="text-[10px] text-zinc-500">
                      {brandDisplayName(ad.client_id, clientList)} · {ad.platform} ·{" "}
                      {ad.media_type} ·{" "}
                      {new Date(ad.scraped_at * 1000).toLocaleDateString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
                      analyzed
                        ? "bg-emerald-500/15 text-emerald-700"
                        : "bg-zinc-200 text-zinc-600"
                    }`}
                  >
                    {analyzed ? "Analyzed" : "Pending"}
                  </span>
                  {analyzed && competitorWatchedVideo(analysis) && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full font-medium bg-emerald-500/10 text-emerald-600">
                      Watched video
                    </span>
                  )}
                  {analyzed && !competitorWatchedVideo(analysis) && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full font-medium bg-amber-500/10 text-amber-700">
                      Caption-only
                    </span>
                  )}
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={remixingId === ad.id}
                    icon={<Wand2 className="h-3 w-3" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleRemix(ad);
                    }}
                  >
                    Remix
                  </Button>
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
                      <p className="text-[13px] text-zinc-800 font-medium">&ldquo;{ad.hook_text}&rdquo;</p>
                    </div>
                  )}

                  {analyzed && typeof analysis.why_it_works === "string" && analysis.why_it_works && (
                    <div>
                      <Label>Why it works</Label>
                      <p className="text-[12px] text-zinc-700 mt-1 leading-relaxed">
                        {String(analysis.why_it_works)}
                      </p>
                    </div>
                  )}

                  {analyzed && typeof analysis.visual_notes === "string" && analysis.visual_notes && (
                    <div>
                      <Label>Visual notes</Label>
                      <p className="text-[12px] text-zinc-700 mt-1 leading-relaxed">
                        {String(analysis.visual_notes)}
                      </p>
                    </div>
                  )}

                  {analyzed && (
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
                          <p className="text-[12px] text-zinc-700 mt-1">{String(analysis.counter_strategy)}</p>
                        </div>
                      )}

                      {Array.isArray(analysis.suggested_hooks) && (
                        <div className="col-span-2">
                          <Label>Counter Hooks (to outperform)</Label>
                          <div className="space-y-1 mt-1">
                            {(analysis.suggested_hooks as string[]).map((h, i) => (
                              <div key={i} className="flex items-start gap-2 text-[12px]">
                                <span className="text-[#1e40af] font-bold">#{i + 1}</span>
                                <span className="text-zinc-700">{h}</span>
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
      </>
      )}
    </div>
  );
}

function SuggestedCompetitorsEditor({
  competitors,
  source,
  resolving,
  searchQueries,
  draft,
  onDraftChange,
  onRemove,
  onAdd,
  showMetaQueries = false,
}: {
  competitors: string[];
  source: string;
  resolving: boolean;
  searchQueries: Record<string, string>;
  draft: string;
  onDraftChange: (v: string) => void;
  onRemove: (name: string) => void;
  onAdd: (name: string) => void;
  showMetaQueries?: boolean;
}) {
  const sourceLabel =
    source === "config"
      ? "from brand config"
      : source === "llm"
        ? "suggested by AI"
        : source === "manual"
          ? "edited by you"
          : null;

  return (
    <div className="space-y-2">
      <div className="text-[11px] text-zinc-500 font-semibold uppercase tracking-wider">
        Competitors to scrape
        {sourceLabel && ` · ${sourceLabel}`}
        {resolving && " · loading…"}
      </div>
      {resolving && competitors.length === 0 ? (
        <div className="flex items-center gap-2 text-[12px] text-zinc-500 py-1">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          Finding competitors for this brand…
        </div>
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            {competitors.map((name) => (
              <span
                key={name}
                className="inline-flex items-center gap-1 text-[11px] pl-2 pr-1 py-1 rounded-full bg-blue-50 text-blue-800 border border-blue-200"
              >
                <span>
                  {name}
                  {showMetaQueries && searchQueries[name] && searchQueries[name] !== name && (
                    <span className="text-blue-500 ml-1">
                      → {searchQueries[name]}
                    </span>
                  )}
                </span>
                <button
                  type="button"
                  onClick={() => onRemove(name)}
                  className="p-0.5 rounded-full hover:bg-blue-100 text-blue-600"
                  aria-label={`Remove ${name}`}
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
            {competitors.length === 0 && !resolving && (
              <span className="text-[11px] text-zinc-500">
                No competitors yet — add one below or check LLM API keys.
              </span>
            )}
          </div>
          <div className="flex gap-2 max-w-md">
            <input
              className="flex-1 px-3 py-1.5 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[12px]"
              placeholder="Add competitor (e.g. Billo)"
              value={draft}
              onChange={(e) => onDraftChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  onAdd(draft);
                  onDraftChange("");
                }
              }}
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={!draft.trim()}
              onClick={() => {
                onAdd(draft);
                onDraftChange("");
              }}
            >
              <Plus className="h-3.5 w-3.5" />
            </Button>
          </div>
        </>
      )}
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
      <p className="text-[12px] text-zinc-700 mt-0.5">{value}</p>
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
          <li key={i} className={`text-[11px] text-zinc-700 flex items-start gap-1`}>
            <span className={`text-${color}-400 mt-0.5`}>&bull;</span> {item}
          </li>
        ))}
      </ul>
    </div>
  );
}
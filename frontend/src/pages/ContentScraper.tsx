/** Content Scraper — organic viral content from IG/TikTok via feed or webhook ingest. */
import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  Plus,
  Trash2,
  Sparkles,
  Radar,
  ExternalLink,
  ChevronDown,
  ChevronUp,
  Wand2,
  Rss,
  Bookmark,
  Eye,
  Heart,
  MessageCircle,
  Share2,
} from "lucide-react";
import { motion } from "framer-motion";
import { BlurFade } from "@/components/ui/blur-fade";
import { saveStudioConcept } from "@/lib/studioHandoff";
import {
  contentScraper,
  brandAssets,
  type ScrapedContent,
  type BrandNiche,
  type BrandRule,
  type GeneratedScript,
} from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { BrandFilterSelect, BrandOptionalSelect } from "@/components/BrandSelect";
import { cn } from "@/lib/cn";
import { MetaAdCreativePreview } from "@/components/MetaAdCreativePreview";
import { metaAdHasMedia } from "@/lib/metaAdPreview";

const PLATFORMS = [
  "",
  "instagram",
  "meta",
  "tiktok",
  "youtube",
  "facebook",
] as const;
const STATUSES = ["", "new", "analyzed", "archived"] as const;
const META_PLATFORMS = new Set(["meta", "meta_ads", "meta_ads_library", "facebook_ads"]);

function fmtNum(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

type AssetTab = "scraped" | "scripts" | "rules" | "niches";

export default function ContentScraperPage() {
  const navigate = useNavigate();
  const { clientId: globalClientId, clientList, setClientId: setGlobalClientId } =
    useClientContext();
  const [list, setList] = useState<ScrapedContent[]>([]);
  const [filterClient, setFilterClient] = useState<number | undefined>(globalClientId);
  const [assetTab, setAssetTab] = useState<AssetTab>("scraped");
  const [scripts, setScripts] = useState<GeneratedScript[]>([]);
  const [rules, setRules] = useState<BrandRule[]>([]);
  const [niches, setNiches] = useState<BrandNiche[]>([]);
  const [filterPlatform, setFilterPlatform] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [minViews, setMinViews] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [ingestOpen, setIngestOpen] = useState(false);
  const [analyzingId, setAnalyzingId] = useState<number | null>(null);
  const [remixingId, setRemixingId] = useState<number | null>(null);
  const [pullingFeed, setPullingFeed] = useState(false);
  const [scrapingKeywords, setScrapingKeywords] = useState(false);
  const [adding, setAdding] = useState(false);

  const [keywordForm, setKeywordForm] = useState({
    keywords: "",
    brand: "",
    handles: "",
    excludeTerms: "",
    minRelevanceScore: "",
    platform: "instagram",
    pageId: "",
    country: "US",
    mediaType: "all",
    limit: "8",
  });

  const isMetaScrape = META_PLATFORMS.has(keywordForm.platform);
  const isTikTokScrape = keywordForm.platform === "tiktok";
  const isIgScrape = keywordForm.platform === "instagram";

  const [addForm, setAddForm] = useState({
    source_url: "",
    author_username: "",
    hook: "",
    caption: "",
    platform: "instagram",
    client_id: undefined as number | undefined,
    views: "",
  });

  const [ingestJson, setIngestJson] = useState(
    `{
  "source_url": "https://instagram.com/reel/...",
  "author_username": "creator123",
  "views": 1500000,
  "likes": 85000,
  "comments": 3200,
  "hook": "Stop scrolling if you...",
  "caption": "Full caption text...",
  "content_type": "reel",
  "topic": "morning routine"
}`,
  );

  const load = useCallback(async () => {
    try {
      const rows = await contentScraper.list({
        client_id: filterClient,
        platform: filterPlatform || undefined,
        status: filterStatus || undefined,
        min_views: minViews ? Number(minViews) : undefined,
      });
      setList(rows);
    } catch {
      setList([]);
    }
  }, [filterClient, filterPlatform, filterStatus, minViews]);

  useEffect(() => {
    setFilterClient(globalClientId);
  }, [globalClientId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!filterClient || assetTab === "scraped") return;
    (async () => {
      try {
        if (assetTab === "scripts") {
          setScripts(await brandAssets.scripts.list(filterClient));
        } else if (assetTab === "rules") {
          setRules(await brandAssets.rules.list(filterClient));
        } else if (assetTab === "niches") {
          setNiches(await brandAssets.niches.list(filterClient));
        }
      } catch {
        if (assetTab === "scripts") setScripts([]);
        if (assetTab === "rules") setRules([]);
        if (assetTab === "niches") setNiches([]);
      }
    })();
  }, [filterClient, assetTab]);

  async function handleAddUrl() {
    if (!addForm.source_url.trim() && !addForm.hook.trim()) {
      toast({ title: "URL or hook required", tone: "amber" });
      return;
    }
    setAdding(true);
    try {
      await contentScraper.create({
        source_url: addForm.source_url || undefined,
        author_username: addForm.author_username || undefined,
        hook: addForm.hook || undefined,
        caption: addForm.caption || undefined,
        platform: addForm.platform,
        client_id: addForm.client_id,
        views: addForm.views ? Number(addForm.views) : 0,
      });
      setAddForm({
        source_url: "",
        author_username: "",
        hook: "",
        caption: "",
        platform: "instagram",
        client_id: undefined,
        views: "",
      });
      toast({ title: "Content added", tone: "emerald" });
      load();
    } catch {
      toast({ title: "Failed to add", tone: "rose" });
    } finally {
      setAdding(false);
    }
  }

  async function handleKeywordScrape() {
    const keywords = keywordForm.keywords
      .split(/[,;\n]/)
      .map((k) => k.trim())
      .filter(Boolean);
    const pageId = keywordForm.pageId.trim();
    if (!keywords.length && !pageId && !isTikTokScrape) {
      toast({
        title: isMetaScrape ? "Keyword or Page ID required" : "Enter at least one keyword",
        tone: "amber",
      });
      return;
    }
    setScrapingKeywords(true);
    try {
      const handles = keywordForm.handles
        .split(/[,;\n]/)
        .map((h) => h.trim())
        .filter(Boolean);
      const negativeKeywords = keywordForm.excludeTerms
        .split(/[,;\n]/)
        .map((t) => t.trim())
        .filter(Boolean);
      const minScoreRaw = keywordForm.minRelevanceScore.trim();
      const res = await contentScraper.scrape({
        keywords: keywords.length ? keywords : undefined,
        brand: keywordForm.brand.trim() || keywords[0],
        handles: isIgScrape && handles.length ? handles : undefined,
        negative_keywords:
          isIgScrape && negativeKeywords.length ? negativeKeywords : undefined,
        min_relevance_score:
          isIgScrape && minScoreRaw ? Number(minScoreRaw) : undefined,
        platform: keywordForm.platform,
        page_id: pageId || undefined,
        country: isMetaScrape ? keywordForm.country : undefined,
        media_type: isMetaScrape ? (keywordForm.mediaType === "all" ? "video" : keywordForm.mediaType) : undefined,
        limit: Number(keywordForm.limit) || 8,
        client_id: filterClient,
        auto_analyze: true,
        prefer_video: true,
      });
      const scraped = res.count ?? 0;
      const analyzed = res.analyzed_count ?? 0;
      const failed = res.analyze_failed_count ?? 0;
      const relevance =
        res.relevance?.summary ||
        (res.relevance?.scraped != null && res.relevance.saved != null
          ? `matched ${res.relevance.saved} of ${res.relevance.scraped} scraped`
          : null);
      const summary =
        scraped > 0
          ? `${scraped} scraped · ${analyzed} analyzed${failed ? ` · ${failed} failed` : ""}`
          : "Scrape complete";
      toast({
        title: summary,
        description:
          res.analyze_blocked
            ? res.message ||
              "Set GEMINI_API_KEY on the server to auto-analyze scraped videos."
            : res.blocked
              ? "Meta blocked this server — set META_AD_LIBRARY_PROXY on Railway (residential proxy)."
              : [
                  relevance,
                  res.analyze_errors?.length
                    ? res.analyze_errors.slice(0, 3).join("; ")
                    : null,
                  res.sources?.join(" + "),
                  res.message && !res.analyze_blocked ? res.message : null,
                  keywords.length
                    ? `Keywords: ${keywords.join(", ")}`
                    : pageId
                      ? `Page ID: ${pageId}`
                      : null,
                ]
                  .filter(Boolean)
                  .join(" · ") || undefined,
        tone:
          res.analyze_blocked || failed > 0
            ? "amber"
            : res.blocked
              ? "amber"
              : scraped
                ? "emerald"
                : "amber",
      });
      load();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      const tiktokCfg =
        msg.includes("tiktok_not_configured") ||
        msg.toLowerCase().includes("tiktok cookies");
      toast({
        title: tiktokCfg ? "TikTok not configured on server" : "Keyword scrape failed",
        description: tiktokCfg
          ? "Set TIKTOK_COOKIES_FILE and TIKTOK_PROXY_FILE (GB residential proxy) on Railway, then redeploy."
          : msg || undefined,
        tone: "rose",
      });
    } finally {
      setScrapingKeywords(false);
    }
  }

  async function handlePullFeed() {
    setPullingFeed(true);
    try {
      const res = await contentScraper.scrape();
      toast({
        title: res.count != null ? `Imported ${res.count} items` : "Scrape queued",
        description:
          res.source === "viral_feed"
            ? "Trending viral feed (not keyword-targeted). Use Keyword scrape for hashtags."
            : res.message,
        tone: "emerald",
      });
      load();
    } catch {
      toast({ title: "Feed pull failed", tone: "rose" });
    } finally {
      setPullingFeed(false);
    }
  }

  async function handleIngest() {
    try {
      const parsed = JSON.parse(ingestJson) as Record<string, unknown>;
      const res = await contentScraper.ingest(parsed);
      toast({ title: `Ingested ${res.count} item(s)`, tone: "emerald" });
      setIngestOpen(false);
      load();
    } catch {
      toast({ title: "Invalid JSON or ingest failed", tone: "rose" });
    }
  }

  async function handleAnalyze(item: ScrapedContent) {
    setAnalyzingId(item.id);
    try {
      await contentScraper.analyze(item.id);
      toast({ title: "Analysis complete", tone: "emerald" });
      load();
    } catch {
      toast({ title: "Analysis failed", tone: "amber" });
    } finally {
      setAnalyzingId(null);
    }
  }

  async function handleRemix(item: ScrapedContent) {
    setRemixingId(item.id);
    try {
      const res = await contentScraper.remix(item.id);
      const concept = res.concept || res.navigate?.concept;
      if (concept) saveStudioConcept(concept);
      toast({
        title: "Remix ready",
        description: res.navigate?.message || "Opening Infinite UGC studio",
        tone: "emerald",
      });
      navigate(res.navigate?.path || "/studio");
    } catch {
      toast({ title: "Remix failed", tone: "rose" });
    } finally {
      setRemixingId(null);
    }
  }

  async function handleSaveSwipe(item: ScrapedContent) {
    const payload = {
      hook: item.hook,
      caption: item.caption,
      author: item.author_username,
      views: item.views,
      why_it_works: item.why_it_works,
      platform: item.platform,
    };
    sessionStorage.setItem("ds_swipe_draft", JSON.stringify(payload));
    await contentScraper.updateStatus(item.id, "archived");
    toast({
      title: "Saved to Swipe File draft",
      description: "Open Swipe File to browse templates",
      tone: "emerald",
    });
    navigate("/content-library");
  }

  async function handleDelete(id: number) {
    await contentScraper.delete(id);
    setExpanded(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
              Content Scraper
            </h1>
            <p className="text-[13px] text-zinc-500 mt-1">
              Infinite UGC — organic viral content and Meta Ad Library competitor ads by keyword or Page ID
            </p>
          </div>
          <motion.div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={pullingFeed}
              onClick={handlePullFeed}
            >
              <Rss className="h-3.5 w-3.5 mr-1" />
              Pull from feed
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setIngestOpen(!ingestOpen)}
            >
              Webhook ingest
              {ingestOpen ? (
                <ChevronUp className="h-3.5 w-3.5 ml-1" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5 ml-1" />
              )}
            </Button>
          </motion.div>
        </div>
      </BlurFade>

      {/* Filters */}
      <BlurFade delay={0.08} inView>
        <div className="flex flex-wrap gap-2">
          <select
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            value={filterPlatform}
            onChange={(e) => setFilterPlatform(e.target.value)}
          >
            <option value="">All platforms</option>
            {PLATFORMS.filter(Boolean).map((p) => (
              <option key={p} value={p}>
                {p.charAt(0).toUpperCase() + p.slice(1)}
              </option>
            ))}
          </select>
          <select
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
          >
            <option value="">All statuses</option>
            {STATUSES.filter(Boolean).map((s) => (
              <option key={s} value={s}>
                {s.charAt(0).toUpperCase() + s.slice(1)}
              </option>
            ))}
          </select>
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] w-28"
            placeholder="Min views"
            value={minViews}
            onChange={(e) => setMinViews(e.target.value.replace(/\D/g, ""))}
          />
          <BrandFilterSelect
            value={filterClient}
            onChange={(id) => {
              setFilterClient(id);
              setGlobalClientId(id);
            }}
            brands={clientList}
          />
        </div>
        <div className="flex flex-wrap gap-1 p-0.5 bg-zinc-50 rounded-lg ring-1 ring-zinc-200 w-fit">
          {(
            [
              ["scraped", "Scraped"],
              ["scripts", "Scripts"],
              ["rules", "Rules"],
              ["niches", "Niches"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setAssetTab(key)}
              className={cn(
                "px-3 py-1.5 rounded-md text-[12px] font-medium transition",
                assetTab === key
                  ? "bg-zinc-200 text-zinc-900"
                  : "text-zinc-500 hover:text-zinc-700",
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </BlurFade>

      {assetTab !== "scraped" && !filterClient && (
        <Card className="p-4 text-[13px] text-zinc-500">
          Select a brand (top bar or filter) to view {assetTab} for that workspace.
        </Card>
      )}

      {assetTab === "scripts" && filterClient && (
        <Card className="p-4 space-y-2">
          <SectionHeader title="Generated scripts" description="Brand-scoped scripts from research ingest or manual entry" />
          {scripts.length === 0 ? (
            <p className="text-[13px] text-zinc-500">No scripts yet for this brand.</p>
          ) : (
            scripts.map((s) => (
              <div key={s.id} className="p-3 rounded-lg bg-zinc-50 border border-zinc-200">
                <div className="text-[13px] font-medium text-zinc-900">{s.title}</div>
                {s.hook_text && <p className="text-[12px] text-zinc-600 mt-1">{s.hook_text}</p>}
                <p className="text-[11px] text-zinc-500 mt-1">{s.status} · {s.source}</p>
              </div>
            ))
          )}
        </Card>
      )}

      {assetTab === "rules" && filterClient && (
        <Card className="p-4 space-y-2">
          <SectionHeader title="Brand rules" description="Do/don't and style guardrails for script generation" />
          {rules.length === 0 ? (
            <p className="text-[13px] text-zinc-500">No rules yet.</p>
          ) : (
            rules.map((r) => (
              <div key={r.id} className="p-3 rounded-lg bg-zinc-50 border border-zinc-200 text-[13px] text-zinc-800">
                <span className="text-[10px] uppercase text-zinc-500">{r.rule_type}</span>
                <p className="mt-1">{r.content}</p>
              </div>
            ))
          )}
        </Card>
      )}

      {assetTab === "niches" && filterClient && (
        <Card className="p-4 space-y-2">
          <SectionHeader title="Brand niches" description="Tone, hooks, and vocabulary for this brand" />
          {niches.length === 0 ? (
            <p className="text-[13px] text-zinc-500">No niches yet.</p>
          ) : (
            niches.map((n) => (
              <div key={n.id} className="p-3 rounded-lg bg-zinc-50 border border-zinc-200">
                <div className="text-[13px] font-medium text-zinc-900">{n.name}</div>
                {n.tone && <p className="text-[12px] text-zinc-600 mt-1">Tone: {n.tone}</p>}
              </div>
            ))
          )}
        </Card>
      )}

      {assetTab === "scraped" && (
        <>

      {/* Keyword scrape */}
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Keyword scrape"
          description={
            isMetaScrape
              ? "Search Meta Ad Library by brand keyword or Facebook Page ID (live ads, not AI estimates)"
              : isTikTokScrape
                ? "Scrape TikTok by hashtag keyword, or leave keywords empty for FYP trending. Requires server TikTok cookies (TIKTOK_COOKIES_FILE) and GB residential proxy (TIKTOK_PROXY_FILE)."
                : "Scrape Instagram reels by hashtag or @handle. Posts must mention your keyword in caption, hashtags, or username — not just the tag feed. Optional handles and exclude terms tighten relevance; short keywords can expand from client workspace config."
          }
        />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] md:col-span-2"
            placeholder={
              isMetaScrape
                ? "Keywords / advertiser, e.g. arcads, nike"
                : isTikTokScrape
                  ? "Hashtags, e.g. skincare, fyp (empty = FYP trending)"
                  : "Keywords / hashtags, e.g. nike, skincare, @brandname"
            }
            value={keywordForm.keywords}
            onChange={(e) => setKeywordForm({ ...keywordForm, keywords: e.target.value })}
          />
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Brand label (optional)"
            value={keywordForm.brand}
            onChange={(e) => setKeywordForm({ ...keywordForm, brand: e.target.value })}
          />
          <div className="flex gap-2">
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] flex-1"
              value={keywordForm.platform}
              onChange={(e) => setKeywordForm({ ...keywordForm, platform: e.target.value })}
            >
              <option value="instagram">Instagram</option>
              <option value="meta">Meta Ad Library</option>
              <option value="tiktok">TikTok</option>
            </select>
            {META_PLATFORMS.has(keywordForm.platform) ? (
              <input
                className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] w-16"
                placeholder="US"
                title="Country (ISO code)"
                value={keywordForm.country}
                onChange={(e) =>
                  setKeywordForm({
                    ...keywordForm,
                    country: e.target.value.toUpperCase().slice(0, 2),
                  })
                }
              />
            ) : null}
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] w-20"
              placeholder="Limit"
              value={keywordForm.limit}
              onChange={(e) =>
                setKeywordForm({
                  ...keywordForm,
                  limit: e.target.value.replace(/\D/g, "").slice(0, 2),
                })
              }
            />
          </div>
        </div>
        {isIgScrape && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Official handles, e.g. @nike, brandco"
              value={keywordForm.handles}
              onChange={(e) => setKeywordForm({ ...keywordForm, handles: e.target.value })}
            />
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Exclude terms, e.g. kpop, giveaway, scam"
              value={keywordForm.excludeTerms}
              onChange={(e) => setKeywordForm({ ...keywordForm, excludeTerms: e.target.value })}
            />
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Min relevance score (default 2)"
              value={keywordForm.minRelevanceScore}
              onChange={(e) =>
                setKeywordForm({
                  ...keywordForm,
                  minRelevanceScore: e.target.value.replace(/\D/g, "").slice(0, 2),
                })
              }
            />
          </div>
        )}
        {isMetaScrape && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Facebook Page ID (optional)"
              value={keywordForm.pageId}
              onChange={(e) => setKeywordForm({ ...keywordForm, pageId: e.target.value })}
            />
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={keywordForm.country}
              onChange={(e) => setKeywordForm({ ...keywordForm, country: e.target.value })}
            >
              <option value="US">US</option>
              <option value="GB">UK (GB)</option>
              <option value="CA">Canada</option>
              <option value="AU">Australia</option>
              <option value="DE">Germany</option>
              <option value="FR">France</option>
            </select>
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={keywordForm.mediaType}
              onChange={(e) =>
                setKeywordForm({ ...keywordForm, mediaType: e.target.value })
              }
            >
              <option value="all">All media</option>
              <option value="video">Video only</option>
              <option value="image">Image only</option>
            </select>
          </div>
        )}
        <div className="flex justify-end">
          <Button
            variant="secondary"
            size="sm"
            loading={scrapingKeywords}
            onClick={handleKeywordScrape}
          >
            <Radar className="h-3.5 w-3.5 mr-1" />
            {scrapingKeywords
              ? "Analyzing videos…"
              : isMetaScrape
                ? "Search Ad Library"
                : isTikTokScrape
                  ? "Scrape TikTok"
                  : "Scrape keywords"}
          </Button>
        </div>
      </Card>

      {/* Add URL */}
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Add URL"
          description="Paste a reel/post URL or hook — matches viral content finder webhook shape"
        />
        <div className="grid grid-cols-2 gap-3">
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] col-span-2"
            placeholder="Source URL (Instagram reel, TikTok, etc.)"
            value={addForm.source_url}
            onChange={(e) => setAddForm({ ...addForm, source_url: e.target.value })}
          />
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="@username"
            value={addForm.author_username}
            onChange={(e) =>
              setAddForm({ ...addForm, author_username: e.target.value })
            }
          />
          <input
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Views (optional)"
            value={addForm.views}
            onChange={(e) => setAddForm({ ...addForm, views: e.target.value })}
          />
        </div>
        <input
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
          placeholder="Hook (opening line)"
          value={addForm.hook}
          onChange={(e) => setAddForm({ ...addForm, hook: e.target.value })}
        />
        <textarea
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-20"
          placeholder="Caption"
          value={addForm.caption}
          onChange={(e) => setAddForm({ ...addForm, caption: e.target.value })}
        />
        <div className="flex gap-2">
          <select
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            value={addForm.platform}
            onChange={(e) => setAddForm({ ...addForm, platform: e.target.value })}
          >
            {PLATFORMS.filter(Boolean).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <BrandOptionalSelect
            compact
            className="flex-1"
            value={addForm.client_id}
            onChange={(client_id) => setAddForm({ ...addForm, client_id })}
            brands={clientList}
          />
          <Button onClick={handleAddUrl} disabled={adding} className="shrink-0">
            <Plus className="h-3.5 w-3.5 mr-1" />
            {adding ? "Adding..." : "Add"}
          </Button>
        </div>
      </Card>

      {/* Ingest form */}
      {ingestOpen && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="Webhook ingest"
            description="Bulk or single JSON — same payload as Infinite UGC viral content finder"
          />
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[12px] font-mono h-48"
            value={ingestJson}
            onChange={(e) => setIngestJson(e.target.value)}
          />
          <Button onClick={handleIngest}>
            <Radar className="h-3.5 w-3.5 mr-1" />
            Ingest JSON
          </Button>
        </Card>
      )}

      {/* Grid */}
      <div className="space-y-3">
        {list.length === 0 && (
          <p className="text-[13px] text-zinc-500 text-center py-8">
            No scraped content yet. Add a URL, pull from feed, or ingest via webhook.
          </p>
        )}
        {list.map((item) => {
          const isExpanded = expanded === item.id;
          const analysis = item.analysis as Record<string, unknown>;
          const watchedVideo =
            analysis.watched_video === true || analysis.video_analyzed === true;
          const analysisErrors = Array.isArray(analysis.analysis_errors)
            ? (analysis.analysis_errors as unknown[])
                .map((e) => String(e))
                .filter(Boolean)
            : [];
          const captionOnlyFallback =
            !watchedVideo && analysisErrors.includes("video_download_failed");
          const er =
            item.engagement_rate != null
              ? `${Number(item.engagement_rate).toFixed(1)}%`
              : item.views > 0
                ? `${(((item.likes + item.comments + item.shares) / item.views) * 100).toFixed(1)}%`
                : "—";

          return (
            <Card key={item.id} className="overflow-hidden">
              <div
                role="button"
                tabIndex={0}
                className="flex items-stretch gap-4 p-4 cursor-pointer hover:bg-zinc-50 transition"
                onClick={() => setExpanded(isExpanded ? null : item.id)}
                onKeyDown={(e) =>
                  e.key === "Enter" && setExpanded(isExpanded ? null : item.id)
                }
              >
                {item.platform === "meta" && metaAdHasMedia({
                  ad_id: String((item.raw as Record<string, unknown>)?.ad_archive_id || item.id),
                  preview_url: null,
                  thumbnail_url: item.thumbnail_url,
                  media_url: item.media_url || item.video_url,
                  media_type: item.content_type,
                }) ? (
                  <div className="w-24 shrink-0">
                    <MetaAdCreativePreview
                      ad={{
                        ad_id: String((item.raw as Record<string, unknown>)?.ad_archive_id || item.id),
                        thumbnail_url: item.thumbnail_url,
                        media_url: item.media_url || item.video_url,
                        media_type: item.content_type,
                      }}
                      className="aspect-square"
                      alt={item.author_username || "Meta ad"}
                    />
                  </div>
                ) : (
                  <div
                    className={cn(
                      "w-16 h-16 rounded-lg shrink-0 flex items-center justify-center",
                      "bg-gradient-to-br from-violet-600/30 to-fuchsia-600/20 border border-zinc-200",
                    )}
                  >
                    <Radar className="h-6 w-6 text-[#1e40af]" />
                  </div>
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="text-[13px] font-semibold text-zinc-900 truncate">
                      {item.platform === "meta"
                        ? item.author_username || "Unknown advertiser"
                        : `@${item.author_username || "unknown"}`}
                    </h3>
                    <span
                      className={cn(
                        "text-[10px] px-1.5 py-0.5 rounded",
                        item.status === "analyzed"
                          ? "bg-emerald-500/15 text-emerald-400"
                          : item.status === "archived"
                            ? "bg-zinc-500/15 text-zinc-400"
                            : "bg-amber-500/15 text-amber-400",
                      )}
                    >
                      {item.status}
                    </span>
                    {item.status === "analyzed" && (
                      <span
                        className={cn(
                          "text-[10px] px-1.5 py-0.5 rounded",
                          watchedVideo
                            ? "bg-emerald-500/15 text-emerald-500"
                            : captionOnlyFallback
                              ? "bg-amber-500/15 text-amber-500"
                              : "bg-zinc-500/15 text-zinc-500",
                        )}
                        title={
                          watchedVideo
                            ? "Analyzed using the actual video"
                            : captionOnlyFallback
                              ? "Video download failed; caption-only fallback"
                              : "Caption-only analysis"
                        }
                      >
                        {watchedVideo
                          ? "Watched video"
                          : captionOnlyFallback
                            ? "Caption-only fallback"
                            : "Caption-only"}
                      </span>
                    )}
                    <span className="text-[10px] text-zinc-500 capitalize">
                      {item.platform} · {item.content_type}
                    </span>
                  </div>
                  <p className="text-[12px] text-zinc-700/90 mt-1 line-clamp-1">
                    {item.hook || "(no hook)"}
                  </p>
                  <p className="text-[11px] text-zinc-500 mt-0.5 line-clamp-1">
                    {(item.caption || "").slice(0, 120)}
                  </p>
                  <div className="flex flex-wrap gap-3 mt-2 text-[10px] text-zinc-400">
                    <span className="flex items-center gap-1">
                      <Eye className="h-3 w-3" /> {fmtNum(item.views)}
                    </span>
                    <span className="flex items-center gap-1">
                      <Heart className="h-3 w-3" /> {fmtNum(item.likes)}
                    </span>
                    <span className="flex items-center gap-1">
                      <MessageCircle className="h-3 w-3" /> {fmtNum(item.comments)}
                    </span>
                    <span className="flex items-center gap-1">
                      <Share2 className="h-3 w-3" /> {fmtNum(item.shares)}
                    </span>
                    <span>ER {er}</span>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={analyzingId === item.id}
                    icon={<Sparkles className="h-3 w-3" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleAnalyze(item);
                    }}
                  >
                    Analyze
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={<Bookmark className="h-3 w-3" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleSaveSwipe(item);
                    }}
                  >
                    Swipe
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={remixingId === item.id}
                    icon={<Wand2 className="h-3 w-3" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleRemix(item);
                    }}
                  >
                    Remix
                  </Button>
                  {item.source_url && (
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="p-2 text-zinc-500 hover:text-zinc-700"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={<Trash2 className="h-3 w-3 text-rose-400" />}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(item.id);
                    }}
                  />
                  {isExpanded ? (
                    <ChevronUp className="h-4 w-4 text-zinc-500" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-zinc-500" />
                  )}
                </div>
              </div>

              {isExpanded && (
                <div className="px-4 pb-4 pt-0 border-t border-white/[0.04] space-y-3">
                  {item.why_it_works && (
                    <div>
                      <p className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">
                        Why it works
                      </p>
                      <p className="text-[12px] text-zinc-700">{item.why_it_works}</p>
                    </div>
                  )}
                  {item.transcript && (
                    <div>
                      <p className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">
                        Transcript
                      </p>
                      <p className="text-[12px] text-zinc-400 whitespace-pre-wrap">
                        {item.transcript}
                      </p>
                    </div>
                  )}
                  {Object.keys(analysis).length > 0 && (
                    <div className="rounded-lg bg-zinc-50 p-3 space-y-2">
                      <p className="text-[10px] uppercase tracking-wider text-zinc-500">
                        AI analysis
                      </p>
                      {analysis.hook_type != null && (
                        <p className="text-[12px] text-zinc-700">
                          <span className="text-zinc-500">Hook type:</span>{" "}
                          {String(analysis.hook_type)}
                        </p>
                      )}
                      {Array.isArray(analysis.suggested_hooks) && (
                        <ul className="text-[12px] text-zinc-400 list-disc pl-4 space-y-1">
                          {(analysis.suggested_hooks as string[]).map((h, i) => (
                            <li key={i}>{h}</li>
                          ))}
                        </ul>
                      )}
                      {Array.isArray(analysis.adaptation_angles) && (
                        <ul className="text-[12px] text-zinc-400 list-disc pl-4 space-y-1">
                          {(analysis.adaptation_angles as string[]).map((a, i) => (
                            <li key={i}>{a}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                  <p className="text-[10px] text-zinc-600">
                    Scraped {new Date(item.scraped_at * 1000).toLocaleString()}
                    {item.topic ? ` · ${item.topic}` : ""}
                  </p>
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

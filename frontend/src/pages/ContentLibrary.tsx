/** /content-library — Swipe File: browse winning UGC patterns and workflow templates. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Search,
  BookOpen,
  Copy,
  Play,
  Bookmark,
  BookmarkCheck,
  Eye,
  Heart,
  Flame,
  ChevronRight,
  Layout,
  Loader2,
  AlertCircle,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  toast,
} from "@/components/ui";
import {
  contentScraper,
  winningAds,
  workflows,
  type ScrapedContent,
  type WinningAd,
  type WorkflowTemplate as ApiWorkflowTemplate,
} from "@/lib/api";
import { cn } from "@/lib/cn";

const SAVED_KEY = "infinite-ugc-swipe-saved";

const CATEGORIES = [
  "All",
  "Skincare",
  "Supplements",
  "Fitness",
  "SaaS",
  "Finance",
  "Food & Bev",
  "Fashion",
  "Tech",
  "Home",
  "Pet",
  "Beauty",
] as const;

const FORMATS = [
  "All",
  "Testimonial",
  "POV",
  "Before-After",
  "Get Ready With Me",
  "Unboxing",
  "Tutorial",
  "Story Time",
  "Street Interview",
  "Day In My Life",
  "Comparison",
  "Transformation",
] as const;

const PLATFORMS = ["All", "TikTok", "Reels", "Shorts", "Facebook"] as const;
const DURATIONS = ["All", "< 15s", "15-30s", "30-60s", "60s+"] as const;

type Tab = "swipe" | "templates" | "saved";

interface SwipeEntry {
  id: string;
  title: string;
  hook: string;
  category: string;
  format: string;
  platform: string;
  duration_label: string;
  views: number;
  likes: number;
  comments: number;
  shares: number;
  engagement_rate: number;
  thumbnail_color: string;
  brand: string;
  why_it_works: string;
  script_preview: string;
  script_label?: string;
  watched_video?: boolean;
  analysis_source?: string;
  visual_notes?: string;
}

interface WorkflowTemplate {
  id: string;
  name: string;
  description: string;
  steps: string[];
  category: string;
  uses: number;
  author: string;
}

function formatNum(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(0)}K`;
  return String(n);
}

function hashColor(seed: string): string {
  let h = 0;
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) | 0;
  const hues = ["#fce7f3", "#d1fae5", "#dbeafe", "#fef3c7", "#ede9fe", "#fee2e2", "#e0e7ff", "#cffafe"];
  return hues[Math.abs(h) % hues.length];
}

function platformLabel(raw: string | null | undefined): string {
  const p = (raw || "").toLowerCase();
  if (p.includes("tiktok")) return "TikTok";
  if (p.includes("instagram") || p.includes("reel")) return "Reels";
  if (p.includes("youtube") || p.includes("short")) return "Shorts";
  if (p.includes("facebook")) return "Facebook";
  if (!p) return "TikTok";
  return p.charAt(0).toUpperCase() + p.slice(1);
}

function formatLabel(raw: string | null | undefined): string {
  if (!raw) return "UGC";
  const s = raw.replace(/[_-]/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function categoryFromTopic(topic: string | null | undefined): string {
  if (!topic) return "All";
  const t = topic.toLowerCase();
  for (const c of CATEGORIES) {
    if (c !== "All" && t.includes(c.toLowerCase())) return c;
  }
  return topic.length > 24 ? `${topic.slice(0, 24)}…` : topic;
}

function scriptFromAnalysis(item: ScrapedContent): { text: string; label: string } {
  const analysis = item.analysis || {};
  const watched =
    analysis.watched_video === true || analysis.video_analyzed === true;
  const spoken = String(analysis.spoken_script || "").trim();
  const onScreen = String(analysis.on_screen_text || "").trim();
  const beats = Array.isArray(analysis.structure_breakdown)
    ? (analysis.structure_breakdown as string[]).filter(Boolean)
    : [];
  const visual = String(analysis.visual_notes || "").trim();

  if (spoken) {
    const parts = [spoken];
    if (onScreen) parts.push(`On-screen: ${onScreen}`);
    return { text: parts.join("\n\n"), label: watched ? "Spoken script (from video)" : "Script" };
  }
  if (beats.length) {
    const header = watched ? "Structure (from video)" : "Structure";
    return {
      text: beats.map((b, i) => `${i + 1}. ${b}`).join("\n"),
      label: header,
    };
  }
  if (visual && watched) {
    return { text: visual, label: "Visual breakdown (from video)" };
  }
  if (item.transcript?.trim()) {
    return { text: item.transcript.trim(), label: "Transcript" };
  }
  const captionScript = [item.hook, item.caption].filter(Boolean).join("\n\n");
  return {
    text: captionScript || item.hook || "No script — re-analyze with video enabled",
    label: item.status === "analyzed" ? "Caption (not from video)" : "Caption",
  };
}

function mapScraped(item: ScrapedContent): SwipeEntry {
  const hook = item.hook || item.caption?.split("\n")[0] || "Untitled hook";
  const title =
    item.caption?.split("\n")[0]?.slice(0, 80) ||
    hook.slice(0, 80) ||
    `@${item.author_username || "creator"}`;
  const { text: script, label: scriptLabel } = scriptFromAnalysis(item);
  const analysis = item.analysis || {};
  const watched =
    analysis.watched_video === true || analysis.video_analyzed === true;
  const analysisSource =
    typeof analysis.analysis_source === "string"
      ? analysis.analysis_source
      : watched
        ? "video"
        : item.status === "analyzed"
          ? "caption_only"
          : undefined;
  const er =
    item.engagement_rate ??
    (item.views > 0
      ? ((item.likes + item.comments + item.shares) / item.views) * 100
      : 0);

  return {
    id: `scrape-${item.id}`,
    title,
    hook,
    category: categoryFromTopic(item.topic),
    format: formatLabel(item.content_type),
    platform: platformLabel(item.platform),
    duration_label: "—",
    views: item.views || 0,
    likes: item.likes || 0,
    comments: item.comments || 0,
    shares: item.shares || 0,
    engagement_rate: Math.round(er * 10) / 10,
    thumbnail_color: hashColor(String(item.id)),
    brand: item.author_username ? `@${item.author_username}` : "Organic",
    why_it_works:
      item.why_it_works ||
      (item.analysis?.why_it_works as string) ||
      (item.analysis?.summary as string) ||
      "High engagement organic content — study the hook and pacing.",
    script_preview: script,
    script_label: scriptLabel,
    watched_video: watched,
    analysis_source: analysisSource,
    visual_notes: typeof analysis.visual_notes === "string" ? analysis.visual_notes : undefined,
  };
}

function mapWinningAd(ad: WinningAd): SwipeEntry {
  const hook = ad.hook_text || ad.title;
  const script = ad.script_text || hook;
  const perf = ad.performance as Record<string, number> | undefined;
  const views = perf?.views ?? 0;
  const likes = perf?.likes ?? 0;
  const comments = perf?.comments ?? 0;
  const shares = perf?.shares ?? 0;
  const er =
    views > 0 ? ((likes + comments + shares) / views) * 100 : ad.winning_score || 0;

  return {
    id: `win-${ad.id}`,
    title: ad.title,
    hook,
    category: ad.angle || "Winning",
    format: formatLabel(ad.format),
    platform: "TikTok",
    duration_label: "—",
    views,
    likes,
    comments,
    shares,
    engagement_rate: Math.round(er * 10) / 10,
    thumbnail_color: hashColor(`win-${ad.id}`),
    brand: ad.mark_reason || "Your library",
    why_it_works:
      ad.notes ||
      ad.mark_reason ||
      `Marked winner (score ${ad.winning_score}) — reuse hook and structure.`,
    script_preview: script,
  };
}

function mapWorkflowTemplate(tpl: ApiWorkflowTemplate): WorkflowTemplate {
  const steps = tpl.steps.map((s, i) => {
    if (s.type === "set_field" && s.field) {
      return `Set ${s.field}${s.value != null ? ` → ${String(s.value)}` : ""}`;
    }
    if (s.type === "prepend_concept") return "Prepend to concept";
    if (s.type === "append_concept") return "Append to concept";
    if (s.type === "set_title_prefix") return "Set title prefix";
    return `Step ${i + 1}: ${s.type}`;
  });
  if (steps.length === 0) steps.push("Configure in Workflow Builder");

  return {
    id: tpl.id,
    name: tpl.name,
    description: tpl.description,
    steps,
    category: tpl.studio || "Standard",
    uses: 0,
    author: "System",
  };
}

function mapWinningAdTemplate(ad: WinningAd): WorkflowTemplate {
  const steps: string[] = [];
  if (ad.hook_text) steps.push(`Hook: ${ad.hook_text.slice(0, 120)}`);
  if (ad.format) steps.push(`Format: ${ad.format}`);
  if (ad.angle) steps.push(`Angle: ${ad.angle}`);
  if (ad.script_text) {
    const lines = ad.script_text.split("\n").filter(Boolean).slice(0, 5);
    steps.push(...lines.map((l) => l.slice(0, 100)));
  }
  if (steps.length === 0) steps.push("Open in Studio to remix this winner");

  return {
    id: `win-tpl-${ad.id}`,
    name: ad.title,
    description: ad.hook_text || ad.mark_reason || "Winning ad from your library",
    steps,
    category: ad.format || "Winning",
    uses: ad.variant_count ?? 0,
    author: "Your team",
  };
}

function loadSavedIds(): Set<string> {
  try {
    const raw = localStorage.getItem(SAVED_KEY);
    if (!raw) return new Set();
    const arr = JSON.parse(raw) as unknown;
    return new Set(Array.isArray(arr) ? arr.filter((x) => typeof x === "string") : []);
  } catch {
    return new Set();
  }
}

function persistSavedIds(ids: Set<string>) {
  localStorage.setItem(SAVED_KEY, JSON.stringify([...ids]));
}

export default function ContentLibrary() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("swipe");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");
  const [format, setFormat] = useState("All");
  const [platform, setPlatform] = useState("All");
  const [durationFilter, setDurationFilter] = useState("All");
  const [saved, setSaved] = useState<Set<string>>(() => loadSavedIds());
  const [expandedSwipe, setExpandedSwipe] = useState<string | null>(null);

  const [swipes, setSwipes] = useState<SwipeEntry[]>([]);
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [scraped, winners, wfTemplates] = await Promise.all([
        contentScraper.list(),
        winningAds.list(),
        workflows.templates(),
      ]);
      const merged: SwipeEntry[] = [
        ...scraped.map(mapScraped),
        ...winners.map(mapWinningAd),
      ];
      setSwipes(merged);

      const wf = wfTemplates.map(mapWorkflowTemplate);
      const winTpl =
        wf.length === 0 ? winners.map(mapWinningAdTemplate) : [];
      setTemplates([...wf, ...winTpl]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load swipe file");
      setSwipes([]);
      setTemplates([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredSwipes = useMemo(
    () =>
      swipes.filter((s) => {
        if (
          search &&
          !s.title.toLowerCase().includes(search.toLowerCase()) &&
          !s.hook.toLowerCase().includes(search.toLowerCase())
        ) {
          return false;
        }
        if (category !== "All" && s.category !== category) return false;
        if (format !== "All" && s.format !== format) return false;
        if (platform !== "All" && s.platform !== platform) return false;
        if (durationFilter !== "All" && s.duration_label !== durationFilter) return false;
        return true;
      }),
    [swipes, search, category, format, platform, durationFilter],
  );

  const filteredTemplates = useMemo(
    () =>
      templates.filter((t) => {
        if (search && !t.name.toLowerCase().includes(search.toLowerCase())) return false;
        return true;
      }),
    [templates, search],
  );

  const savedEntries = useMemo(
    () => swipes.filter((s) => saved.has(s.id)),
    [swipes, saved],
  );

  function toggleSave(id: string) {
    setSaved((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      persistSavedIds(next);
      return next;
    });
  }

  function openInStudio(entry: SwipeEntry) {
    navigate("/studio", { state: { concept: entry.hook } });
    toast({ title: "Opened in Studio", description: entry.hook.slice(0, 80) });
  }

  const tabCounts = {
    swipe: swipes.length,
    templates: templates.length,
    saved: saved.size,
  };

  return (
    <div className="flex flex-col h-full bg-[#fafaf9] text-zinc-900">
      <div className="shrink-0 border-b border-zinc-200 bg-white px-4 sm:px-6">
        <div className="flex items-center gap-3 py-4 border-b border-zinc-100">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-700">
            <Flame className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-zinc-900">
              Swipe File
            </h1>
            <p className="text-[13px] text-zinc-600 mt-0.5">
              Winning hooks, formats, and scripts to recreate in Studio
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 py-2">
          {(
            [
              { v: "swipe" as Tab, icon: Flame, label: "Swipe File" },
              { v: "templates" as Tab, icon: Layout, label: "Workflow Templates" },
              { v: "saved" as Tab, icon: BookmarkCheck, label: "Saved" },
            ] as const
          ).map(({ v, icon: Ic, label }) => (
            <button
              key={v}
              type="button"
              onClick={() => setTab(v)}
              className={cn(
                "flex items-center gap-2 px-3 py-2 rounded-lg text-[12px] font-medium transition",
                tab === v
                  ? "bg-zinc-100 text-zinc-900 ring-1 ring-zinc-200"
                  : "text-zinc-600 hover:text-zinc-900 hover:bg-zinc-50",
              )}
            >
              <Ic className="h-3.5 w-3.5" />
              {label}
              <span className="text-[10px] tabular-nums px-1.5 py-0.5 rounded-full bg-zinc-100 text-zinc-500">
                {tabCounts[v]}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="shrink-0 px-4 sm:px-6 py-3 border-b border-zinc-200 bg-white space-y-3">
        <div className="relative max-w-xl">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={
              tab === "swipe" ? "Search hooks, titles, or categories…" : "Search templates…"
            }
            className="field-input pl-9 w-full"
          />
        </div>

        {tab === "swipe" && (
          <div className="flex flex-wrap gap-2">
            <FilterSelect label="Category" options={CATEGORIES} value={category} onChange={setCategory} />
            <FilterSelect label="Format" options={FORMATS} value={format} onChange={setFormat} />
            <FilterSelect label="Platform" options={PLATFORMS} value={platform} onChange={setPlatform} />
            <FilterSelect label="Duration" options={DURATIONS} value={durationFilter} onChange={setDurationFilter} />
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4">
        {loading ? (
          <div className="flex flex-col items-center justify-center py-20 gap-3 text-zinc-500">
            <Loader2 className="h-8 w-8 animate-spin text-zinc-400" />
            <p className="text-[13px]">Loading swipe file…</p>
          </div>
        ) : error ? (
          <div className="max-w-[1200px] mx-auto">
            <EmptyState
              icon={<AlertCircle className="h-6 w-6" />}
              title="Could not load content"
              description={error}
              action={
                <Button variant="secondary" size="sm" onClick={() => loadData()}>
                  Retry
                </Button>
              }
            />
          </div>
        ) : (
          <>
            {tab === "swipe" && (
              <div className="max-w-[1200px] mx-auto space-y-3">
                {swipes.length === 0 ? (
                  <EmptyState
                    icon={<BookOpen className="h-6 w-6" />}
                    title="No swipe content yet"
                    description="Add viral posts in Content Scraper or mark winning ads — they will appear here."
                  />
                ) : filteredSwipes.length === 0 ? (
                  <EmptyState
                    icon={<BookOpen className="h-6 w-6" />}
                    title="No ads match these filters"
                    description="Try clearing filters or search with a broader hook phrase."
                  />
                ) : (
                  filteredSwipes.map((entry) => (
                    <SwipeCard
                      key={entry.id}
                      entry={entry}
                      isSaved={saved.has(entry.id)}
                      expanded={expandedSwipe === entry.id}
                      onToggleSave={() => toggleSave(entry.id)}
                      onToggleExpand={() =>
                        setExpandedSwipe(expandedSwipe === entry.id ? null : entry.id)
                      }
                      onRecreate={() => openInStudio(entry)}
                    />
                  ))
                )}
              </div>
            )}

            {tab === "templates" && (
              <div className="max-w-[1200px] mx-auto grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                {templates.length === 0 ? (
                  <div className="col-span-full">
                    <EmptyState
                      icon={<Layout className="h-6 w-6" />}
                      title="No workflow templates"
                      description="System templates load from the API. Mark winning ads to use them as remix starters."
                    />
                  </div>
                ) : filteredTemplates.length === 0 ? (
                  <div className="col-span-full">
                    <EmptyState
                      icon={<Layout className="h-6 w-6" />}
                      title="No templates match search"
                      description="Try a different search term."
                    />
                  </div>
                ) : (
                  filteredTemplates.map((tpl) => (
                    <TemplateCard
                      key={tpl.id}
                      template={tpl}
                      onUse={() => {
                        const hook = tpl.steps[0]?.replace(/^Hook:\s*/i, "") || tpl.description;
                        navigate("/studio", { state: { concept: hook } });
                        toast({ title: `Template "${tpl.name}" loaded`, tone: "emerald" });
                      }}
                    />
                  ))
                )}
              </div>
            )}

            {tab === "saved" && (
              <div className="max-w-[1200px] mx-auto space-y-3">
                {saved.size === 0 ? (
                  <EmptyState
                    icon={<Bookmark className="h-6 w-6" />}
                    title="Nothing saved yet"
                    description="Bookmark ads from the Swipe File to build your personal reference library."
                  />
                ) : savedEntries.length === 0 ? (
                  <EmptyState
                    icon={<Bookmark className="h-6 w-6" />}
                    title="Saved items unavailable"
                    description="Your bookmarks may reference content that was removed. Clear saved and bookmark again."
                    action={
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setSaved(new Set());
                          persistSavedIds(new Set());
                        }}
                      >
                        Clear saved
                      </Button>
                    }
                  />
                ) : (
                  savedEntries.map((entry) => (
                    <SwipeCard
                      key={entry.id}
                      entry={entry}
                      isSaved
                      expanded={expandedSwipe === entry.id}
                      onToggleSave={() => toggleSave(entry.id)}
                      onToggleExpand={() =>
                        setExpandedSwipe(expandedSwipe === entry.id ? null : entry.id)
                      }
                      onRecreate={() => openInStudio(entry)}
                    />
                  ))
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function FilterSelect({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly string[];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="field-input w-auto min-w-[140px] text-[12px] py-1.5"
      aria-label={label}
    >
      {options.map((o) => (
        <option key={o} value={o}>
          {label}: {o}
        </option>
      ))}
    </select>
  );
}

function SwipeCard({
  entry,
  isSaved,
  expanded,
  onToggleSave,
  onToggleExpand,
  onRecreate,
}: {
  entry: SwipeEntry;
  isSaved: boolean;
  expanded: boolean;
  onToggleSave: () => void;
  onToggleExpand: () => void;
  onRecreate: () => void;
}) {
  return (
    <Card className="overflow-hidden p-0" hover>
      <button
        type="button"
        onClick={onToggleExpand}
        className="w-full flex items-start gap-4 px-4 py-4 text-left"
      >
        <div
          className="w-14 h-14 rounded-lg shrink-0 flex items-center justify-center ring-1 ring-zinc-200"
          style={{ backgroundColor: entry.thumbnail_color }}
        >
          <Play className="h-5 w-5 text-zinc-700/70" />
        </div>

        <div className="flex-1 min-w-0 space-y-2">
          <div>
            <h3 className="text-sm font-semibold text-zinc-900 leading-snug">
              {entry.title}
            </h3>
            <p className="text-[13px] text-zinc-600 mt-1 line-clamp-2">
              &ldquo;{entry.hook}&rdquo;
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="default">{entry.format}</Badge>
            <Badge tone="default">{entry.category}</Badge>
            <Badge tone="blue">{entry.platform}</Badge>
            {entry.watched_video ? (
              <Badge tone="emerald">Watched video</Badge>
            ) : entry.analysis_source === "caption_only" ? (
              <Badge tone="amber">Caption-only</Badge>
            ) : null}
            {entry.duration_label !== "—" ? (
              <Badge tone="default">{entry.duration_label}</Badge>
            ) : null}
          </div>
        </div>

        <div className="hidden sm:flex flex-col items-end gap-1 shrink-0 text-[11px] text-zinc-500">
          <span className="flex items-center gap-1">
            <Eye className="h-3 w-3" /> {formatNum(entry.views)}
          </span>
          <span className="flex items-center gap-1">
            <Heart className="h-3 w-3" /> {formatNum(entry.likes)}
          </span>
          <span className="font-medium text-emerald-700">
            {entry.engagement_rate}% ER
          </span>
          <ChevronRight
            className={cn(
              "h-4 w-4 text-zinc-400 mt-1 transition-transform",
              expanded && "rotate-90",
            )}
          />
        </div>
      </button>

      {expanded && (
        <div className="px-4 pb-4 pt-0 border-t border-zinc-100 space-y-4">
          <div className="grid sm:grid-cols-2 gap-4 pt-4">
            <div>
              <p className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">
                Why it works
              </p>
              <p className="text-sm text-zinc-700 leading-relaxed">{entry.why_it_works}</p>
            </div>
            <div>
              <p className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
                Performance
              </p>
              <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-[12px]">
                <dt className="text-zinc-500">Views</dt>
                <dd className="text-zinc-900 font-medium">{formatNum(entry.views)}</dd>
                <dt className="text-zinc-500">Likes</dt>
                <dd className="text-zinc-900 font-medium">{formatNum(entry.likes)}</dd>
                <dt className="text-zinc-500">Comments</dt>
                <dd className="text-zinc-900 font-medium">{formatNum(entry.comments)}</dd>
                <dt className="text-zinc-500">Shares</dt>
                <dd className="text-zinc-900 font-medium">{formatNum(entry.shares)}</dd>
                <dt className="text-zinc-500">Brand</dt>
                <dd className="text-zinc-900 font-medium truncate">{entry.brand}</dd>
              </dl>
            </div>
          </div>

          {entry.visual_notes ? (
            <div>
              <p className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">
                Visual notes
              </p>
              <p className="text-[12px] text-zinc-700 leading-relaxed">{entry.visual_notes}</p>
            </div>
          ) : null}

          <div>
            <p className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
              {entry.script_label || "Script"}
            </p>
            <pre className="text-[12px] text-zinc-700 whitespace-pre-wrap leading-relaxed bg-zinc-50 rounded-lg p-3 ring-1 ring-zinc-200 font-sans">
              {entry.script_preview}
            </pre>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" size="sm" onClick={onRecreate}>
              <Play className="h-3 w-3 mr-1" />
              Recreate in Studio
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                navigator.clipboard.writeText(entry.script_preview);
                toast({ title: "Script copied" });
              }}
            >
              <Copy className="h-3 w-3 mr-1" />
              Copy script
            </Button>
            <button
              type="button"
              onClick={onToggleSave}
              className={cn(
                "p-2 rounded-lg ring-1 transition",
                isSaved
                  ? "bg-zinc-100 ring-zinc-300 text-zinc-900"
                  : "ring-zinc-200 text-zinc-500 hover:bg-zinc-50 hover:text-zinc-900",
              )}
              aria-label={isSaved ? "Remove from saved" : "Save ad"}
            >
              {isSaved ? (
                <BookmarkCheck className="h-4 w-4" />
              ) : (
                <Bookmark className="h-4 w-4" />
              )}
            </button>
          </div>
        </div>
      )}
    </Card>
  );
}

function TemplateCard({
  template,
  onUse,
}: {
  template: WorkflowTemplate;
  onUse: () => void;
}) {
  return (
    <Card className="p-4 space-y-3 flex flex-col h-full">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <Layout className="h-4 w-4 text-zinc-600" />
          <h3 className="text-sm font-semibold text-zinc-900">{template.name}</h3>
        </div>
        <p className="text-[13px] text-zinc-600 leading-relaxed">{template.description}</p>
      </div>

      <ol className="space-y-2 flex-1">
        {template.steps.map((step, i) => (
          <li key={i} className="flex items-start gap-2 text-[12px] text-zinc-600">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-[10px] font-semibold text-zinc-700 ring-1 ring-zinc-200">
              {i + 1}
            </span>
            <span className="pt-0.5">{step}</span>
          </li>
        ))}
      </ol>

      <div className="flex items-center justify-between pt-3 border-t border-zinc-100">
        <span className="text-[11px] text-zinc-500">
          {template.uses > 0 ? `${template.uses.toLocaleString()} variants · ` : ""}
          {template.category}
        </span>
        <Button variant="primary" size="sm" onClick={onUse}>
          Use template
        </Button>
      </div>
    </Card>
  );
}

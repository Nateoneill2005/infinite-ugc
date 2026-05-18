/** /content-library — Swipe File / Content Library.
 *  Browse & recreate top-performing UGC ads.
 *  Inspired by MakeUGC Content Library + Arcads workflow templates.
 */
import { useState } from "react";
import {
  Search,
  BookOpen,
  TrendingUp,
  Copy,
  Play,
  ExternalLink,
  Filter,
  Star,
  Bookmark,
  BookmarkCheck,
  Eye,
  Heart,
  MessageCircle,
  Share2,
  Flame,
  ChevronRight,
  Layout,
  FileText,
} from "lucide-react";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

// ── Constants ─────────────────────────────────────────────────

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

// ── Mock Data ─────────────────────────────────────────────────

const MOCK_SWIPES: SwipeEntry[] = [
  { id: "sw1", title: "POV: Your skin finally clears up", hook: "POV: you stopped listening to dermatologists and did THIS instead", category: "Skincare", format: "POV", platform: "TikTok", duration_label: "15-30s", views: 2400000, likes: 184000, comments: 3200, shares: 12000, engagement_rate: 8.3, thumbnail_color: "#ec4899", brand: "GlowUp Serum", why_it_works: "Contrarian hook + relatable pain point + visual transformation", script_preview: "POV: you stopped listening to dermatologists and did THIS instead...\n\n[Shows bad skin] Three months ago my skin looked like this.\n[Shows product] Then I found this $12 serum.\n[Shows clear skin] And now? People ask if I got a facial.\n\nLink in bio if you want clear skin by next month." },
  { id: "sw2", title: "I tried every protein powder so you don't have to", hook: "I spent $500 testing 12 protein powders and here's the ONLY one worth buying", category: "Supplements", format: "Comparison", platform: "TikTok", duration_label: "30-60s", views: 5600000, likes: 320000, comments: 8900, shares: 45000, engagement_rate: 6.7, thumbnail_color: "#10b981", brand: "Whey King", why_it_works: "Authority positioning + saves viewer time + specific number hook", script_preview: "I spent $500 testing 12 protein powders so you don't have to.\n\n[Holds up powders] These 4? Tasted like chalk.\nThese 3? Gave me stomach issues.\nThese 2? Way overpriced for what you get.\n\n[Holds winner] This one? 30g protein, tastes like a milkshake, and it's $29.\n\nYou're welcome." },
  { id: "sw3", title: "Day in my life as a remote founder", hook: "5am morning routine of a founder who makes $50k/month from home", category: "SaaS", format: "Day In My Life", platform: "Reels", duration_label: "60s+", views: 890000, likes: 67000, comments: 1200, shares: 8900, engagement_rate: 8.7, thumbnail_color: "#3b82f6", brand: "BuildFast.io", why_it_works: "Aspirational lifestyle + specific income claim + routine format", script_preview: "5am morning routine of a founder making $50k/month from home.\n\n5:00 — Wake up, no alarm\n5:15 — Cold plunge + journaling\n5:45 — Check MRR dashboard [shows $52k]\n6:00 — Deep work: shipping features\n8:00 — Team standup (async)\n\nThe secret? I built a product people actually need.\nLink in bio." },
  { id: "sw4", title: "What's in my gym bag", hook: "The $15 Amazon find that changed my workouts forever", category: "Fitness", format: "Unboxing", platform: "TikTok", duration_label: "15-30s", views: 3200000, likes: 245000, comments: 5600, shares: 23000, engagement_rate: 8.5, thumbnail_color: "#f59e0b", brand: "FitGrip Pro", why_it_works: "Curiosity gap + low price anchor + 'forever' claim creates urgency", script_preview: "The $15 Amazon find that changed my workouts forever.\n\n[Opens gym bag] Okay so everyone keeps asking what's in my gym bag.\n[Pulls out product] THIS. It's a wrist grip trainer.\nBefore: I could barely do 5 pull-ups.\nNow: I do 20 without thinking about it.\n\n$15. Link in bio. Thank me later." },
  { id: "sw5", title: "Finance girl explains investing", hook: "Stop saving money. Here's what rich people do instead.", category: "Finance", format: "Testimonial", platform: "Reels", duration_label: "30-60s", views: 7800000, likes: 560000, comments: 12000, shares: 89000, engagement_rate: 8.5, thumbnail_color: "#8b5cf6", brand: "WealthSimple", why_it_works: "Contrarian hook + authority persona + simple explanation", script_preview: "Stop saving money. Here's what rich people do instead.\n\nI know this sounds crazy but saving money is actually losing money.\nInflation is 3.5%. Your savings account pays 0.5%.\nYou're literally getting poorer every year.\n\nRich people? They invest. Even $50/month.\nI use [app] because it auto-invests your spare change.\n\nStart with $1. Link in bio." },
  { id: "sw6", title: "Before & after kitchen transformation", hook: "My landlord said I couldn't change anything. Watch this.", category: "Home", format: "Before-After", platform: "TikTok", duration_label: "15-30s", views: 12000000, likes: 890000, comments: 15000, shares: 120000, engagement_rate: 8.5, thumbnail_color: "#ef4444", brand: "RenterStyle", why_it_works: "Rebellion hook + visual transformation + relatable constraint", script_preview: "My landlord said I couldn't change anything. Watch this.\n\n[Shows ugly kitchen] This is what I started with.\n[Peel and stick tiles] $40 Amazon peel-and-stick backsplash.\n[Contact paper] $12 marble contact paper on counters.\n[Shows final] And THIS is my kitchen now.\n\nAll removable. Landlord approved. Links in bio." },
  { id: "sw7", title: "Get ready with me for a $10k sales call", hook: "Getting ready for a sales call that could change my life", category: "SaaS", format: "Get Ready With Me", platform: "TikTok", duration_label: "30-60s", views: 1800000, likes: 134000, comments: 2800, shares: 15000, engagement_rate: 8.4, thumbnail_color: "#667eea", brand: "CloseIO", why_it_works: "Vulnerability + high stakes + GRWM format drives watch time", script_preview: "Getting ready for a sales call that could change my life.\n\n[Doing makeup] Okay so this prospect is a $10k/month deal.\nI've been working on this for 3 months.\n[Picks outfit] Power blazer. Always.\n[In car] Okay I'm nervous. But I practiced my demo 6 times.\n\n[After call, excited] WE GOT IT. $10K MRR. I'm shaking.\n\nIf you're in sales, the tool I used for my demo is in bio." },
  { id: "sw8", title: "Street interview: what's your side hustle", hook: "I asked strangers how much they make on the side", category: "Finance", format: "Street Interview", platform: "Shorts", duration_label: "30-60s", views: 4500000, likes: 310000, comments: 7800, shares: 34000, engagement_rate: 7.8, thumbnail_color: "#06b6d4", brand: "Hustlr App", why_it_works: "Social proof + curiosity + multiple stories in one video", script_preview: "I asked strangers in NYC how much they make on the side.\n\nPerson 1: I flip furniture. $2k/month.\nPerson 2: I tutor math online. $800/week.\nPerson 3: I have a print-on-demand store. $5k last month.\nPerson 4: I walk dogs on [app]. $1,200/month just weekends.\n\nThe craziest one? Person 5 made $12k last month reselling sneakers.\n\nWhat's YOUR side hustle? Comment below." },
  { id: "sw9", title: "Unboxing the viral TikTok dog toy", hook: "My dog has destroyed every toy in 5 minutes. Until now.", category: "Pet", format: "Unboxing", platform: "TikTok", duration_label: "15-30s", views: 9200000, likes: 720000, comments: 18000, shares: 95000, engagement_rate: 9.1, thumbnail_color: "#a855f7", brand: "IndestructiBall", why_it_works: "Pet content + destruction challenge + specific claim", script_preview: "My dog has destroyed every toy in 5 minutes. Until now.\n\n[Shows destroyed toys] RIP to every toy he's ever had.\n[Opens box] This claims to be indestructible.\n[Dog plays aggressively] 10 minutes... still going.\n[24 hours later] IT SURVIVED.\n\nLink in bio. Your aggressive chewer needs this." },
  { id: "sw10", title: "Story time: fired then made 6 figures", hook: "I got fired on a Monday. By Friday I had my first client.", category: "SaaS", format: "Story Time", platform: "TikTok", duration_label: "60s+", views: 3400000, likes: 267000, comments: 4500, shares: 28000, engagement_rate: 8.8, thumbnail_color: "#f43f5e", brand: "FreelanceOS", why_it_works: "Underdog narrative + specific timeline + emotional stakes", script_preview: "I got fired on a Monday. By Friday I had my first client.\n\nMonday: Boss calls me in. 'We're letting you go.'\nTuesday: Panic. Applied to 30 jobs.\nWednesday: Realized I hated applying. Started freelancing.\nThursday: Posted on LinkedIn what happened. Got 50 DMs.\nFriday: Closed my first $3k client.\n\n6 months later? $14k/month. No boss.\n\nThe tool I use to manage everything? Link in bio." },
];

const MOCK_TEMPLATES: WorkflowTemplate[] = [
  { id: "wt1", name: "UGC Ad Generator", description: "Script → Avatar → B-Roll → Captions → Music → Export", steps: ["Write/generate script", "Select avatar + emotion", "Generate talking head", "Add B-roll scenes", "Auto-caption (TikTok style)", "Add background music", "Export 9:16"], category: "Standard", uses: 12400, author: "System" },
  { id: "wt2", name: "Actor Swap Test", description: "Same script, 5 different actors → find the winner", steps: ["Import winning script", "Select 5 diverse actors", "Generate all 5 variations", "Compare side-by-side", "Pick winner by gut + data"], category: "Testing", uses: 8900, author: "System" },
  { id: "wt3", name: "Hook Variation Machine", description: "1 concept → 10 hooks → 10 videos → find viral hook", steps: ["Enter product concept", "Generate 10 hook variations", "Select avatar", "Batch generate 10 videos", "A/B test on platform"], category: "Testing", uses: 15600, author: "System" },
  { id: "wt4", name: "B-Roll from Talking Ad", description: "Extract key moments → generate cinematic B-roll", steps: ["Upload talking head video", "AI identifies key moments", "Generate B-roll for each moment", "Composite B-roll over talking head", "Add transitions"], category: "Enhancement", uses: 6700, author: "System" },
  { id: "wt5", name: "Brand Film Generator", description: "Product URL → full brand story video", steps: ["Paste product URL", "AI scrapes product info", "Generate brand narrative script", "Select cinematic style", "Generate scenes + VO", "Assembly with music"], category: "Premium", uses: 4300, author: "System" },
  { id: "wt6", name: "Creator Cloner", description: "Upload reference → clone style for all future videos", steps: ["Upload 3-5 reference videos", "AI analyzes style/pacing/tone", "Creates style profile", "Apply to any new script", "Generate in cloned style"], category: "Premium", uses: 3100, author: "System" },
  { id: "wt7", name: "Multilingual Campaign", description: "1 video → 10 languages with lip-sync", steps: ["Generate base video (English)", "Select target languages", "AI translates script", "Re-render with lip-sync per language", "Export all variations"], category: "Localization", uses: 9200, author: "System" },
  { id: "wt8", name: "Product Demo + UGC Hybrid", description: "Screen recording + talking head composite", steps: ["Upload screen recording / product footage", "Write reaction/commentary script", "Generate talking head (green screen)", "Composite: picture-in-picture", "Add captions + CTA"], category: "Standard", uses: 7800, author: "System" },
];

// ── Component ─────────────────────────────────────────────────

export default function ContentLibrary() {
  const [tab, setTab] = useState<Tab>("swipe");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");
  const [format, setFormat] = useState("All");
  const [platform, setPlatform] = useState("All");
  const [durationFilter, setDurationFilter] = useState("All");
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [expandedSwipe, setExpandedSwipe] = useState<string | null>(null);

  const filteredSwipes = MOCK_SWIPES.filter((s) => {
    if (search && !s.title.toLowerCase().includes(search.toLowerCase()) && !s.hook.toLowerCase().includes(search.toLowerCase())) return false;
    if (category !== "All" && s.category !== category) return false;
    if (format !== "All" && s.format !== format) return false;
    if (platform !== "All" && s.platform !== platform) return false;
    if (durationFilter !== "All" && s.duration_label !== durationFilter) return false;
    return true;
  });

  const filteredTemplates = MOCK_TEMPLATES.filter((t) => {
    if (search && !t.name.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  function toggleSave(id: string) {
    setSaved((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  function formatNum(n: number): string {
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
    if (n >= 1_000) return `${(n / 1_000).toFixed(0)}K`;
    return String(n);
  }

  return (
    <div className="flex flex-col h-full">
      {/* ── Header tabs ─────────────────────────── */}
      <div className="shrink-0 flex items-center gap-1 px-4 py-2 border-b border-white/[0.06] bg-zinc-950/60">
        {([
          { v: "swipe" as Tab, icon: Flame, label: "Swipe File", count: MOCK_SWIPES.length },
          { v: "templates" as Tab, icon: Layout, label: "Workflow Templates", count: MOCK_TEMPLATES.length },
          { v: "saved" as Tab, icon: BookmarkCheck, label: "Saved", count: saved.size },
        ]).map(({ v, icon: Ic, label, count }) => (
          <button
            key={v}
            onClick={() => setTab(v)}
            className={cn(
              "flex items-center gap-2 px-4 py-2 rounded-lg text-[12px] font-medium transition",
              tab === v
                ? "bg-white/[0.06] text-zinc-100 shadow-sm"
                : "text-zinc-500 hover:text-zinc-300 hover:bg-white/[0.03]",
            )}
          >
            <Ic className="h-3.5 w-3.5" />
            {label}
            <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-white/[0.04] text-zinc-500">{count}</span>
          </button>
        ))}
      </div>

      {/* ── Search + filters ────────────────────── */}
      <div className="shrink-0 px-4 py-3 border-b border-white/[0.06] space-y-2">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-600" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tab === "swipe" ? "Search winning ads..." : "Search templates..."}
            className="w-full bg-zinc-900/60 pl-9 pr-3 py-2 rounded-lg text-[12px] text-zinc-200 ring-1 ring-white/[0.08] focus:outline-none focus:ring-violet-500/40 placeholder-zinc-600"
          />
        </div>

        {tab === "swipe" && (
          <div className="flex flex-wrap gap-2">
            <FilterPills label="Category" options={CATEGORIES} value={category} onChange={setCategory} />
            <FilterPills label="Format" options={FORMATS} value={format} onChange={setFormat} />
            <FilterPills label="Platform" options={PLATFORMS} value={platform} onChange={setPlatform} />
            <FilterPills label="Duration" options={DURATIONS} value={durationFilter} onChange={setDurationFilter} />
          </div>
        )}
      </div>

      {/* ── Content ─────────────────────────────── */}
      <div className="flex-1 overflow-y-auto">
        {tab === "swipe" && (
          <div className="p-4 space-y-2">
            {filteredSwipes.length === 0 ? (
              <EmptyState icon={BookOpen} text="No ads match these filters" />
            ) : (
              filteredSwipes.map((entry) => (
                <SwipeCard
                  key={entry.id}
                  entry={entry}
                  isSaved={saved.has(entry.id)}
                  expanded={expandedSwipe === entry.id}
                  onToggleSave={() => toggleSave(entry.id)}
                  onToggleExpand={() => setExpandedSwipe(expandedSwipe === entry.id ? null : entry.id)}
                  onRecreate={() => toast({ title: "Opening in Studio...", description: `Hook: "${entry.hook}"`, tone: "violet" })}
                  formatNum={formatNum}
                />
              ))
            )}
          </div>
        )}

        {tab === "templates" && (
          <div className="p-4 grid grid-cols-2 xl:grid-cols-3 gap-3">
            {filteredTemplates.map((tpl) => (
              <TemplateCard
                key={tpl.id}
                template={tpl}
                onUse={() => toast({ title: `Template "${tpl.name}" loaded`, tone: "emerald" })}
              />
            ))}
          </div>
        )}

        {tab === "saved" && (
          <div className="p-4 space-y-2">
            {saved.size === 0 ? (
              <EmptyState icon={Bookmark} text="Save ads from the Swipe File to build your collection" />
            ) : (
              MOCK_SWIPES.filter((s) => saved.has(s.id)).map((entry) => (
                <SwipeCard
                  key={entry.id}
                  entry={entry}
                  isSaved
                  expanded={expandedSwipe === entry.id}
                  onToggleSave={() => toggleSave(entry.id)}
                  onToggleExpand={() => setExpandedSwipe(expandedSwipe === entry.id ? null : entry.id)}
                  onRecreate={() => toast({ title: "Opening in Studio...", tone: "violet" })}
                  formatNum={formatNum}
                />
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Sub-components ────────────────────────────────────────────

function FilterPills({
  label, options, value, onChange,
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
      className="bg-zinc-900/60 text-[10px] text-zinc-400 px-2 py-1 rounded-md ring-1 ring-white/[0.06] focus:outline-none focus:ring-violet-500/30"
    >
      {options.map((o) => (
        <option key={o} value={o}>{label}: {o}</option>
      ))}
    </select>
  );
}

function SwipeCard({
  entry, isSaved, expanded, onToggleSave, onToggleExpand, onRecreate, formatNum,
}: {
  entry: SwipeEntry;
  isSaved: boolean;
  expanded: boolean;
  onToggleSave: () => void;
  onToggleExpand: () => void;
  onRecreate: () => void;
  formatNum: (n: number) => string;
}) {
  return (
    <div className="rounded-xl bg-zinc-900/60 ring-1 ring-white/[0.06] overflow-hidden hover:ring-white/[0.12] transition">
      <button onClick={onToggleExpand} className="w-full flex items-center gap-3 px-4 py-3 text-left">
        {/* Thumbnail */}
        <div
          className="w-12 h-12 rounded-lg shrink-0 flex items-center justify-center"
          style={{ background: entry.thumbnail_color }}
        >
          <Play className="h-4 w-4 text-white/80" />
        </div>

        {/* Info */}
        <div className="flex-1 min-w-0">
          <div className="text-[12px] font-semibold text-zinc-200 truncate">{entry.title}</div>
          <div className="text-[10px] text-violet-400 font-medium truncate mt-0.5">"{entry.hook}"</div>
          <div className="flex items-center gap-2 mt-1">
            <span className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06] text-zinc-500">{entry.format}</span>
            <span className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06] text-zinc-500">{entry.category}</span>
            <span className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06] text-zinc-500">{entry.platform}</span>
            <span className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06] text-zinc-500">{entry.duration_label}</span>
          </div>
        </div>

        {/* Stats */}
        <div className="flex items-center gap-3 shrink-0 text-[10px] text-zinc-500">
          <span className="flex items-center gap-1"><Eye className="h-3 w-3" /> {formatNum(entry.views)}</span>
          <span className="flex items-center gap-1"><Heart className="h-3 w-3" /> {formatNum(entry.likes)}</span>
          <span className="flex items-center gap-1 text-emerald-500 font-medium">{entry.engagement_rate}% ER</span>
          <ChevronRight className={cn("h-4 w-4 text-zinc-600 transition-transform", expanded && "rotate-90")} />
        </div>
      </button>

      {expanded && (
        <div className="px-4 pb-4 pt-1 border-t border-white/[0.04] space-y-3">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">Why It Works</div>
              <div className="text-[11px] text-zinc-300 leading-relaxed">{entry.why_it_works}</div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">Stats</div>
              <div className="grid grid-cols-2 gap-1 text-[10px]">
                <span className="text-zinc-500">Views:</span><span className="text-zinc-300">{formatNum(entry.views)}</span>
                <span className="text-zinc-500">Likes:</span><span className="text-zinc-300">{formatNum(entry.likes)}</span>
                <span className="text-zinc-500">Comments:</span><span className="text-zinc-300">{formatNum(entry.comments)}</span>
                <span className="text-zinc-500">Shares:</span><span className="text-zinc-300">{formatNum(entry.shares)}</span>
                <span className="text-zinc-500">Brand:</span><span className="text-zinc-300">{entry.brand}</span>
              </div>
            </div>
          </div>

          <div>
            <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1">Script</div>
            <pre className="text-[10px] text-zinc-400 whitespace-pre-wrap leading-relaxed bg-zinc-800/40 rounded-lg p-3 ring-1 ring-white/[0.04]">
              {entry.script_preview}
            </pre>
          </div>

          <div className="flex items-center gap-2">
            <Button variant="primary" size="sm" onClick={onRecreate}>
              <Play className="h-3 w-3 mr-1" /> Recreate in Studio
            </Button>
            <Button variant="secondary" size="sm" onClick={() => {
              navigator.clipboard.writeText(entry.script_preview);
              toast({ title: "Script copied!" });
            }}>
              <Copy className="h-3 w-3 mr-1" /> Copy Script
            </Button>
            <button
              onClick={onToggleSave}
              className={cn(
                "p-1.5 rounded-lg ring-1 transition",
                isSaved ? "bg-violet-500/15 ring-violet-500/30 text-violet-400" : "ring-white/[0.06] text-zinc-500 hover:text-zinc-300",
              )}
            >
              {isSaved ? <BookmarkCheck className="h-3.5 w-3.5" /> : <Bookmark className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function TemplateCard({ template, onUse }: { template: WorkflowTemplate; onUse: () => void }) {
  return (
    <div className="rounded-xl bg-zinc-900/60 ring-1 ring-white/[0.06] p-4 space-y-3 hover:ring-violet-500/20 transition">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <Layout className="h-3.5 w-3.5 text-violet-400" />
          <span className="text-[12px] font-semibold text-zinc-200">{template.name}</span>
        </div>
        <p className="text-[10px] text-zinc-500 leading-relaxed">{template.description}</p>
      </div>

      <div className="space-y-1">
        {template.steps.map((step, i) => (
          <div key={i} className="flex items-center gap-2 text-[10px] text-zinc-400">
            <div className="w-4 h-4 rounded-full bg-zinc-800 ring-1 ring-white/[0.08] flex items-center justify-center text-[8px] font-bold text-zinc-500 shrink-0">
              {i + 1}
            </div>
            {step}
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-white/[0.04]">
        <div className="flex items-center gap-2 text-[9px] text-zinc-600">
          <span>{template.uses.toLocaleString()} uses</span>
          <span>·</span>
          <span className="px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06]">{template.category}</span>
        </div>
        <Button variant="primary" size="sm" onClick={onUse} className="h-6 px-2 text-[10px]">
          Use Template
        </Button>
      </div>
    </div>
  );
}

function EmptyState({ icon: Ic, text }: { icon: typeof BookOpen; text: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 gap-3 text-center">
      <Ic className="h-8 w-8 text-zinc-700" />
      <p className="text-[13px] text-zinc-500">{text}</p>
    </div>
  );
}

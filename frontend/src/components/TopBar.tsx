/** Top bar — breadcrumbs, search, credits, notifications. */
import { useEffect, useState, useRef } from "react";
import { useLocation, Link } from "react-router-dom";
import { Search, Zap, Bell, ChevronRight, CheckCircle2, XCircle, Film, Building2 } from "lucide-react";
import { system, episodes as episodesApi, type Episode } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useClientContext } from "@/hooks/useClientContext";
import { BRAND_LABELS } from "@/lib/brandLabels";
import { openCommandPalette } from "@/lib/studioHandoff";

const CMD_PALETTE_HINT_KEY = "drama_cmd_palette_hint_seen";
const isMac =
  typeof navigator !== "undefined" &&
  /Mac|iPhone|iPad|iPod/.test(navigator.platform);

const ROUTE_LABELS: Record<string, string> = {
  "": "Dashboard",
  generate: "Create",
  drama: "AI Drama",
  studio: "UGC Studio",
  avatars: "Actors",
  "bulk-avatars": "Actors",
  "content-library": "Swipe File",
  compose: "Workflow Builder",
  episodes: "My Videos",
  series: "Series",
  characters: "Actors",
  "clone-reel": "Clone Reel",
  library: "Media Library",
  clients: "Brands",
  brands: "Brands",
  "ad-creatives": "Ad Creatives",
  hooks: "Hooks",
  performance: "Performance",
  editor: "Video Editor",
  export: "Export",
  dubbing: "Dubbing",
  pipeline: "Workflow Builder",
  workflows: "Saved Workflows",
  "workflow-canvas": "Workflow Builder",
  "workflow-builder": "Workflow Builder",
  operator: "Infinite UGC",
  brand: "Brand Kit",
  analytics: "Analytics",
  settings: "Settings",
  notifications: "Notifications",
  "url-to-ad": "URL → Ad",
  team: "Team Approvals",
  "product-interactions": "Product Interactions",
  "competitor-ads": "Competitor Ads",
  "content-scraper": "Content Scraper",
  "white-label": "White Label",
  prompts: "Prompts KB",
  captions: "Caption Styles",
  angles: "Angles",
};

export function TopBar() {
  const [spend, setSpend] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  const [recentEps, setRecentEps] = useState<Episode[]>([]);
  const [showCmdHint, setShowCmdHint] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);
  const { user } = useAuth();
  const { clientId, setClientId, clientList } = useClientContext();
  const location = useLocation();

  useAuthPoll(async () => {
    const [c, eps] = await Promise.all([
      system.costs(),
      episodesApi.list(),
    ]);
    setSpend(c.total_usd);
    setRecentEps(eps.slice(0, 5));
  }, 10000, !!user);

  useEffect(() => {
    try {
      setShowCmdHint(localStorage.getItem(CMD_PALETTE_HINT_KEY) !== "1");
    } catch {
      setShowCmdHint(false);
    }
  }, []);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const segments = location.pathname.split("/").filter(Boolean);
  const crumbs = segments.map((seg, i) => ({
    label: ROUTE_LABELS[seg] ?? seg,
    path: "/" + segments.slice(0, i + 1).join("/"),
  }));

  return (
    <header className="flex h-12 items-center gap-3 border-b border-zinc-200 bg-white/95 px-5 backdrop-blur-sm">
      <nav className="flex min-w-0 items-center gap-1 text-[12.5px]">
        <Link to="/" className="shrink-0 text-zinc-500 transition hover:text-zinc-900">
          Home
        </Link>
        {crumbs.map((c) => (
          <span key={c.path} className="flex min-w-0 items-center gap-1">
            <ChevronRight className="h-3 w-3 shrink-0 text-zinc-700" />
            <Link
              to={c.path}
              className="truncate font-medium text-zinc-700 transition hover:text-zinc-900"
            >
              {c.label}
            </Link>
          </span>
        ))}
      </nav>

      <div className="flex-1" />

      <div className="relative">
        <button
          type="button"
          onClick={() => {
            try {
              localStorage.setItem(CMD_PALETTE_HINT_KEY, "1");
            } catch {
              /* ignore */
            }
            setShowCmdHint(false);
            openCommandPalette();
          }}
          className="flex h-7 w-56 items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 text-zinc-500 transition hover:border-zinc-300 hover:text-zinc-700"
          aria-label="Open command palette"
        >
          <Search className="h-3 w-3" />
          <span className="flex-1 text-left text-[11.5px]">Jump anywhere…</span>
          <kbd className="kbd text-[9px]">{isMac ? "⌘" : "Ctrl+"}K</kbd>
        </button>
        {showCmdHint && (
          <div className="absolute right-0 top-full z-50 mt-1.5 w-52 rounded-lg border border-zinc-200 bg-zinc-900 px-2.5 py-2 text-[10.5px] leading-snug text-white shadow-lg">
            Press {isMac ? "⌘K" : "Ctrl+K"} anytime to jump pages or start a new ad.
          </div>
        )}
      </div>

      <div className="flex h-7 items-center gap-1.5">
          <Building2 className="h-3 w-3 text-zinc-400" />
          <select
            value={clientId ?? ""}
            onChange={(e) => setClientId(e.target.value ? Number(e.target.value) : undefined)}
            aria-label="Active brand workspace"
            className="h-7 cursor-pointer appearance-none rounded-lg border border-zinc-200 bg-white pr-5 text-[11.5px] text-zinc-700 transition focus:outline-none focus:ring-2 focus:ring-zinc-900/10"
            style={{
              backgroundImage:
                "url(\"data:image/svg+xml,%3csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 20 20'%3e%3cpath stroke='%236b7280' stroke-linecap='round' stroke-linejoin='round' stroke-width='1.5' d='M6 8l4 4 4-4'/%3e%3c/svg%3e\")",
              backgroundPosition: "right 4px center",
              backgroundRepeat: "no-repeat",
              backgroundSize: "16px",
            }}
          >
            <option value="">{BRAND_LABELS.topBarAll}</option>
            {clientList.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>

      <div className="flex h-7 items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5">
        <Zap className="h-3 w-3 text-amber-500" />
        <span className="tnum text-[11.5px] font-semibold text-zinc-900">
          ${spend.toFixed(2)}
        </span>
      </div>

      <div className="relative" ref={notifRef}>
        <button
          type="button"
          onClick={() => setNotifOpen(!notifOpen)}
          className="relative inline-flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
        >
          <Bell className="h-3.5 w-3.5" />
          {recentEps.some((e) => e.status === "done" || e.status === "error") && (
            <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-[#1e40af] ring-2 ring-white" />
          )}
        </button>
        {notifOpen && (
          <div className="absolute right-0 top-full z-50 mt-1.5 w-80 overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-lg">
            <div className="border-b border-zinc-100 px-3.5 py-2.5">
              <span className="text-[12px] font-semibold text-zinc-900">Activity</span>
            </div>
            <div className="max-h-64 divide-y divide-zinc-100 overflow-y-auto">
              {recentEps.length === 0 ? (
                <div className="px-3.5 py-6 text-center text-[12px] text-zinc-500">
                  No recent activity
                </div>
              ) : (
                recentEps.map((ep) => (
                  <Link
                    key={ep.id}
                    to={`/episodes/${ep.id}`}
                    onClick={() => setNotifOpen(false)}
                    className="flex items-start gap-2.5 px-3.5 py-2.5 transition hover:bg-zinc-50"
                  >
                    <div className="mt-0.5">
                      {ep.status === "done" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      ) : ep.status === "error" ? (
                        <XCircle className="h-3.5 w-3.5 text-rose-600" />
                      ) : (
                        <Film className="h-3.5 w-3.5 text-zinc-400" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[12px] font-medium text-zinc-900">{ep.title}</p>
                      <p className="mt-0.5 text-[10.5px] text-zinc-500">
                        {ep.status === "done"
                          ? "Render complete"
                          : ep.status === "error"
                            ? "Render failed"
                            : ep.status === "running"
                              ? "Rendering…"
                              : "Draft"}
                        {" · "}
                        {new Date(ep.created_at * 1000).toLocaleDateString()}
                      </p>
                    </div>
                  </Link>
                ))
              )}
            </div>
            <Link
              to="/episodes"
              onClick={() => setNotifOpen(false)}
              className="block border-t border-zinc-100 px-3.5 py-2 text-center text-[11px] text-zinc-500 transition hover:text-zinc-900"
            >
              View all videos
            </Link>
          </div>
        )}
      </div>

      <div className="flex h-7 w-7 items-center justify-center rounded-full bg-zinc-900 text-[10px] font-bold uppercase text-white">
        {user?.email?.[0] ?? "?"}
      </div>
    </header>
  );
}

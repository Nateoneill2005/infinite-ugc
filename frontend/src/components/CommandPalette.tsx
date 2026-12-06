/** ⌘K command palette — real cmdk lib, Linear-style. */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import {
  Search,
  Sparkles,
  Film,
  Settings,
  LayoutDashboard,
  Clapperboard,
  Megaphone,
  ShoppingBag,
  User,
  Bookmark,
  Wand2,
  Palette,
  BookOpen,
  Cpu,
  ArrowRight,
  ListOrdered,
  LayoutGrid,
  ImageIcon,
  Captions,
  Building2,
  Video,
  Zap,
  Target,
  Link2,
  Eye,
  Radar,
  BarChart3,
  Scissors,
  Download,
  Languages,
  GitBranch,
  Activity,
  Flame,
  UsersRound,
  Shield,
  Webhook,
  Bell,
  CalendarClock,
  Crown,
  Bot,
} from "lucide-react";
import {
  workflows as wfApi,
  episodes as episodesApi,
  type Workflow,
  type Episode,
} from "@/lib/api";
import { STUDIO_BUILD_PATH, STUDIO_YAPPER_BUILD_PATH } from "@/lib/studioHandoff";

export function CommandPalette() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [userWorkflows, setUserWorkflows] = useState<Workflow[]>([]);
  const [isAdmin, setIsAdmin] = useState(false);
  const [latestEpisode, setLatestEpisode] = useState<Episode | null>(null);

  useEffect(() => {
    function toggle() {
      setOpen((o) => !o);
    }
    function handler(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        toggle();
      }
    }
    window.addEventListener("keydown", handler);
    window.addEventListener("ds:command-palette:toggle", toggle);
    return () => {
      window.removeEventListener("keydown", handler);
      window.removeEventListener("ds:command-palette:toggle", toggle);
    };
  }, []);


  useEffect(() => {
    if (open) {
      wfApi.list().then(setUserWorkflows).catch(() => {});
      episodesApi
        .list()
        .then((eps) => {
          const sorted = [...eps].sort((a, b) => b.created_at - a.created_at);
          setLatestEpisode(sorted[0] ?? null);
        })
        .catch(() => setLatestEpisode(null));
    }
  }, [open]);

  function go(path: string) {
    navigate(path);
    setOpen(false);
  }

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[15vh] animate-in"
      onClick={() => setOpen(false)}
    >
      <div className="absolute inset-0 bg-zinc-900/40 backdrop-blur-sm" />
      <div
        onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-xl mx-4"
      >
        <Command
          className="glass-strong rounded-2xl shadow-2xl overflow-hidden"
          shouldFilter
          loop
        >
          {/* Search input */}
          <div className="flex items-center gap-2 px-4 border-b border-zinc-200">
            <Search className="h-4 w-4 text-zinc-500 shrink-0" />
            <Command.Input
              autoFocus
              value={value}
              onValueChange={setValue}
              placeholder="Search or jump to..."
              className="flex-1 h-12 bg-transparent text-sm placeholder-zinc-600 focus:outline-none text-zinc-900"
            />
            <kbd className="kbd">ESC</kbd>
          </div>

          <Command.List className="max-h-[420px] overflow-y-auto p-2">
            <Command.Empty className="px-3 py-12 text-center">
              <div className="text-sm text-zinc-500">No results for</div>
              <div className="mt-1 text-zinc-700 font-medium">"{value}"</div>
            </Command.Empty>

            <Command.Group
              heading="Navigate"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-zinc-600 [&_[cmdk-group-heading]]:font-semibold"
            >
              <Item
                icon={<LayoutDashboard className="h-3.5 w-3.5" />}
                onSelect={() => go("/")}
                shortcut="G H"
              >
                Dashboard
              </Item>
              <Item
                icon={<Wand2 className="h-3.5 w-3.5 text-[#1e40af]" />}
                onSelect={() => go(STUDIO_BUILD_PATH)}
              >
                UGC Studio
              </Item>
              <Item
                icon={<Film className="h-3.5 w-3.5" />}
                onSelect={() => go("/episodes")}
                shortcut="G E"
              >
                My Videos
              </Item>
              <Item
                icon={<Radar className="h-3.5 w-3.5" />}
                onSelect={() => go("/content-scraper")}
              >
                Content Scraper
              </Item>
              <Item
                icon={<Eye className="h-3.5 w-3.5" />}
                onSelect={() => go("/competitor-ads")}
              >
                Competitor Ads
              </Item>
              <Item
                icon={<Film className="h-3.5 w-3.5" />}
                onSelect={() => go("/clone-reel")}
              >
                Clone Reel
              </Item>
              <Item
                icon={<Link2 className="h-3.5 w-3.5" />}
                onSelect={() => go("/url-to-ad")}
              >
                URL → Ad
              </Item>
              <Item
                icon={<GitBranch className="h-3.5 w-3.5" />}
                onSelect={() => go("/pipeline")}
                shortcut="⌘ M"
              >
                Workflow Builder
              </Item>
              <Item
                icon={<UsersRound className="h-3.5 w-3.5" />}
                onSelect={() => go("/avatars")}
                shortcut="G C"
              >
                Actors
              </Item>
              <Item
                icon={<Bookmark className="h-3.5 w-3.5" />}
                onSelect={() => go("/workflows")}
                shortcut="G W"
              >
                My Workflows
              </Item>
              <Item
                icon={<Bot className="h-3.5 w-3.5" />}
                onSelect={() => go("/studio")}
              >
                Infinite UGC (Operator)
              </Item>
              <Item
                icon={<Palette className="h-3.5 w-3.5" />}
                onSelect={() => go("/brand")}
                shortcut="G B"
              >
                Brand Kit
              </Item>
              <Item
                icon={<BookOpen className="h-3.5 w-3.5" />}
                onSelect={() => go("/prompts")}
                shortcut="G P"
              >
                Prompt KB
              </Item>
              <Item
                icon={<LayoutGrid className="h-3.5 w-3.5" />}
                onSelect={() => go("/slideshow")}
              >
                Photo Slideshow
              </Item>
              <Item
                icon={<ListOrdered className="h-3.5 w-3.5" />}
                onSelect={() => go("/sequences")}
              >
                Sequences
              </Item>
              <Item
                icon={<ImageIcon className="h-3.5 w-3.5" />}
                onSelect={() => go("/library")}
              >
                Media Library
              </Item>
              <Item
                icon={<Captions className="h-3.5 w-3.5" />}
                onSelect={() => go("/captions")}
              >
                Caption Styles
              </Item>
              <Item
                icon={<Building2 className="h-3.5 w-3.5" />}
                onSelect={() => go("/clients")}
              >
                Brands & Workspaces
              </Item>
              <Item
                icon={<Video className="h-3.5 w-3.5" />}
                onSelect={() => go("/ad-creatives")}
              >
                Ad Creatives
              </Item>
              <Item
                icon={<Zap className="h-3.5 w-3.5" />}
                onSelect={() => go("/hooks")}
              >
                Hook Generator
              </Item>
              <Item
                icon={<Target className="h-3.5 w-3.5" />}
                onSelect={() => go("/angles")}
              >
                Angles
              </Item>
              <Item
                icon={<Link2 className="h-3.5 w-3.5" />}
                onSelect={() => go("/url-to-ad")}
              >
                URL → Ad
              </Item>
              <Item
                icon={<Eye className="h-3.5 w-3.5" />}
                onSelect={() => go("/competitor-ads")}
              >
                Competitor Ads
              </Item>
              <Item
                icon={<Radar className="h-3.5 w-3.5" />}
                onSelect={() => go("/content-scraper")}
              >
                Content Scraper
              </Item>
              <Item
                icon={<BarChart3 className="h-3.5 w-3.5" />}
                onSelect={() => go("/performance")}
              >
                Performance
              </Item>
              <Item
                icon={<Scissors className="h-3.5 w-3.5" />}
                onSelect={() => go("/editor")}
              >
                Video Editor
              </Item>
              <Item
                icon={<Download className="h-3.5 w-3.5" />}
                onSelect={() => go("/export")}
              >
                Export
              </Item>
              <Item
                icon={<Languages className="h-3.5 w-3.5" />}
                onSelect={() => go("/dubbing")}
              >
                Dubbing
              </Item>
              <Item
                icon={<Activity className="h-3.5 w-3.5" />}
                onSelect={() => go("/analytics")}
              >
                Analytics
              </Item>
              <Item
                icon={<Shield className="h-3.5 w-3.5" />}
                onSelect={() => go("/audit-log")}
              >
                Audit Log
              </Item>
              <Item
                icon={<CalendarClock className="h-3.5 w-3.5" />}
                onSelect={() => go("/schedules")}
              >
                Schedules
              </Item>
              <Item
                icon={<Webhook className="h-3.5 w-3.5" />}
                onSelect={() => go("/webhooks")}
              >
                Webhooks
              </Item>
              <Item
                icon={<Bell className="h-3.5 w-3.5" />}
                onSelect={() => go("/notifications")}
              >
                Notifications
              </Item>
              {isAdmin && (
                <Item
                  icon={<Crown className="h-3.5 w-3.5" />}
                  onSelect={() => go("/admin")}
                >
                  Admin Panel
                </Item>
              )}
              <Item
                icon={<Flame className="h-3.5 w-3.5" />}
                onSelect={() => go("/content-library")}
              >
                Swipe File
              </Item>
              <Item
                icon={<Settings className="h-3.5 w-3.5" />}
                onSelect={() => go("/settings")}
              >
                Settings
              </Item>
            </Command.Group>

            <Command.Group
              heading="Quick actions"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-zinc-600 [&_[cmdk-group-heading]]:font-semibold mt-2"
            >
              <Item
                icon={<Wand2 className="h-3.5 w-3.5 text-[#1e40af]" />}
                hint="15s yapper"
                onSelect={() => go(STUDIO_YAPPER_BUILD_PATH)}
              >
                New yapper ad
              </Item>
              <Item
                icon={<Eye className="h-3.5 w-3.5" />}
                hint="Research"
                onSelect={() => go("/competitor-ads")}
              >
                Scrape competitors
              </Item>
              {latestEpisode && (
                <Item
                  icon={<Film className="h-3.5 w-3.5" />}
                  hint={latestEpisode.status}
                  onSelect={() => go(`/episodes/${latestEpisode.id}`)}
                >
                  Open latest video
                </Item>
              )}
            </Command.Group>

            <Command.Group
              heading="Create"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-zinc-600 [&_[cmdk-group-heading]]:font-semibold mt-2"
            >
              <Item
                icon={<Sparkles className="h-3.5 w-3.5 text-[#1e40af]" />}
                onSelect={() => go("/generate")}
                shortcut="⌘ N"
              >
                Create hub
              </Item>
              <Item
                icon={<Wand2 className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go(STUDIO_YAPPER_BUILD_PATH)}
              >
                UGC Studio Build
              </Item>
              <Item
                icon={<Clapperboard className="h-3.5 w-3.5" />}
                hint="Entertainment"
                onSelect={() => go("/drama")}
              >
                AI Drama
              </Item>
              <Item
                icon={<ShoppingBag className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/product-interactions")}
              >
                Product Demo
              </Item>
              <Item
                icon={<GitBranch className="h-3.5 w-3.5" />}
                hint="Tools"
                onSelect={() => go("/pipeline")}
              >
                Workflow Builder
              </Item>
              <Item
                icon={<Megaphone className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/ad-creatives")}
              >
                Ad Creatives
              </Item>
              <Item
                icon={<Link2 className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/url-to-ad")}
              >
                URL → Ad
              </Item>
            </Command.Group>

            {userWorkflows.length > 0 && (
              <Command.Group
                heading="My Workflows"
                className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-zinc-600 [&_[cmdk-group-heading]]:font-semibold mt-2"
              >
                {userWorkflows.slice(0, 10).map((wf) => (
                  <Item
                    key={wf.id}
                    icon={<Bookmark className="h-3.5 w-3.5 text-[#1e40af]" />}
                    hint={wf.studio}
                    onSelect={() => go(`/workflows/${wf.id}`)}
                  >
                    {wf.name}
                  </Item>
                ))}
              </Command.Group>
            )}
          </Command.List>

          {/* Footer */}
          <div className="flex items-center justify-between px-4 py-2 border-t border-zinc-200 text-[11px] text-zinc-600">
            <div className="flex items-center gap-3">
              <span className="flex items-center gap-1">
                <kbd className="kbd">↑</kbd>
                <kbd className="kbd">↓</kbd> nav
              </span>
              <span className="flex items-center gap-1">
                <kbd className="kbd">↵</kbd> select
              </span>
              <span className="flex items-center gap-1">
                <kbd className="kbd">⌘K</kbd> close
              </span>
            </div>
            <span className="text-zinc-700">Drama Studio</span>
          </div>
        </Command>
      </div>
    </div>
  );
}

function Item({
  children,
  icon,
  shortcut,
  hint,
  onSelect,
}: {
  children: React.ReactNode;
  icon?: React.ReactNode;
  shortcut?: string;
  hint?: string;
  onSelect: () => void;
}) {
  return (
    <Command.Item
      onSelect={onSelect}
      className="flex items-center gap-3 px-2 py-2 rounded-lg cursor-pointer text-[13px] text-zinc-800 data-[selected=true]:bg-zinc-100 data-[selected=true]:text-white transition group"
    >
      <span className="text-zinc-400 group-data-[selected=true]:text-zinc-700">
        {icon}
      </span>
      <span className="flex-1 truncate">{children}</span>
      {hint && (
        <span className="text-[10.5px] text-zinc-600 group-data-[selected=true]:text-zinc-400">
          {hint}
        </span>
      )}
      {shortcut && (
        <span className="flex items-center gap-0.5">
          {shortcut.split(" ").map((k) => (
            <kbd key={k} className="kbd">
              {k}
            </kbd>
          ))}
        </span>
      )}
      <ArrowRight className="h-3 w-3 text-zinc-700 opacity-0 group-data-[selected=true]:opacity-100 transition" />
    </Command.Item>
  );
}

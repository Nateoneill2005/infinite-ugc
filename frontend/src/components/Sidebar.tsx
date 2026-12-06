/** Sidebar — light editorial shell matching landing. */
import { NavLink, Link, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Sparkles,
  Film,
  Clapperboard,
  ChevronRight,
  Bookmark,
  Palette,
  ImageIcon,
  Building2,
  Zap,
  Video,
  BarChart3,
  Scissors,
  Download,
  Languages,
  GitBranch,
  Activity,
  LogOut,
  Wand2,
  Flame,
  UsersRound,
  PanelLeftClose,
  PanelLeft,
  ListOrdered,
  LayoutGrid,
  Target,
  Captions,
  Link2,
  Eye,
  Radar,
  BookOpen,
  Shield,
  Settings2,
  Webhook,
  Bell,
  CalendarClock,
  Crown,
  Trophy,
  Coins,
} from "lucide-react";
import { useEffect, useState, createContext, useContext, useCallback } from "react";
import { workflows as wfApi, type Workflow } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useWhiteLabel } from "@/hooks/useWhiteLabel";
import { cn } from "@/lib/cn";
import { STUDIO_BUILD_PATH } from "@/lib/studioHandoff";

const CollapsedCtx = createContext(false);

type SectionKey = "content" | "marketing" | "tools" | "workspace";

const DEFAULT_OPEN: Record<SectionKey, boolean> = {
  content: true,
  marketing: false,
  tools: false,
  workspace: false,
};

export function Sidebar() {
  const { user } = useAuth();
  const { brandName, config: wlConfig } = useWhiteLabel();
  const [collapsed, setCollapsed] = useState(false);
  const [wfOpen, setWfOpen] = useState(true);
  const [myWorkflows, setMyWorkflows] = useState<Workflow[]>([]);
  const [sections, setSections] = useState<Record<SectionKey, boolean>>(DEFAULT_OPEN);

  const toggleSection = useCallback((key: SectionKey) => {
    setSections((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);


  useAuthPoll(async () => {
    const list = await wfApi.list();
    setMyWorkflows(list);
  }, 15000, !!user);

  return (
    <CollapsedCtx.Provider value={collapsed}>
      <aside
        className={cn(
          "flex h-screen shrink-0 flex-col border-r border-zinc-200 bg-white transition-all duration-300 ease-out",
          collapsed ? "w-[52px]" : "w-56",
        )}
      >
        <div
          className={cn(
            "flex h-14 items-center border-b border-zinc-200",
            collapsed ? "justify-center px-0" : "gap-2.5 px-4",
          )}
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-zinc-900 shadow-sm overflow-hidden">
            {wlConfig?.logo_url ? (
              <img src={wlConfig.logo_url} alt="" className="h-full w-full object-contain" />
            ) : (
              <Clapperboard className="h-4 w-4 text-white" strokeWidth={2.5} />
            )}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-semibold leading-none tracking-tight text-zinc-900">
                {brandName}
              </div>
              <div className="mt-0.5 text-[10px] font-medium text-zinc-500">Studio</div>
            </div>
          )}
        </div>

        <div className={cn("flex-1 space-y-5 overflow-y-auto py-3", collapsed ? "px-1" : "px-2")}>
          <nav className="space-y-0.5">
            <NavItem to="/" icon={<LayoutDashboard className="h-4 w-4" />} label="Dashboard" end />
            <NavItem to={STUDIO_BUILD_PATH} icon={<Wand2 className="h-4 w-4" />} label="UGC Studio" accent />
            <NavItem to="/episodes" icon={<Film className="h-4 w-4" />} label="My Videos" />
            <NavItem to="/content-scraper" icon={<Radar className="h-4 w-4" />} label="Content Scraper" />
            <NavItem to="/competitor-ads" icon={<Eye className="h-4 w-4" />} label="Competitor Ads" />
            <NavItem to="/clone-reel" icon={<Film className="h-4 w-4" />} label="Clone Reel" />
            <NavItem to="/url-to-ad" icon={<Link2 className="h-4 w-4" />} label="URL to Ad" />
            <NavItem to="/pipeline" icon={<GitBranch className="h-4 w-4" />} label="Workflow Builder" shortcut="⌘M" />
          </nav>

          <SidebarSection label="Content" sectionKey="content" open={sections.content} onToggle={toggleSection} collapsed={collapsed}>
            <NavItem to="/drama" icon={<Clapperboard className="h-4 w-4" />} label="AI Drama" />
            <NavItem to="/generate" icon={<Sparkles className="h-4 w-4" />} label="Create" shortcut="⌘N" />
            <NavItem to="/slideshow" icon={<LayoutGrid className="h-4 w-4" />} label="Photo Slideshow" />
            <NavItem to="/sequences" icon={<ListOrdered className="h-4 w-4" />} label="Sequences" />
            <NavItem to="/avatars" icon={<UsersRound className="h-4 w-4" />} label="Actors" />
            <NavItem to="/library" icon={<ImageIcon className="h-4 w-4" />} label="Media Library" />
            <NavItem to="/captions" icon={<Captions className="h-4 w-4" />} label="Captions" />
          </SidebarSection>

          <SidebarSection label="Marketing" sectionKey="marketing" open={sections.marketing} onToggle={toggleSection} collapsed={collapsed}>
            <NavItem to="/content-library" icon={<Flame className="h-4 w-4" />} label="Swipe File" />
            <NavItem
              to="/clients"
              icon={<Building2 className="h-4 w-4" />}
              label="Brands"
              hint="Your brand or workspaces for agency clients"
            />
            <NavItem to="/ad-creatives" icon={<Video className="h-4 w-4" />} label="Ad Creatives" />
            <NavItem to="/hooks" icon={<Zap className="h-4 w-4" />} label="Hooks" />
            <NavItem to="/angles" icon={<Target className="h-4 w-4" />} label="Angles" />
            <NavItem to="/content-analyst" icon={<Sparkles className="h-4 w-4" />} label="Content Analyst" />
            <NavItem to="/performance" icon={<BarChart3 className="h-4 w-4" />} label="Performance" />
            <NavItem to="/winning-ads" icon={<Trophy className="h-4 w-4" />} label="Winning Ads" />
          </SidebarSection>

          <SidebarSection label="Tools" sectionKey="tools" open={sections.tools} onToggle={toggleSection} collapsed={collapsed}>
            <NavItem to="/broll" icon={<Film className="h-4 w-4" />} label="B-Roll Editor" />
            <NavItem to="/editor" icon={<Scissors className="h-4 w-4" />} label="Video Editor" />
            <NavItem to="/export" icon={<Download className="h-4 w-4" />} label="Export" />
            <NavItem to="/publish-queue" icon={<ListOrdered className="h-4 w-4" />} label="Publish Queue" />
            <NavItem to="/dubbing" icon={<Languages className="h-4 w-4" />} label="Dubbing" />
          </SidebarSection>

          <SidebarSection label="Workspace" sectionKey="workspace" open={sections.workspace} onToggle={toggleSection} collapsed={collapsed}>
            <NavItem to="/workflows" icon={<Bookmark className="h-4 w-4" />} label="Saved Workflows" badge={myWorkflows.length || undefined} />
            <NavItem to="/brand" icon={<Palette className="h-4 w-4" />} label="Brand Kit" />
            <NavItem to="/prompts" icon={<BookOpen className="h-4 w-4" />} label="Prompts KB" />
            <NavItem to="/analytics" icon={<Activity className="h-4 w-4" />} label="Analytics" />
            <NavItem to="/audit-log" icon={<Shield className="h-4 w-4" />} label="Audit Log" />
            <NavItem to="/schedules" icon={<CalendarClock className="h-4 w-4" />} label="Schedules" />
            <NavItem to="/webhooks" icon={<Webhook className="h-4 w-4" />} label="Webhooks" />
            <NavItem to="/notifications" icon={<Bell className="h-4 w-4" />} label="Notifications" />
            <NavItem to="/settings" icon={<Settings2 className="h-4 w-4" />} label="Settings" />
          </SidebarSection>

          {!collapsed && myWorkflows.length > 0 && (
            <div>
              <button
                type="button"
                onClick={() => setWfOpen(!wfOpen)}
                className="flex w-full items-center gap-1 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500 transition hover:text-zinc-800"
              >
                <ChevronRight
                  className={cn("h-3 w-3 transition-transform duration-200", wfOpen && "rotate-90")}
                />
                Recent
              </button>
              {wfOpen && (
                <div className="mt-1 space-y-0.5">
                  {myWorkflows.slice(0, 5).map((wf) => (
                    <NavLink
                      key={wf.id}
                      to={`/workflows/${wf.id}`}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center gap-2 truncate rounded-md px-2 py-1 text-[12px] transition",
                          isActive
                            ? "bg-zinc-100 font-medium text-zinc-900"
                            : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900",
                        )
                      }
                      title={wf.name}
                    >
                      <Bookmark className="h-3 w-3 shrink-0 text-zinc-400" />
                      <span className="truncate">{wf.name}</span>
                    </NavLink>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className={cn("space-y-1 border-t border-zinc-200 pb-3 pt-2", collapsed ? "px-1" : "px-2")}>
          <button
            type="button"
            onClick={() => setCollapsed(!collapsed)}
            className={cn(
              "flex w-full items-center gap-2.5 rounded-md text-[13px] font-medium text-zinc-600 transition hover:bg-zinc-50 hover:text-zinc-900",
              collapsed ? "justify-center px-0 py-1.5" : "px-2 py-1.5",
            )}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeft className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            {!collapsed && <span>Collapse</span>}
          </button>
          <UserFooter />
        </div>
      </aside>
    </CollapsedCtx.Provider>
  );
}

function SidebarSection({
  label,
  sectionKey,
  open,
  onToggle,
  collapsed,
  children,
}: {
  label: string;
  sectionKey: SectionKey;
  open: boolean;
  onToggle: (key: SectionKey) => void;
  collapsed: boolean;
  children: React.ReactNode;
}) {
  if (collapsed) {
    return <nav className="space-y-0.5">{children}</nav>;
  }
  return (
    <div>
      <button
        type="button"
        onClick={() => onToggle(sectionKey)}
        className="group flex w-full items-center gap-1 px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500 transition hover:text-zinc-800"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform duration-200", open && "rotate-90")}
        />
        {label}
      </button>
      {open && <nav className="mt-0.5 space-y-0.5">{children}</nav>}
    </div>
  );
}


function UserFooter() {
  const { user } = useAuth();
  const collapsed = useContext(CollapsedCtx);
  if (!user) return null;
  return (
    <div className={cn("flex items-center gap-2 py-1.5", collapsed ? "justify-center px-0" : "px-2")}>
      <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-[9px] font-bold uppercase text-white">
        {user.email[0]}
      </div>
      {!collapsed && (
        <>
          <span className="flex-1 truncate text-[11px] text-zinc-600" title={user.email}>
            Local instance
          </span>
        </>
      )}
    </div>
  );
}

function NavItem({
  to,
  icon,
  label,
  end,
  accent,
  badge,
  shortcut,
  hint,
}: {
  to: string;
  icon: React.ReactNode;
  label: string;
  end?: boolean;
  accent?: boolean;
  badge?: number;
  shortcut?: string;
  hint?: string;
}) {
  const collapsed = useContext(CollapsedCtx);
  const location = useLocation();
  const isActive = end ? location.pathname === to : location.pathname.startsWith(to);

  return (
    <NavLink
      to={to}
      end={end}
      title={hint ?? (collapsed ? label : undefined)}
      className={cn(
        "relative flex items-center rounded-lg text-[13px] font-medium transition-all duration-150",
        collapsed ? "justify-center px-0 py-2" : "gap-2.5 px-2.5 py-[7px]",
        isActive
          ? "bg-zinc-100 text-zinc-900"
          : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900",
      )}
    >
      {isActive && (
        <span className="absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-r-full bg-zinc-900" />
      )}
      <span
        className={cn(
          "shrink-0 transition-colors",
          accent && !isActive ? "text-[#1e40af]" : "",
        )}
      >
        {icon}
      </span>
      {!collapsed && (
        <>
          <span className="flex-1 truncate">{label}</span>
          {shortcut && (
            <kbd className="kbd text-[9px] opacity-50 transition-opacity group-hover:opacity-100">
              {shortcut}
            </kbd>
          )}
          {badge !== undefined && (
            <span className="flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-zinc-100 px-1 text-[10px] font-semibold tabular-nums text-zinc-700">
              {badge}
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

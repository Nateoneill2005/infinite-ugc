/** Sidebar — clean grouped navigation. */
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Sparkles,
  Film,
  Users,
  Settings,
  Clapperboard,
  ChevronRight,
  Bookmark,
  Palette,
  Cpu,
  Layers,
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
} from "lucide-react";
import { useEffect, useState } from "react";
import { workflows as wfApi, type Workflow } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";

export function Sidebar() {
  const [wfOpen, setWfOpen] = useState(true);
  const [myWorkflows, setMyWorkflows] = useState<Workflow[]>([]);

  useEffect(() => {
    wfApi.list().then(setMyWorkflows).catch(() => {});
    const id = setInterval(() => {
      wfApi.list().then(setMyWorkflows).catch(() => {});
    }, 15000);
    return () => clearInterval(id);
  }, []);

  return (
    <aside className="w-56 shrink-0 h-screen flex flex-col border-r border-white/[0.06] bg-zinc-950/80 backdrop-blur-xl">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-4 h-14 border-b border-white/[0.06]">
        <div className="relative">
          <div className="absolute inset-0 bg-violet-500/30 blur-md rounded-md" />
          <div className="relative w-7 h-7 rounded-md bg-gradient-to-br from-[#667eea] to-[#764ba2] flex items-center justify-center shadow-lg">
            <Clapperboard className="h-4 w-4 text-white" strokeWidth={2.5} />
          </div>
        </div>
        <div>
          <div className="text-[13px] font-semibold text-zinc-100 tracking-tight leading-none">
            Drama Studio
          </div>
          <div className="text-[10px] text-zinc-500 font-medium mt-0.5">Pro</div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-2 py-3 space-y-5">
        {/* ── Primary ─────────────────────────────── */}
        <nav className="space-y-0.5">
          <NavItem to="/" icon={<LayoutDashboard className="h-4 w-4" />} end>
            Dashboard
          </NavItem>
          <NavItem to="/generate" icon={<Sparkles className="h-4 w-4" />} accent>
            Generate
          </NavItem>
          <NavItem to="/studio" icon={<Wand2 className="h-4 w-4" />}>
            UGC Studio
          </NavItem>
          <NavItem to="/avatars" icon={<UsersRound className="h-4 w-4" />}>
            Avatars
          </NavItem>
          <NavItem to="/content-library" icon={<Flame className="h-4 w-4" />}>
            Swipe File
          </NavItem>
          <NavItem to="/compose" icon={<Cpu className="h-4 w-4" />} shortcut="⌘M">
            Composer
          </NavItem>
        </nav>

        {/* ── Content ─────────────────────────────── */}
        <div>
          <SectionLabel>Content</SectionLabel>
          <nav className="mt-1 space-y-0.5">
            <NavItem to="/episodes" icon={<Film className="h-4 w-4" />}>
              Episodes
            </NavItem>
            <NavItem to="/series" icon={<Layers className="h-4 w-4" />}>
              Series
            </NavItem>
            <NavItem to="/characters" icon={<Users className="h-4 w-4" />}>
              Characters
            </NavItem>
            <NavItem to="/library" icon={<ImageIcon className="h-4 w-4" />}>
              Media Library
            </NavItem>
          </nav>
        </div>

        {/* ── Marketing ───────────────────────────── */}
        <div>
          <SectionLabel>Marketing</SectionLabel>
          <nav className="mt-1 space-y-0.5">
            <NavItem to="/clients" icon={<Building2 className="h-4 w-4" />}>
              Clients
            </NavItem>
            <NavItem to="/ad-creatives" icon={<Video className="h-4 w-4" />}>
              Ad Creatives
            </NavItem>
            <NavItem to="/hooks" icon={<Zap className="h-4 w-4" />}>
              Hooks
            </NavItem>
            <NavItem to="/performance" icon={<BarChart3 className="h-4 w-4" />}>
              Performance
            </NavItem>
          </nav>
        </div>

        {/* ── Tools ───────────────────────────────── */}
        <div>
          <SectionLabel>Tools</SectionLabel>
          <nav className="mt-1 space-y-0.5">
            <NavItem to="/editor" icon={<Scissors className="h-4 w-4" />}>
              Video Editor
            </NavItem>
            <NavItem to="/export" icon={<Download className="h-4 w-4" />}>
              Export
            </NavItem>
            <NavItem to="/dubbing" icon={<Languages className="h-4 w-4" />}>
              Dubbing
            </NavItem>
            <NavItem to="/pipeline" icon={<GitBranch className="h-4 w-4" />}>
              Pipeline Builder
            </NavItem>
          </nav>
        </div>

        {/* ── Workspace ───────────────────────────── */}
        <div>
          <SectionLabel>Workspace</SectionLabel>
          <nav className="mt-1 space-y-0.5">
            <NavItem
              to="/workflows"
              icon={<Bookmark className="h-4 w-4" />}
              badge={myWorkflows.length || undefined}
            >
              Workflows
            </NavItem>
            <NavItem to="/brand" icon={<Palette className="h-4 w-4" />}>
              Brand Kit
            </NavItem>
            <NavItem to="/analytics" icon={<Activity className="h-4 w-4" />}>
              Analytics
            </NavItem>
          </nav>
        </div>

        {/* ── Recent Workflows ────────────────────── */}
        {myWorkflows.length > 0 && (
          <div>
            <button
              onClick={() => setWfOpen(!wfOpen)}
              className="w-full flex items-center gap-1 px-2 py-0.5 text-[10px] uppercase tracking-wider text-zinc-600 hover:text-zinc-400 transition font-semibold"
            >
              <ChevronRight
                className={`h-3 w-3 transition-transform ${wfOpen ? "rotate-90" : ""}`}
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
                      `flex items-center gap-2 px-2 py-1 rounded-md text-[12px] transition truncate ${
                        isActive
                          ? "bg-white/[0.05] text-zinc-100"
                          : "text-zinc-500 hover:text-zinc-200 hover:bg-white/[0.03]"
                      }`
                    }
                    title={wf.name}
                  >
                    <Bookmark className="h-3 w-3 shrink-0 text-zinc-600" />
                    <span className="truncate">{wf.name}</span>
                  </NavLink>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Bottom ────────────────────────────────── */}
      <UserFooter />
    </aside>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <span className="px-2 text-[10px] uppercase tracking-wider text-zinc-600 font-semibold select-none">
      {children}
    </span>
  );
}

function UserFooter() {
  const { user, logout } = useAuth();
  return (
    <div className="px-2 pb-3 space-y-1 border-t border-white/[0.06] pt-3">
      <NavItem to="/settings" icon={<Settings className="h-4 w-4" />}>
        Settings
      </NavItem>
      {user && (
        <div className="flex items-center gap-2 px-2 py-1.5">
          <div className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#667eea] to-[#764ba2] text-[9px] font-bold text-white uppercase">
            {user.email[0]}
          </div>
          <span className="flex-1 truncate text-[11px] text-zinc-500" title={user.email}>
            {user.email}
          </span>
          <button
            onClick={logout}
            className="text-zinc-600 hover:text-red-400 transition"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}

function NavItem({
  to,
  icon,
  children,
  end,
  accent,
  badge,
  shortcut,
}: {
  to: string;
  icon: React.ReactNode;
  children: React.ReactNode;
  end?: boolean;
  accent?: boolean;
  badge?: number;
  shortcut?: string;
}) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `flex items-center gap-2.5 px-2 py-1.5 rounded-md text-[13px] font-medium transition group ${
          isActive
            ? "bg-white/[0.06] text-zinc-100"
            : "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.03]"
        }`
      }
    >
      <span className={accent || shortcut ? "text-violet-400" : ""}>{icon}</span>
      <span className="flex-1">{children}</span>
      {accent && <kbd className="kbd text-[9px]">⌘N</kbd>}
      {shortcut && <kbd className="kbd text-[9px]">{shortcut}</kbd>}
      {badge !== undefined && (
        <span className="text-[10px] font-medium tabular-nums text-zinc-500 group-hover:text-zinc-300">
          {badge}
        </span>
      )}
    </NavLink>
  );
}

/** ⌘K command palette — real cmdk lib, Linear-style. */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import {
  Search,
  Sparkles,
  Film,
  Users,
  Settings,
  LayoutDashboard,
  Clapperboard,
  Megaphone,
  Castle,
  Gamepad2,
  ShoppingBag,
  User,
  Bookmark,
  Wand2,
  Palette,
  BookOpen,
  Cpu,
  ArrowRight,
} from "lucide-react";
import { workflows as wfApi, type Workflow } from "@/lib/api";

export function CommandPalette() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [userWorkflows, setUserWorkflows] = useState<Workflow[]>([]);

  useEffect(() => {
    function handler(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    }
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  useEffect(() => {
    if (open) {
      wfApi.list().then(setUserWorkflows).catch(() => {});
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
      <div className="absolute inset-0 bg-black/70 backdrop-blur-md" />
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
          <div className="flex items-center gap-2 px-4 border-b border-white/[0.06]">
            <Search className="h-4 w-4 text-zinc-500 shrink-0" />
            <Command.Input
              autoFocus
              value={value}
              onValueChange={setValue}
              placeholder="Search or jump to..."
              className="flex-1 h-12 bg-transparent text-sm placeholder-zinc-600 focus:outline-none text-zinc-100"
            />
            <kbd className="kbd">ESC</kbd>
          </div>

          <Command.List className="max-h-[420px] overflow-y-auto p-2">
            <Command.Empty className="px-3 py-12 text-center">
              <div className="text-sm text-zinc-500">No results for</div>
              <div className="mt-1 text-zinc-300 font-medium">"{value}"</div>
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
                icon={<Film className="h-3.5 w-3.5" />}
                onSelect={() => go("/episodes")}
                shortcut="G E"
              >
                All Episodes
              </Item>
              <Item
                icon={<Users className="h-3.5 w-3.5" />}
                onSelect={() => go("/characters")}
                shortcut="G C"
              >
                Cast Library
              </Item>
              <Item
                icon={<Bookmark className="h-3.5 w-3.5" />}
                onSelect={() => go("/workflows")}
                shortcut="G W"
              >
                My Workflows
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
                icon={<Settings className="h-3.5 w-3.5" />}
                onSelect={() => go("/settings")}
              >
                Settings
              </Item>
            </Command.Group>

            <Command.Group
              heading="Generate"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-zinc-600 [&_[cmdk-group-heading]]:font-semibold mt-2"
            >
              <Item
                icon={<Sparkles className="h-3.5 w-3.5 text-violet-400" />}
                onSelect={() => go("/generate")}
                shortcut="⌘ N"
              >
                New generation
              </Item>
              <Item
                icon={<Cpu className="h-3.5 w-3.5 text-violet-400" />}
                onSelect={() => go("/compose")}
                shortcut="⌘ M"
                hint="Variant board"
              >
                Open Composer
              </Item>
              <Item
                icon={<Clapperboard className="h-3.5 w-3.5" />}
                hint="Entertainment"
                onSelect={() => go("/generate?mode=drama")}
              >
                AI Drama
              </Item>
              <Item
                icon={<Castle className="h-3.5 w-3.5" />}
                hint="Entertainment"
                onSelect={() => go("/generate?mode=brand_history")}
              >
                Brand History
              </Item>
              <Item
                icon={<Gamepad2 className="h-3.5 w-3.5" />}
                hint="Entertainment"
                onSelect={() => go("/generate?mode=gta5")}
              >
                GTA V Style
              </Item>
              <Item
                icon={<User className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/generate?mode=ugc")}
              >
                UGC Yapper
              </Item>
              <Item
                icon={<ShoppingBag className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/generate?mode=product")}
              >
                Product Demo
              </Item>
              <Item
                icon={<Megaphone className="h-3.5 w-3.5" />}
                hint="Marketing"
                onSelect={() => go("/generate?mode=ad")}
              >
                Ad Creative
              </Item>
              <Item
                icon={<Wand2 className="h-3.5 w-3.5" />}
                hint="Tools"
                onSelect={() => go("/generate?mode=trending")}
              >
                Trending Effect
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
                    icon={<Bookmark className="h-3.5 w-3.5 text-violet-400" />}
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
          <div className="flex items-center justify-between px-4 py-2 border-t border-white/[0.06] text-[11px] text-zinc-600">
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
      className="flex items-center gap-3 px-2 py-2 rounded-lg cursor-pointer text-[13px] text-zinc-200 data-[selected=true]:bg-white/[0.06] data-[selected=true]:text-white transition group"
    >
      <span className="text-zinc-400 group-data-[selected=true]:text-violet-300">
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

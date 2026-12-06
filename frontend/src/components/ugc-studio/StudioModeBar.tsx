import { useEffect, useState } from "react";
import {
  Bot,
  Boxes,
  Check,
  Eye,
  Image as ImageIcon,
  Map,
  MessageSquare,
  Save,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, toast } from "@/components/ui";
import { settings as settingsApi, type AutonomyMode } from "@/lib/api";

export type StudioMode = "ask" | "plan" | "build" | "spy";

const AUTONOMY_BADGE: Record<AutonomyMode, { label: string; className: string }> = {
  manual: { label: "Manual", className: "bg-zinc-100 text-zinc-700 ring-zinc-200" },
  hitl: { label: "Guided", className: "bg-amber-50 text-amber-800 ring-amber-200" },
  autonomous: { label: "Autopilot", className: "bg-emerald-50 text-emerald-800 ring-emerald-200" },
};

const AUTONOMY_OPTIONS: AutonomyMode[] = ["manual", "hitl", "autonomous"];

const PRIMARY_MODES: { id: StudioMode; icon: LucideIcon; label: string }[] = [
  { id: "build", icon: Zap, label: "Build" },
];

const ADVANCED_MODES: { id: StudioMode; icon: LucideIcon; label: string }[] = [
  { id: "ask", icon: MessageSquare, label: "Ask" },
  { id: "plan", icon: Map, label: "Plan" },
  { id: "spy", icon: Eye, label: "Spy" },
];

export function StudioModeBar({
  mode,
  onModeChange,
  batchCount,
  onBatchOpen,
  onMediaOpen,
  agentOn,
  onAgentToggle,
  autonomyMode = null,
  onAutonomyChange,
  clientId,
  clientOverride,
}: {
  mode: StudioMode;
  onModeChange: (m: StudioMode) => void;
  batchCount: number;
  onBatchOpen: () => void;
  onMediaOpen: () => void;
  agentOn: boolean;
  onAgentToggle: () => void;
  /** null while loading from Settings — avoids flashing "Guided" */
  autonomyMode?: AutonomyMode | null;
  onAutonomyChange?: (mode: AutonomyMode) => void;
  /** When set, autonomy saves to this brand workspace too (avoids client override reverting to Guided). */
  clientId?: number;
  clientOverride?: AutonomyMode | null;
}) {
  const [autonomyBusy, setAutonomyBusy] = useState(false);
  const [autonomySaved, setAutonomySaved] = useState(false);
  const [autonomyDraft, setAutonomyDraft] = useState<AutonomyMode | null>(autonomyMode);
  const [showAdvanced, setShowAdvanced] = useState(
    () => mode === "ask" || mode === "plan" || mode === "spy",
  );

  const visibleModes = showAdvanced
    ? [...PRIMARY_MODES, ...ADVANCED_MODES]
    : PRIMARY_MODES;

  const effectiveAutonomy = autonomyDraft ?? autonomyMode;

  async function persistAutonomy(mode?: AutonomyMode) {
    const next = mode ?? effectiveAutonomy;
    if (!next || autonomyBusy) return;
    setAutonomyBusy(true);
    try {
      const res = await settingsApi.update({ autonomy_mode: next }, clientId);
      const stored = (res.settings?.autonomy_mode || next) as AutonomyMode;
      if (stored === "manual" || stored === "hitl" || stored === "autonomous") {
        onAutonomyChange?.(stored);
        setAutonomyDraft(stored);
      } else {
        onAutonomyChange?.(next);
      }
      setAutonomySaved(true);
      toast({ title: "Autonomy saved", tone: "emerald" });
      setTimeout(() => setAutonomySaved(false), 2000);
    } catch (err) {
      toast({
        title: "Could not save autonomy",
        description: err instanceof Error ? err.message : "",
        tone: "rose",
      });
    } finally {
      setAutonomyBusy(false);
    }
  }

  useEffect(() => {
    if (autonomyMode) setAutonomyDraft(autonomyMode);
  }, [autonomyMode]);

  return (
    <header className="shrink-0 flex items-center gap-2 px-4 py-2.5 border-b border-zinc-200 bg-white">
      <div className="flex items-center gap-1">
        <div className="flex items-center gap-0.5 p-0.5 rounded-lg bg-zinc-100 ring-1 ring-zinc-200">
          {visibleModes.map(({ id, icon: Icon, label }) => (
            <button
              key={id}
              type="button"
              onClick={() => onModeChange(id)}
              className={cn(
                "flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[11px] font-medium transition",
                mode === id
                  ? "bg-white text-zinc-900 shadow-sm ring-1 ring-zinc-200"
                  : "text-zinc-600 hover:text-zinc-900",
              )}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
        {!showAdvanced && (
          <button
            type="button"
            onClick={() => setShowAdvanced(true)}
            className="px-2 py-1.5 rounded-md text-[10px] font-medium text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 transition"
          >
            Advanced
          </button>
        )}
      </div>

      <div className="flex-1" />

      {clientOverride && clientOverride !== effectiveAutonomy && (
        <span
          className="hidden lg:inline text-[10px] text-amber-700 max-w-[140px] truncate"
          title={`Brand workspace was set to ${AUTONOMY_BADGE[clientOverride].label}; saving updates both global and brand.`}
        >
          Brand: {AUTONOMY_BADGE[clientOverride].label}
        </span>
      )}
      {effectiveAutonomy && (
        <div className="hidden sm:flex items-center gap-1">
          <select
            value={effectiveAutonomy}
            disabled={autonomyBusy}
            onChange={(e) => {
              const next = e.target.value as AutonomyMode;
              setAutonomyDraft(next);
              onAutonomyChange?.(next);
              void persistAutonomy(next);
            }}
            className={cn(
              "rounded-md px-2 py-1 text-[10px] font-semibold uppercase tracking-wide ring-1 border-0 cursor-pointer",
              AUTONOMY_BADGE[effectiveAutonomy].className,
            )}
            title="Production autonomy — click Save to persist"
          >
            {AUTONOMY_OPTIONS.map((id) => (
              <option key={id} value={id}>
                {AUTONOMY_BADGE[id].label}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={autonomyBusy}
            onClick={() => void persistAutonomy()}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-medium text-zinc-600 ring-1 ring-zinc-200 hover:bg-zinc-50 disabled:opacity-50"
            title="Save production autonomy"
          >
            {autonomySaved ? (
              <Check className="h-3 w-3 text-emerald-600" />
            ) : (
              <Save className="h-3 w-3" />
            )}
            Save
          </button>
        </div>
      )}

      <button
        type="button"
        onClick={onMediaOpen}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-[11px] text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 transition"
      >
        <ImageIcon className="h-3.5 w-3.5" />
        Media
      </button>

      <button
        type="button"
        onClick={onAgentToggle}
        className={cn(
          "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-[11px] font-medium transition ring-1",
          agentOn
            ? "bg-[#1e40af]/10 text-[#1e40af] ring-[#1e40af]/25"
            : "text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 ring-transparent",
        )}
      >
        <Bot className="h-3.5 w-3.5" />
        Agent
      </button>

      <Button
        variant="secondary"
        size="sm"
        onClick={onBatchOpen}
        disabled={batchCount === 0}
      >
        <Boxes className="h-3 w-3 mr-1" />
        Batch ({batchCount})
      </Button>
    </header>
  );
}

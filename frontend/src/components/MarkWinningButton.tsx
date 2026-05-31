/** Mark content as a winning ad — badge + action button. */
import { useEffect, useState } from "react";
import { Crown, Loader2 } from "lucide-react";
import { winningAds, type ConceptViralityScore, type EpisodeViralityScore } from "@/lib/api";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

export type MarkWinningButtonProps = {
  sourceType: "episode" | "creative" | "manual";
  sourceId?: number;
  episodeId?: number;
  creativeId?: number;
  title?: string;
  hook?: string;
  script?: string;
  angle?: string;
  format?: string;
  clientId?: number;
  creativeScore?: ConceptViralityScore | EpisodeViralityScore | Record<string, unknown>;
  performance?: Record<string, unknown>;
  config?: Record<string, unknown>;
  size?: "sm" | "xs";
  onMarked?: (winningAdId: number) => void;
  onSpinRequest?: (winningAdId: number) => void;
};

export function MarkWinningButton({
  sourceType,
  sourceId,
  episodeId,
  creativeId,
  title,
  hook,
  script,
  angle,
  format,
  clientId,
  creativeScore,
  performance,
  config,
  size = "sm",
  onMarked,
  onSpinRequest,
}: MarkWinningButtonProps) {
  const [busy, setBusy] = useState(false);
  const [winningId, setWinningId] = useState<number | null>(null);

  const lookupId = sourceId ?? episodeId ?? creativeId;

  useEffect(() => {
    if (!lookupId || sourceType === "manual") return;
    winningAds
      .list(clientId)
      .then((rows) => {
        const hit = rows.find(
          (r) => r.source_type === sourceType && r.source_id === lookupId,
        );
        if (hit) setWinningId(hit.id);
      })
      .catch(() => {});
  }, [sourceType, lookupId, clientId]);

  async function handleMark() {
    if (winningId) {
      onSpinRequest?.(winningId);
      return;
    }
    setBusy(true);
    try {
      const row = await winningAds.mark({
        source_type: sourceType,
        source_id: lookupId,
        episode_id: episodeId,
        creative_id: creativeId,
        title,
        hook_text: hook,
        script_text: script,
        angle,
        format,
        client_id: clientId,
        creative_score: creativeScore,
        performance,
        config,
      });
      setWinningId(row.id);
      onMarked?.(row.id);
      toast({ title: "Saved as winning ad", tone: "emerald" });
    } catch (e) {
      toast({
        title: "Could not mark winning",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  if (winningId) {
    return (
      <button
        type="button"
        onClick={() => onSpinRequest?.(winningId)}
        className={cn(
          "inline-flex items-center gap-1 rounded-md font-semibold text-amber-300",
          "bg-amber-500/15 ring-1 ring-amber-500/25 hover:bg-amber-500/20 transition",
          size === "xs" ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-1 text-[11px]",
        )}
        title="Winning ad — click to spin variants"
      >
        <Crown className={size === "xs" ? "h-3 w-3" : "h-3.5 w-3.5"} />
        Winner
      </button>
    );
  }

  return (
    <Button
      variant="ghost"
      size={size === "xs" ? "sm" : "sm"}
      loading={busy}
      icon={!busy ? <Crown className="h-3 w-3" /> : <Loader2 className="h-3 w-3 animate-spin" />}
      onClick={handleMark}
      className={size === "xs" ? "text-[10px] h-7 px-2" : undefined}
    >
      Mark winning
    </Button>
  );
}

export function WinningBadge() {
  return (
    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/25">
      <Crown className="h-3 w-3" />
      Winner
    </span>
  );
}

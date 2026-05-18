/** Virality pre-score panel for EpisodeDetail.
 *
 * LLM scores: hook strength, visual quality, trend match, brand voice (0-100).
 * Composite is weighted: hook 40%, visual 25%, trend 20%, brand 15%.
 */
import { useEffect, useState } from "react";
import { TrendingUp, Loader2, Sparkles, AlertCircle } from "lucide-react";
import { virality, type ViralityScore } from "@/lib/api";
import { Button, Card, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { NumberTicker, BorderBeam } from "@/components/magic";

interface Props {
  episodeId: number;
  initial?: ViralityScore | null;
}

export function ViralityPanel({ episodeId, initial }: Props) {
  const [score, setScore] = useState<ViralityScore | null>(initial ?? null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!initial) {
      // Try to fetch existing score
      virality
        .get(episodeId)
        .then(setScore)
        .catch(() => {});
    }
  }, [episodeId, initial]);

  async function compute() {
    setBusy(true);
    try {
      const s = await virality.score(episodeId);
      setScore(s);
      toast({
        title: `Virality: ${s.composite}/100`,
        description: tone(s.composite).label,
        tone: tone(s.composite).pillTone,
      });
    } catch (e) {
      toast({
        title: "Scoring failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  if (!score) {
    return (
      <Card className="p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-violet-500/10 ring-1 ring-violet-500/20">
              <TrendingUp className="h-3.5 w-3.5 text-violet-400" />
            </div>
            <div>
              <div className="text-[12.5px] font-semibold text-zinc-100">
                Virality pre-score
              </div>
              <div className="text-[11px] text-zinc-500">
                LLM analyzes hook, visuals, trend match, brand voice
              </div>
            </div>
          </div>
          <Button
            variant="primary"
            size="sm"
            loading={busy}
            icon={!busy && <Sparkles className="h-3 w-3" />}
            onClick={compute}
          >
            Score it
          </Button>
        </div>
      </Card>
    );
  }

  const t = tone(score.composite);

  return (
    <Card className="relative overflow-hidden p-5">
      {score.composite >= 80 && <BorderBeam duration={6} size={250} />}

      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-md bg-violet-500/10 ring-1 ring-violet-500/20">
            <TrendingUp className="h-3.5 w-3.5 text-violet-400" />
          </div>
          <div className="text-[12.5px] font-semibold text-zinc-100">
            Virality pre-score
          </div>
        </div>
        <button
          onClick={compute}
          disabled={busy}
          className="text-[10.5px] text-zinc-500 hover:text-zinc-200 transition flex items-center gap-1"
        >
          {busy ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            "Re-score"
          )}
        </button>
      </div>

      {/* Composite hero */}
      <div className="flex items-baseline gap-2 mb-1">
        <div
          className={cn(
            "text-5xl font-semibold tracking-tight tabular-nums",
            t.colorClass,
          )}
        >
          <NumberTicker value={score.composite} />
        </div>
        <div className="text-[14px] text-zinc-500 tnum">/ 100</div>
      </div>
      <div className={cn("text-[12.5px] font-medium mb-4", t.colorClass)}>
        {t.label}
      </div>

      {/* Breakdown bars */}
      <div className="space-y-2.5">
        <ScoreBar label="Hook strength" value={score.hook_strength} weight="40%" />
        <ScoreBar label="Visual quality" value={score.visual_quality} weight="25%" />
        <ScoreBar label="Trend match" value={score.trend_match} weight="20%" />
        <ScoreBar label="Brand voice" value={score.brand_voice} weight="15%" />
      </div>

      {/* Suggestion */}
      {score.suggestion && (
        <div className="mt-4 pt-3 border-t border-white/[0.04] flex items-start gap-2">
          <AlertCircle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
          <div className="text-[11.5px] text-zinc-300 leading-relaxed text-pretty">
            {score.suggestion}
          </div>
        </div>
      )}
    </Card>
  );
}

function ScoreBar({
  label,
  value,
  weight,
}: {
  label: string;
  value: number;
  weight: string;
}) {
  const t = tone(value);
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <span className="text-[11.5px] text-zinc-400">{label}</span>
        <div className="flex items-center gap-2">
          <span className="text-[10px] text-zinc-600 tnum">{weight}</span>
          <span
            className={cn("text-[11.5px] font-semibold tnum", t.colorClass)}
          >
            {value}
          </span>
        </div>
      </div>
      <div className="h-1 bg-white/[0.04] rounded-full overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all", t.bgClass)}
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </div>
    </div>
  );
}

function tone(score: number): {
  label: string;
  colorClass: string;
  bgClass: string;
  pillTone: "emerald" | "violet" | "amber" | "rose";
} {
  if (score >= 80)
    return {
      label: "Strong — ship it",
      colorClass: "text-emerald-400",
      bgClass: "bg-gradient-to-r from-emerald-500 to-emerald-400",
      pillTone: "emerald",
    };
  if (score >= 65)
    return {
      label: "Solid — minor polish",
      colorClass: "text-violet-400",
      bgClass: "bg-gradient-to-r from-violet-500 to-violet-400",
      pillTone: "violet",
    };
  if (score >= 50)
    return {
      label: "Mid — rework hook",
      colorClass: "text-amber-400",
      bgClass: "bg-gradient-to-r from-amber-500 to-amber-400",
      pillTone: "amber",
    };
  return {
    label: "Weak — rewrite recommended",
    colorClass: "text-rose-400",
    bgClass: "bg-gradient-to-r from-rose-500 to-rose-400",
    pillTone: "rose",
  };
}

/** Pre-flight creative score — virality / conversion likelihood. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Gauge, Loader2, Sparkles, Crown } from "lucide-react";
import { ugcStudio, winningAds, type ConceptViralityScore, type WinningAd } from "@/lib/api";
import { Button, Card, toast } from "@/components/ui";
import { SpinVariantsModal } from "@/components/SpinVariantsModal";
import { cn } from "@/lib/cn";

export type CreativeScorePanelProps = {
  hook: string;
  script?: string;
  angle?: string;
  style?: string;
  niche?: string;
  compact?: boolean;
  episodeId?: number;
  creativeId?: number;
  clientId?: number;
  onScored?: (score: ConceptViralityScore) => void;
};

export function CreativeScorePanel({
  hook,
  script,
  angle,
  style,
  niche,
  compact,
  episodeId,
  creativeId,
  clientId,
  onScored,
}: CreativeScorePanelProps) {
  const navigate = useNavigate();
  const [score, setScore] = useState<ConceptViralityScore | null>(null);
  const [busy, setBusy] = useState(false);
  const [savingWin, setSavingWin] = useState(false);
  const [spinWinning, setSpinWinning] = useState<WinningAd | null>(null);

  async function runScore() {
    if (!hook.trim() && !(script || "").trim()) {
      toast({ title: "Add a hook or script to score", tone: "amber" });
      return;
    }
    setBusy(true);
    try {
      const s = await ugcStudio.score({
        hook: hook.trim(),
        script: script?.trim(),
        angle: angle?.trim(),
        style: style || "ugc_talking_head",
        niche: niche?.trim(),
      });
      setScore(s);
      onScored?.(s);
      toast({
        title: `Creative score: ${s.total_score}/100`,
        description: s.verdict.replace("_", " "),
        tone: s.total_score >= 75 ? "emerald" : "amber",
      });
    } catch (e) {
      toast({
        title: "Scoring failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function saveAsWinningAndSpin() {
    if (!score || score.total_score < 75) return;
    setSavingWin(true);
    try {
      const row = await winningAds.mark({
        episode_id: episodeId,
        creative_id: creativeId,
        hook_text: hook.trim(),
        script_text: script?.trim(),
        angle: angle?.trim(),
        format: style,
        creative_score: score,
        mark_reason: "creative_score",
        winning_score: score.total_score,
        client_id: clientId,
      });
      toast({ title: "Saved as winning ad", tone: "emerald" });
      setSpinWinning(row);
    } catch (e) {
      toast({
        title: "Could not save winning ad",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setSavingWin(false);
    }
  }

  if (compact && !score) {
    return (
      <Button
        variant="ghost"
        size="sm"
        loading={busy}
        icon={!busy ? <Sparkles className="h-3 w-3" /> : undefined}
        onClick={runScore}
      >
        Score
      </Button>
    );
  }

  return (
    <Card className={cn("p-4 space-y-3", compact && "p-3")}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Gauge className="h-4 w-4 text-emerald-400" />
          <div>
            <div className="text-[12px] font-semibold text-zinc-900">Creative score</div>
            <div className="text-[10px] text-zinc-500">Virality & conversion pre-flight</div>
          </div>
        </div>
        <Button
          variant="primary"
          size="sm"
          loading={busy}
          icon={!busy ? <Sparkles className="h-3 w-3" /> : <Loader2 className="h-3 w-3 animate-spin" />}
          onClick={runScore}
        >
          Score
        </Button>
      </div>
      {score && (
        <div className="space-y-2">
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-400">{score.total_score}</span>
            <span className="text-xs text-zinc-500 uppercase">{score.verdict.replace("_", " ")}</span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-[10px]">
            <ScoreBar label="Hook" value={score.hook_score} />
            <ScoreBar label="Trend" value={score.trend_score} />
            <ScoreBar label="Retention" value={score.retention_score} />
            <ScoreBar label="Brand" value={score.brand_score} />
          </div>
          {score.top_strength && (
            <p className="text-[11px] text-zinc-400">{score.top_strength}</p>
          )}
          {score.suggestions?.length > 0 && (
            <ul className="text-[10px] text-zinc-500 list-disc pl-4 space-y-0.5">
              {score.suggestions.slice(0, 3).map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          )}
          {score.total_score >= 75 && (
            <div className="flex flex-wrap gap-2 pt-1">
              <Button
                variant="primary"
                size="sm"
                loading={savingWin}
                icon={<Crown className="h-3 w-3" />}
                onClick={saveAsWinningAndSpin}
              >
                Save as winning & spin variants
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => navigate("/winning-ads")}
              >
                View library
              </Button>
            </div>
          )}
        </div>
      )}
      <SpinVariantsModal
        winning={spinWinning}
        open={!!spinWinning}
        onClose={() => setSpinWinning(null)}
        onComplete={() => navigate("/winning-ads")}
      />
    </Card>
  );
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="flex justify-between text-zinc-500 mb-0.5">
        <span>{label}</span>
        <span className="text-zinc-700">{value}</span>
      </div>
      <div className="h-1 rounded-full bg-zinc-100 overflow-hidden">
        <div
          className="h-full rounded-full bg-gradient-to-r from-violet-500 to-emerald-500"
          style={{ width: `${Math.min(100, value)}%` }}
        />
      </div>
    </div>
  );
}

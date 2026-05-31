/** Virality pre-score panel for EpisodeDetail.
 *
 * Auto-schedules prescore when episode is done and no score exists.
 * LLM scores: hook strength, visual quality, trend match, brand voice (0-100).
 */
import { useEffect, useRef, useState } from "react";
import {
  TrendingUp,
  Loader2,
  Sparkles,
  AlertCircle,
  ThumbsUp,
  ThumbsDown,
} from "lucide-react";
import { virality, episodeFeedback, type EpisodeViralityScore } from "@/lib/api";
import { Button, Card, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { NumberTicker } from "@/components/magic";

interface Props {
  episodeId: number;
  initial?: EpisodeViralityScore | null;
  episodeStatus?: string;
}

function isViralityScore(v: unknown): v is EpisodeViralityScore {
  return (
    typeof v === "object" &&
    v !== null &&
    "composite" in v &&
    typeof (v as EpisodeViralityScore).composite === "number"
  );
}

export function ViralityPanel({ episodeId, initial, episodeStatus }: Props) {
  const [score, setScore] = useState<EpisodeViralityScore | null>(initial ?? null);
  const [busy, setBusy] = useState(false);
  const [autoBusy, setAutoBusy] = useState(false);
  const [feedbackSent, setFeedbackSent] = useState(false);
  const [comment, setComment] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (initial) {
      setScore(initial);
      return;
    }
    virality
      .get(episodeId)
      .then((s) => {
        if (s) setScore(s);
      })
      .catch(() => {});
  }, [episodeId, initial]);

  useEffect(() => {
    if (score || episodeStatus !== "done") return;

    let cancelled = false;

    async function refresh() {
      try {
        const existing = await virality.get(episodeId);
        if (cancelled) return;
        if (existing) {
          setScore(existing);
          setAutoBusy(false);
          return;
        }
        const res = await virality.ensure(episodeId);
        if (cancelled) return;
        if (isViralityScore(res)) {
          setScore(res);
          setAutoBusy(false);
          return;
        }
        if (res.status === "running" || res.status === "scheduled") {
          setAutoBusy(true);
        }
      } catch {
        if (!cancelled) setAutoBusy(false);
      }
    }

    refresh();
    pollRef.current = setInterval(refresh, 4500);
    return () => {
      cancelled = true;
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [episodeId, episodeStatus, score]);

  async function compute() {
    setBusy(true);
    try {
      const s = await virality.score(episodeId);
      setScore(s);
      setAutoBusy(false);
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

  async function sendFeedback(rating: -1 | 1) {
    try {
      await episodeFeedback.submit(episodeId, {
        rating,
        comment: comment.trim() || undefined,
      });
      setFeedbackSent(true);
      toast({
        title: rating > 0 ? "Thanks — noted for future builds" : "Got it — we'll avoid that pattern",
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: "Could not save feedback",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  if (!score) {
    return (
      <Card className="p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-zinc-100 ring-1 ring-zinc-200">
              <TrendingUp className="h-3.5 w-3.5 text-[#1e40af]" />
            </div>
            <div>
              <div className="text-[12.5px] font-semibold text-zinc-900">
                Virality quality score
              </div>
              <div className="text-[11px] text-zinc-500">
                {autoBusy
                  ? "Scoring in background…"
                  : episodeStatus === "done"
                    ? "Post-render script analysis (hook, retention, trend, brand)"
                    : "LLM analyzes hook, retention, trend match, brand voice"}
              </div>
            </div>
          </div>
          <Button
            variant="primary"
            size="sm"
            loading={busy || autoBusy}
            icon={!busy && !autoBusy && <Sparkles className="h-3 w-3" />}
            onClick={compute}
            disabled={autoBusy && !busy}
          >
            {autoBusy ? "Scoring…" : "Score it"}
          </Button>
        </div>
      </Card>
    );
  }

  const t = tone(score.composite);

  return (
    <Card className="relative overflow-hidden p-5">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-md bg-zinc-100 ring-1 ring-zinc-200">
            <TrendingUp className="h-3.5 w-3.5 text-[#1e40af]" />
          </div>
          <div className="text-[12.5px] font-semibold text-zinc-900">
            Virality quality score
          </div>
        </div>
        <button
          onClick={compute}
          disabled={busy}
          className="text-[10.5px] text-zinc-500 hover:text-zinc-800 transition flex items-center gap-1"
        >
          {busy ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            "Re-score"
          )}
        </button>
      </div>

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

      <div className="space-y-2.5">
        <ScoreBar label="Hook strength" value={score.hook_strength} weight="35%" />
        <ScoreBar label="Retention" value={score.retention_score ?? score.visual_quality} weight="25%" />
        <ScoreBar label="Visual quality" value={score.visual_quality} weight="15%" />
        <ScoreBar label="Trend match" value={score.trend_match} weight="15%" />
        <ScoreBar label="Brand voice" value={score.brand_voice} weight="10%" />
      </div>

      {score.suggestion && (
        <div className="mt-4 pt-3 border-t border-white/[0.04] flex items-start gap-2">
          <AlertCircle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
          <div className="text-[11.5px] text-zinc-700 leading-relaxed text-pretty">
            {score.suggestion}
          </div>
        </div>
      )}

      {episodeStatus === "done" && (
        <div className="mt-4 pt-3 border-t border-zinc-100">
          <div className="text-[11px] font-medium text-zinc-500 mb-2">
            Was this output helpful?
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={feedbackSent}
              onClick={() => sendFeedback(1)}
              className={cn(
                "p-2 rounded-lg border transition",
                feedbackSent
                  ? "opacity-50 cursor-not-allowed border-zinc-100"
                  : "border-zinc-200 hover:border-emerald-300 hover:bg-emerald-50",
              )}
              title="Thumbs up"
            >
              <ThumbsUp className="h-4 w-4 text-zinc-600" />
            </button>
            <button
              type="button"
              disabled={feedbackSent}
              onClick={() => sendFeedback(-1)}
              className={cn(
                "p-2 rounded-lg border transition",
                feedbackSent
                  ? "opacity-50 cursor-not-allowed border-zinc-100"
                  : "border-zinc-200 hover:border-rose-300 hover:bg-rose-50",
              )}
              title="Thumbs down"
            >
              <ThumbsDown className="h-4 w-4 text-zinc-600" />
            </button>
            <input
              type="text"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              disabled={feedbackSent}
              placeholder="Optional note for the operator…"
              className="flex-1 text-[11px] px-2 py-1.5 rounded-md border border-zinc-200 bg-white"
            />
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
      <div className="h-1 bg-zinc-100 rounded-full overflow-hidden">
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
      colorClass: "text-[#1e40af]",
      bgClass: "bg-gradient-to-r from-zinc-800 to-zinc-600",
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

/** Virality score panel for EpisodeDetail.

 *

 * Loads cached score from GET on mount. Auto-schedules prescore only when none exists.

 * Post-render: Gemini watches final MP4; Higgsfield sustain metrics when available.

 */

import { useEffect, useRef, useState } from "react";

import {

  TrendingUp,

  Loader2,

  Sparkles,

  AlertCircle,

  ThumbsUp,

  ThumbsDown,

  Eye,

  Film,

} from "lucide-react";

import {

  virality,

  episodeFeedback,

  type EpisodeViralityScore,

  type HiggsfieldViralityScore,

  type EpisodeViralityResponse,

} from "@/lib/api";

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



function unwrapViralityPayload(

  payload: EpisodeViralityScore | EpisodeViralityResponse | null | undefined,

): {

  score: EpisodeViralityScore | null;

  higgsfield: HiggsfieldViralityScore | null;

  qaStatus: EpisodeViralityResponse["qa_status"];

} {

  if (!payload) {

    return { score: null, higgsfield: null, qaStatus: null };

  }

  if (isViralityScore(payload)) {

    return { score: payload, higgsfield: null, qaStatus: null };

  }

  const wrapped = payload as EpisodeViralityResponse;

  return {

    score: (wrapped.virality_score as EpisodeViralityScore | null | undefined) ?? null,

    higgsfield: wrapped.higgsfield_score ?? null,

    qaStatus: wrapped.qa_status ?? null,

  };

}



function applyPayload(

  payload: EpisodeViralityScore | EpisodeViralityResponse | null | undefined,

  setters: {

    setScore: (s: EpisodeViralityScore | null) => void;

    setHiggsfieldScore: (h: HiggsfieldViralityScore | null) => void;

    setQaStatus: (q: EpisodeViralityResponse["qa_status"]) => void;

  },

): EpisodeViralityScore | null {

  const { score: s, higgsfield, qaStatus: qa } = unwrapViralityPayload(payload);

  if (s) setters.setScore(s);

  if (higgsfield) setters.setHiggsfieldScore(higgsfield);

  if (qa) setters.setQaStatus(qa);

  return s;

}



export function ViralityPanel({ episodeId, initial, episodeStatus }: Props) {

  const [score, setScore] = useState<EpisodeViralityScore | null>(initial ?? null);

  const [higgsfieldScore, setHiggsfieldScore] = useState<HiggsfieldViralityScore | null>(null);

  const [qaStatus, setQaStatus] = useState<EpisodeViralityResponse["qa_status"]>(null);

  const [loaded, setLoaded] = useState(false);

  const [busy, setBusy] = useState(false);

  const [autoBusy, setAutoBusy] = useState(false);

  const [feedbackSent, setFeedbackSent] = useState(false);

  const [comment, setComment] = useState("");

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);



  const setters = { setScore, setHiggsfieldScore, setQaStatus };



  // Authoritative load from virality GET (episode.config may be stale on refresh).

  useEffect(() => {

    let cancelled = false;

    setLoaded(false);



    virality

      .get(episodeId)

      .then((payload) => {

        if (cancelled) return;

        const s = applyPayload(payload, setters);

        if (!s && initial) setScore(initial);

      })

      .catch(() => {

        if (!cancelled && initial) setScore(initial);

      })

      .finally(() => {

        if (!cancelled) setLoaded(true);

      });



    return () => {

      cancelled = true;

    };

  }, [episodeId, initial]);



  // Bootstrap score only when none cached; poll GET while QA runs (never re-ensure).

  useEffect(() => {

    if (!loaded) return;



    const qaPending = qaStatus === "pending" || qaStatus === "running";

    const shouldBootstrap = !score && episodeStatus === "done";

    const shouldPoll = qaPending;



    if (!shouldBootstrap && !shouldPoll) {

      setAutoBusy(false);

      return;

    }



    let cancelled = false;



    async function refresh() {

      try {

        if (shouldBootstrap && !score) {

          setAutoBusy(true);

          const res = await virality.ensure(episodeId);

          if (cancelled) return;

          if (isViralityScore(res)) {

            setScore(res);

            setAutoBusy(false);

            return;

          }

          applyPayload(res as EpisodeViralityResponse, setters);

          const wrapped = unwrapViralityPayload(res as EpisodeViralityResponse);

          if (

            (res as { status?: string }).status === "running" ||

            (res as { status?: string }).status === "scheduled" ||

            wrapped.qaStatus === "running" ||

            wrapped.qaStatus === "pending"

          ) {

            setAutoBusy(true);

          } else {

            setAutoBusy(false);

          }

          return;

        }



        if (shouldPoll) {

          setAutoBusy(true);

          const payload = await virality.get(episodeId);

          if (cancelled) return;

          const s = applyPayload(payload, setters);

          if (s?.watched_video || s?.analysis_source === "video") {

            setAutoBusy(false);

          } else if (unwrapViralityPayload(payload).qaStatus === "done") {

            setAutoBusy(false);

          }

        }

      } catch {

        if (!cancelled) setAutoBusy(false);

      }

    }



    refresh();

    if (shouldPoll) {

      pollRef.current = setInterval(refresh, 4500);

    }

    return () => {

      cancelled = true;

      if (pollRef.current) clearInterval(pollRef.current);

    };

  }, [episodeId, episodeStatus, score, qaStatus, loaded]);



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

                  ? episodeStatus === "done"

                    ? "Analyzing final video…"

                    : "Scoring in background…"

                  : episodeStatus === "done"

                    ? "Post-render video analysis (hook, retention, visual, trend, brand)"

                    : "Pre-render script analysis (hook, retention, trend, brand)"}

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

  const isVideoScore = score.watched_video || score.analysis_source === "video";

  const prescore = score.script_prescore;

  const hfDelta = higgsfieldScore?.prescore_delta;



  return (

    <Card className="relative overflow-hidden p-5">

      <div className="flex items-center justify-between mb-4">

        <div className="flex items-center gap-2">

          <div className="p-1.5 rounded-md bg-zinc-100 ring-1 ring-zinc-200">

            <TrendingUp className="h-3.5 w-3.5 text-[#1e40af]" />

          </div>

          <div>

            <div className="text-[12.5px] font-semibold text-zinc-900">

              Virality quality score

            </div>

            {isVideoScore && (

              <div className="flex items-center gap-1 mt-0.5">

                <span className="inline-flex items-center gap-1 text-[10px] font-medium text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded ring-1 ring-emerald-200">

                  <Eye className="h-2.5 w-2.5" />

                  Watched video

                </span>

              </div>

            )}

            {(qaStatus === "running" || qaStatus === "pending") && !isVideoScore && (

              <div className="text-[10px] text-zinc-500 mt-0.5">Post-render QA in progress…</div>

            )}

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



      {prescore && typeof prescore.composite === "number" && (

        <div className="mb-4 px-3 py-2 rounded-lg bg-zinc-50 ring-1 ring-zinc-100 text-[11px] text-zinc-600">

          <span className="font-medium text-zinc-700">Script prescore:</span>{" "}

          {prescore.composite}/100

          {score.composite !== prescore.composite && (

            <span

              className={cn(

                "ml-1.5 font-semibold",

                score.composite > prescore.composite

                  ? "text-emerald-600"

                  : "text-amber-600",

              )}

            >

              ({score.composite > prescore.composite ? "+" : ""}

              {score.composite - prescore.composite} after render)

            </span>

          )}

        </div>

      )}



      {higgsfieldScore?.overall_score != null && (

        <div className="mb-4 px-3 py-2 rounded-lg bg-violet-50 ring-1 ring-violet-100">

          <div className="flex items-center gap-1.5 text-[11px] font-medium text-violet-800 mb-1">

            <Film className="h-3 w-3" />

            Higgsfield attention scan

          </div>

          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[10.5px] text-violet-700">

            <span>

              Overall{" "}

              <strong className="tnum">{Math.round(higgsfieldScore.overall_score)}</strong>

            </span>

            {typeof hfDelta === "number" && (

              <span>

                vs prescore{" "}

                <strong

                  className={cn(

                    "tnum",

                    hfDelta >= 0 ? "text-emerald-700" : "text-amber-700",

                  )}

                >

                  {hfDelta >= 0 ? "+" : ""}

                  {hfDelta.toFixed(1)}

                </strong>

              </span>

            )}

            {higgsfieldScore.sustain_score != null && (

              <span>

                Sustain{" "}

                <strong className="tnum">

                  {Math.round(Number(higgsfieldScore.sustain_score) * (higgsfieldScore.sustain_score <= 1 ? 100 : 1))}

                </strong>

              </span>

            )}

            {higgsfieldScore.peak_attention_sec != null && (

              <span>

                Peak @ <strong className="tnum">{higgsfieldScore.peak_attention_sec}s</strong>

              </span>

            )}

          </div>

        </div>

      )}



      <div className="space-y-2.5">

        {(score.dimensions?.length ? score.dimensions : [

          { key: "hook_strength", label: "Hook strength", score: score.hook_strength, evidence: "" },

          { key: "retention_score", label: "Retention", score: score.retention_score ?? 0, evidence: "" },

          { key: "visual_quality", label: "Visual quality", score: score.visual_quality, evidence: "" },

          { key: "trend_match", label: "Trend match", score: score.trend_match, evidence: "" },

          { key: "brand_voice", label: "Brand voice", score: score.brand_voice, evidence: "" },

        ]).map((dim) => (

          <ScoreBar

            key={dim.key}

            label={dim.label}

            value={dim.score}

            weight={dimensionWeight(dim.key)}

            evidence={dim.evidence}

          />

        ))}

      </div>



      {score.strengths && score.strengths.length > 0 && (

        <div className="mt-4 pt-3 border-t border-zinc-100">

          <div className="text-[11px] font-medium text-emerald-700 mb-2">Strengths</div>

          <ul className="space-y-1">

            {score.strengths.slice(0, 4).map((s, i) => (

              <li key={i} className="text-[11px] text-zinc-600 leading-relaxed flex gap-1.5">

                <span className="text-emerald-500 shrink-0">+</span>

                <span>{s}</span>

              </li>

            ))}

          </ul>

        </div>

      )}



      {score.flaws && score.flaws.length > 0 && (

        <div className="mt-4 pt-3 border-t border-zinc-100">

          <div className="text-[11px] font-medium text-zinc-700 mb-2">

            Flaws detected ({score.flaws.length})

          </div>

          <ul className="space-y-2.5">

            {score.flaws.map((flaw, i) => (

              <li

                key={i}

                className={cn(

                  "rounded-lg px-3 py-2 ring-1 text-[11px]",

                  flawSeverityStyle(flaw.severity),

                )}

              >

                <div className="flex items-center gap-2 mb-1">

                  <span className={cn("text-[9px] font-bold uppercase tracking-wide", flawSeverityBadge(flaw.severity))}>

                    {flaw.severity}

                  </span>

                  {flaw.segment && (

                    <span className="text-[9px] text-zinc-500">{flaw.segment}</span>

                  )}

                  <span className="font-semibold text-zinc-800">{flaw.title}</span>

                </div>

                {flaw.evidence && (

                  <p className="text-zinc-600 leading-relaxed mb-1">{flaw.evidence}</p>

                )}

                {flaw.fix && (

                  <p className="text-zinc-700 leading-relaxed">

                    <span className="font-medium">Fix:</span> {flaw.fix}

                  </p>

                )}

              </li>

            ))}

          </ul>

          {score.raw_composite != null && score.raw_composite !== score.composite && (

            <p className="mt-2 text-[10px] text-amber-700">

              Raw axis score {score.raw_composite}/100 capped to {score.composite}/100 due to critical flaws.

            </p>

          )}

        </div>

      )}



      {score.suggestion && score.flaws?.length ? (

        <div className="mt-4 pt-3 border-t border-zinc-100 flex items-start gap-2">

          <AlertCircle className="h-3.5 w-3.5 text-amber-500 shrink-0 mt-0.5" />

          <div>

            <div className="text-[10px] font-medium text-zinc-500 mb-0.5">Top priority fix</div>

            <div className="text-[11.5px] text-zinc-700 leading-relaxed text-pretty">

              {score.suggestion}

            </div>

          </div>

        </div>

      ) : score.suggestion ? (

        <div className="mt-4 pt-3 border-t border-zinc-100 flex items-start gap-2">

          <AlertCircle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />

          <div className="text-[11.5px] text-zinc-700 leading-relaxed text-pretty">

            {score.suggestion}

          </div>

        </div>

      ) : null}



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

  evidence,

}: {

  label: string;

  value: number;

  weight: string;

  evidence?: string;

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

      {evidence && (

        <p className="mt-1 text-[10px] text-zinc-500 leading-relaxed">{evidence}</p>

      )}

    </div>

  );

}



function dimensionWeight(key: string): string {

  const weights: Record<string, string> = {

    hook_strength: "35%",

    retention_score: "25%",

    visual_quality: "15%",

    trend_match: "15%",

    brand_voice: "10%",

  };

  return weights[key] ?? "";

}



function flawSeverityStyle(severity: string): string {

  if (severity === "critical") return "bg-rose-50 ring-rose-200";

  if (severity === "major") return "bg-amber-50 ring-amber-200";

  return "bg-zinc-50 ring-zinc-200";

}



function flawSeverityBadge(severity: string): string {

  if (severity === "critical") return "text-rose-700";

  if (severity === "major") return "text-amber-700";

  return "text-zinc-500";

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



import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiMediaUrl } from "@/lib/api";
import {
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  Film,
  Loader2,
  ScrollText,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { episodes, type ConceptViralityScore } from "@/lib/api";
import { EmptyState } from "@/components/ui";
import { AtlasBuildStepper } from "./AtlasBuildStepper";

function buildStatusFromLogs(logs: string[], building: boolean) {
  if (building) return "building" as const;
  const completeLine = logs.find((l) => /\[build\] Complete! Status:/i.test(l));
  if (completeLine) {
    const m = completeLine.match(/Status:\s*(\w+)/i);
    const status = m?.[1]?.toLowerCase() ?? "failed";
    if (status === "done") return "done" as const;
    return "failed" as const;
  }
  if (logs.some((l) => /\[error\]/i.test(l))) return "failed" as const;
  if (logs.length > 0) return "idle" as const;
  return "empty" as const;
}

export function BuildOutputPanel({
  building,
  logs,
  episodeId,
  totalSections,
  concept,
  creativeScore,
}: {
  building: boolean;
  logs: string[];
  episodeId: number | null;
  totalSections: number;
  concept?: string;
  creativeScore?: ConceptViralityScore | null;
}) {
  const logEndRef = useRef<HTMLDivElement>(null);
  const [logsOpen, setLogsOpen] = useState(false);

  const status = buildStatusFromLogs(logs, building);
  const hasActivity = status !== "empty";
  const [playbackUrl, setPlaybackUrl] = useState<string | null>(null);

  useEffect(() => {
    if (building) setLogsOpen(true);
  }, [building]);

  useEffect(() => {
    if (!episodeId) {
      setPlaybackUrl(null);
      return;
    }
    let cancelled = false;
    void episodes.get(episodeId).then((ep) => {
      if (cancelled) return;
      const remote =
        ep.playback_url ||
        (typeof ep.config?.storage_output_url === "string"
          ? ep.config.storage_output_url
          : null);
      const local = episodes.outputUrl(episodeId);
      if (ep.status === "done" || remote) {
        setPlaybackUrl(apiMediaUrl(remote || local));
      } else if (status === "done") {
        setPlaybackUrl(apiMediaUrl(local));
      }
    }).catch(() => {
      if (!cancelled && status === "done") {
        setPlaybackUrl(apiMediaUrl(episodes.outputUrl(episodeId)));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [episodeId, status, building]);

  useEffect(() => {
    if (logsOpen && building) {
      logEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs, logsOpen, building]);

  const showVideo = Boolean(playbackUrl) && episodeId != null && !building;
  const lastLog = logs[logs.length - 1] ?? "";
  const errorCount = useMemo(
    () => logs.filter((l) => /\[error\]/i.test(l)).length,
    [logs],
  );

  return (
    <div className="flex-1 flex flex-col min-h-0 min-w-0 bg-[#fafaf9] md:border-l md:border-zinc-200">
      <div className="shrink-0 flex items-center justify-between gap-3 px-4 py-3 border-b border-zinc-200 bg-white">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-zinc-900">Output</h3>
          <p className="text-[11px] text-zinc-500 truncate">
            {status === "building" && "Building your video…"}
            {status === "done" && "Your video is ready to preview"}
            {status === "failed" && "Build finished with errors — check the log"}
            {status === "idle" && "Build in progress or awaiting preview"}
            {status === "empty" && "Preview and download appear here after build"}
          </p>
        </div>
        {status === "building" && (
          <span className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200">
            <Loader2 className="h-3 w-3 animate-spin" />
            Building
          </span>
        )}
        {status === "done" && (
          <span className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200">
            <CheckCircle2 className="h-3 w-3" />
            Complete
          </span>
        )}
      </div>

      <div className="flex-1 min-h-0 min-w-0 overflow-y-auto overflow-x-hidden">
        <div className="p-4 min-w-0">
          {status === "empty" ? (
            <EmptyState
              icon={<Film className="h-7 w-7" />}
              title="No build yet"
              description={
                concept?.trim()
                  ? "Your concept is ready — launch a build from the left panel to generate your video."
                  : "Describe your ad on the left, then hit Build Video. Output and preview will show up here."
              }
            />
          ) : (
            <div className="mx-auto w-full max-w-sm space-y-4">
              <div
                className={cn(
                  "relative overflow-hidden rounded-xl ring-1 ring-zinc-200 bg-zinc-950",
                  "aspect-[9/16] max-h-[min(420px,55vh)]",
                )}
              >
                {showVideo ? (
                  <video
                    key={`${episodeId}-${playbackUrl}`}
                    src={playbackUrl!}
                    controls
                    playsInline
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
                    {building ? (
                      <>
                        <Loader2 className="h-8 w-8 animate-spin text-emerald-400/80" />
                        <p className="text-xs text-zinc-400">Generating clips…</p>
                        {lastLog && (
                          <p className="max-w-full truncate font-mono text-[10px] text-zinc-500">
                            {lastLog.replace(/^\[\d+\/\d+\]\s*/, "")}
                          </p>
                        )}
                      </>
                    ) : (
                      <>
                        <Film className="h-8 w-8 text-zinc-600" />
                        <p className="text-xs text-zinc-500">
                          {status === "failed"
                            ? "Preview unavailable — open the episode for details"
                            : "Preview will appear when the build completes"}
                        </p>
                      </>
                    )}
                  </div>
                )}
              </div>

              {showVideo && episodeId != null && (
                <div className="flex flex-wrap gap-2">
                  <Link
                    to={`/episodes/${episodeId}`}
                    className="inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-[11px] font-medium btn-primary"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open episode #{episodeId}
                  </Link>
                  <a
                    href={playbackUrl || apiMediaUrl(episodes.outputUrl(episodeId))}
                    download
                    className="inline-flex items-center rounded-lg px-3 py-1.5 text-[11px] font-medium text-zinc-600 ring-1 ring-zinc-200 hover:bg-zinc-50 transition"
                  >
                    Download
                  </a>
                </div>
              )}

              {(building || logs.length > 0) && totalSections > 0 && (
                <AtlasBuildStepper
                  totalSections={totalSections}
                  logs={logs}
                  active={building}
                  compact
                />
              )}

              {creativeScore && (
                <details className="rounded-xl bg-white ring-1 ring-zinc-200 px-3 py-2.5 group">
                  <summary className="cursor-pointer list-none text-[11px] font-semibold text-zinc-700 flex items-center justify-between gap-2">
                    <span>Virality score · {creativeScore.total_score}/100</span>
                    <ChevronDown className="h-3.5 w-3.5 text-zinc-400 transition group-open:rotate-180" />
                  </summary>
                  <div className="mt-2 space-y-1 text-[10px] text-zinc-600">
                    <p>
                      Hook {creativeScore.hook_score} · Trend {creativeScore.trend_score} ·
                      Retention {creativeScore.retention_score}
                    </p>
                    {creativeScore.top_strength && (
                      <p className="text-emerald-700">{creativeScore.top_strength}</p>
                    )}
                  </div>
                </details>
              )}
            </div>
          )}
        </div>

        {hasActivity && (
          <div className="mx-4 mb-4 rounded-xl bg-white ring-1 ring-zinc-200 overflow-hidden">
            <button
              type="button"
              onClick={() => setLogsOpen((o) => !o)}
              className="flex w-full items-center gap-2 px-3 py-2.5 text-left hover:bg-zinc-50 transition"
            >
              <ScrollText className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
              <div className="min-w-0 flex-1">
                <span className="text-[11px] font-semibold text-zinc-800">Build log</span>
                <span className="ml-2 text-[10px] text-zinc-500">
                  {logs.length} line{logs.length === 1 ? "" : "s"}
                  {errorCount > 0 && (
                    <span className="text-rose-600"> · {errorCount} error{errorCount === 1 ? "" : "s"}</span>
                  )}
                </span>
                {!logsOpen && lastLog && (
                  <p className="mt-0.5 truncate font-mono text-[10px] text-zinc-400">{lastLog}</p>
                )}
              </div>
              <ChevronDown
                className={cn(
                  "h-4 w-4 shrink-0 text-zinc-400 transition",
                  logsOpen && "rotate-180",
                )}
              />
            </button>
            {logsOpen && (
              <div className="max-h-[180px] overflow-y-auto border-t border-zinc-100 px-3 py-2 font-mono text-[10px] leading-relaxed">
                {logs.map((line, i) => (
                  <div
                    key={i}
                    className={cn(
                      "py-px whitespace-pre-wrap break-words",
                      line.includes("[error]")
                        ? "text-rose-600"
                        : line.includes("[build]")
                          ? "text-emerald-700"
                          : "text-zinc-500",
                    )}
                  >
                    {line}
                  </div>
                ))}
                <div ref={logEndRef} />
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

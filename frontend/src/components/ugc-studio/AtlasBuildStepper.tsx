import { useMemo } from "react";
import { CheckCircle2, Circle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export type AtlasSectionPhase = "pending" | "image" | "video" | "done" | "failed";

export function parseAtlasProgressFromLogs(
  logs: string[],
  totalSections: number,
): AtlasSectionPhase[] {
  const phases: AtlasSectionPhase[] = Array.from(
    { length: Math.max(1, totalSections) },
    () => "pending",
  );

  for (const line of logs) {
    const m = line.match(/^\[(\d+)\/(\d+)\]/);
    if (!m) continue;
    const idx = Number(m[1]) - 1;
    if (idx < 0 || idx >= phases.length) continue;
    if (/image\.\.\./i.test(line) || /image:/i.test(line)) {
      phases[idx] = phases[idx] === "done" ? "done" : "image";
    }
    if (/video \(/i.test(line) || /video:/i.test(line)) {
      phases[idx] = "video";
    }
    if (/image failed|video failed/i.test(line)) {
      phases[idx] = "failed";
    }
    if (/video:/i.test(line) && !/failed/i.test(line)) {
      phases[idx] = "done";
    }
  }

  if (logs.some((l) => /\[build\] assembling/i.test(l))) {
    for (let i = 0; i < phases.length; i++) {
      if (phases[i] !== "failed") phases[i] = "done";
    }
  }

  return phases;
}

export function AtlasBuildStepper({
  totalSections,
  logs,
  active,
  compact = false,
  className,
}: {
  totalSections: number;
  logs: string[];
  active: boolean;
  /** Tighter zinc styling for embedded build output panel */
  compact?: boolean;
  className?: string;
}) {
  const phases = useMemo(
    () => parseAtlasProgressFromLogs(logs, totalSections),
    [logs, totalSections],
  );

  if (totalSections <= 0) return null;

  return (
    <div
      className={cn(
        "rounded-xl ring-1 px-3 py-2.5 space-y-2",
        compact
          ? "ring-zinc-200 bg-zinc-50/80"
          : "ring-blue-200/80 bg-blue-50/60",
        className,
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span
          className={cn(
            "text-[10px] font-semibold uppercase tracking-wide",
            compact ? "text-zinc-600" : "text-blue-900",
          )}
        >
          Clip progress
        </span>
        {!compact && (
          <span className="text-[10px] text-blue-800/80">
            {totalSections} Seedance job{totalSections === 1 ? "" : "s"} — one per section
          </span>
        )}
        {compact && (
          <span className="text-[10px] text-zinc-500">
            {totalSections} clip{totalSections === 1 ? "" : "s"}
          </span>
        )}
      </div>
      <div className="flex flex-wrap gap-2 min-w-0">
        {phases.map((phase, i) => (
          <div
            key={i}
            className={cn(
              "flex items-center gap-1.5 rounded-lg px-2 py-1 text-[10px] font-medium ring-1 max-w-full",
              phase === "done" && "bg-emerald-50 text-emerald-800 ring-emerald-200",
              phase === "failed" && "bg-rose-50 text-rose-800 ring-rose-200",
              (phase === "image" || phase === "video") &&
                "bg-blue-100 text-blue-900 ring-blue-300",
              phase === "pending" && "bg-white text-zinc-500 ring-zinc-200",
            )}
          >
            {active && (phase === "image" || phase === "video") ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : phase === "done" ? (
              <CheckCircle2 className="h-3 w-3" />
            ) : (
              <Circle className="h-3 w-3 opacity-40" />
            )}
            <span>
              Clip {i + 1}
              {phase === "image" && " · image"}
              {phase === "video" && " · Atlas"}
              {phase === "failed" && " · failed"}
            </span>
          </div>
        ))}
      </div>
      {active && !compact && (
        <p className="text-[9px] text-blue-800/70 leading-snug">
          Each section runs a separate Atlas/Seedance generation (~2–4 min per clip).
        </p>
      )}
    </div>
  );
}

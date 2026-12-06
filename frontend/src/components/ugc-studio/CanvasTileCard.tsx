import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Bot,
  Boxes,
  ExternalLink,
  Film,
  Lightbulb,
  Loader2,
  Play,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { episodes } from "@/lib/api";
import { STATUS_META } from "./mapStatus";
import type { CanvasTile, CanvasTileKind } from "./types";

const KIND_ICON: Record<CanvasTileKind, typeof Film> = {
  episode: Film,
  operator_run: Bot,
  batch: Boxes,
  idea: Lightbulb,
  local: Play,
};

export function CanvasTileCard({
  tile,
  onSelect,
}: {
  tile: CanvasTile;
  onSelect?: (tile: CanvasTile) => void;
}) {
  const meta = STATUS_META[tile.status];
  const Icon = KIND_ICON[tile.kind];
  const [thumbMissing, setThumbMissing] = useState(false);
  const thumb =
    tile.thumbnailUrl ||
    (tile.kind === "episode" && tile.sourceId
      ? episodes.outputUrl(Number(tile.sourceId))
      : undefined);
  const showThumb = thumb && tile.status === "completed" && !thumbMissing;

  const inner = (
    <article
      className={cn(
        "group relative flex flex-col rounded-xl border border-zinc-200 bg-white shadow-sm",
        "hover:border-zinc-300 hover:shadow transition overflow-hidden min-h-[148px]",
        meta.ring,
        "ring-1 ring-inset",
      )}
    >
      <div className="relative aspect-video bg-zinc-100 flex items-center justify-center overflow-hidden">
        {showThumb ? (
          <video
            src={thumb}
            className="h-full w-full object-cover"
            muted
            playsInline
            preload="metadata"
            onError={() => setThumbMissing(true)}
          />
        ) : (
          <div className="flex flex-col items-center gap-2 text-zinc-400 px-2">
            {thumbMissing && tile.status === "completed" ? (
              <p className="text-[10px] text-center text-zinc-500 leading-snug">
                Output file unavailable (re-render or check storage)
              </p>
            ) : tile.status === "running" ? (
              <Loader2 className="h-6 w-6 animate-spin text-[#1e40af]" />
            ) : (
              <Icon className="h-7 w-7 text-zinc-400 group-hover:text-zinc-600 transition" />
            )}
          </div>
        )}
        <span
          className={cn(
            "absolute top-2 right-2 flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[10px] font-medium",
            meta.bg,
            meta.text,
            "ring-1",
            meta.ring,
          )}
        >
          <span className={cn("h-1.5 w-1.5 rounded-full", meta.dot)} />
          {meta.label}
        </span>
      </div>

      <div className="flex flex-col gap-0.5 p-3 flex-1">
        <h3 className="text-[12px] font-semibold text-zinc-900 line-clamp-2 leading-snug">
          {tile.title}
        </h3>
        {tile.subtitle && (
          <p className="text-[10px] text-zinc-500 line-clamp-2 leading-relaxed">
            {tile.subtitle}
          </p>
        )}
        <div className="flex items-center gap-2 mt-auto pt-2">
          <span className="text-[9px] uppercase tracking-wider text-zinc-400 font-medium">
            {tile.kind.replace("_", " ")}
          </span>
          {tile.href && (
            <ExternalLink className="h-3 w-3 text-zinc-400 ml-auto opacity-0 group-hover:opacity-100 transition" />
          )}
        </div>
      </div>
    </article>
  );

  if (tile.href) {
    return (
      <Link to={tile.href} onClick={() => onSelect?.(tile)} className="block">
        {inner}
      </Link>
    );
  }

  return (
    <button type="button" className="text-left w-full" onClick={() => onSelect?.(tile)}>
      {inner}
    </button>
  );
}

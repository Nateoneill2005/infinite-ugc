import { LayoutGrid, Plus, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";
import { CanvasTileCard } from "./CanvasTileCard";
import { IntegrationsHealthStrip } from "./IntegrationsHealthStrip";
import type { CanvasTile } from "./types";

export function StudioCanvas({
  tiles,
  loading,
  onRefresh,
  onEmptyCanvas,
  onUpload,
  className,
}: {
  tiles: CanvasTile[];
  loading?: boolean;
  onRefresh?: () => void;
  onEmptyCanvas?: () => void;
  onUpload?: () => void;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative flex-1 min-h-0 overflow-hidden bg-[#fafaf9]",
        className,
      )}
      style={{
        backgroundImage:
          "radial-gradient(circle, rgba(24, 24, 27, 0.08) 1px, transparent 1px)",
        backgroundSize: "22px 22px",
      }}
    >
      <div className="relative z-10 flex items-center justify-between gap-2 px-4 py-2.5 border-b border-zinc-200 bg-white/80 backdrop-blur-sm">
        <div className="flex items-center gap-2 text-zinc-600">
          <LayoutGrid className="h-3.5 w-3.5 text-zinc-500" />
          <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-700">
            Studio board
          </span>
          <span className="text-[10px] text-zinc-500">
            {loading ? "…" : `${tiles.length} items`}
          </span>
        </div>
        <div className="flex items-center gap-1">
          {onEmptyCanvas && (
            <button
              type="button"
              onClick={onEmptyCanvas}
              className="text-[10px] px-2.5 py-1 rounded-md text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 transition"
            >
              Clear board
            </button>
          )}
          {onUpload && (
            <button
              type="button"
              onClick={onUpload}
              className="text-[10px] px-2.5 py-1 rounded-md text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100 transition"
            >
              Upload
            </button>
          )}
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition"
              title="Refresh board"
            >
              <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            </button>
          )}
        </div>
      </div>

      <div className="relative z-10 px-4 py-1.5 border-b border-zinc-100 bg-zinc-50/80">
        <IntegrationsHealthStrip />
      </div>

      <div className="relative z-10 h-[calc(100%-76px)] overflow-y-auto px-4 py-4">
        {tiles.length === 0 && !loading ? (
          <div className="flex flex-col items-center justify-center h-full min-h-[280px] gap-3 text-center">
            <div className="rounded-xl border border-dashed border-zinc-300 bg-white p-8 max-w-sm shadow-sm">
              <Plus className="h-7 w-7 text-zinc-400 mx-auto mb-3" />
              <p className="text-sm text-zinc-600 leading-relaxed">
                Generations and operator runs appear here. Use the command bar below to start
                something new.
              </p>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-3">
            {tiles.map((tile) => (
              <CanvasTileCard key={tile.id} tile={tile} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

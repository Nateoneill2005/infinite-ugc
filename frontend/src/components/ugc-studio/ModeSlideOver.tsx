import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { StudioMode } from "./StudioModeBar";

const MODE_LABEL: Record<StudioMode, string> = {
  ask: "Ask",
  plan: "Plan",
  build: "Build",
  spy: "Spy",
};

export function ModeSlideOver({
  mode,
  open,
  onClose,
  children,
}: {
  mode: StudioMode;
  open: boolean;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open || mode === "ask") return null;

  return (
    <>
      <button
        type="button"
        aria-label="Close panel"
        className="absolute inset-0 z-20 bg-zinc-900/20 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <aside
        className={cn(
          "absolute top-0 right-0 bottom-0 z-30 w-full flex flex-col",
          "bg-white border-l border-zinc-200 shadow-xl",
          "animate-in slide-in-from-right duration-200",
          mode === "build" || mode === "spy" ? "max-w-5xl" : "max-w-xl",
        )}
      >
        <div className="shrink-0 flex items-center justify-between gap-3 px-4 py-3 border-b border-zinc-200">
          <span className="text-sm font-semibold text-zinc-900 truncate">
            {MODE_LABEL[mode]} workspace
          </span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close workspace"
            className="shrink-0 p-1.5 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 min-h-0 min-w-0 overflow-hidden text-zinc-900 bg-[#fafaf9]">
          {children}
        </div>
      </aside>
    </>
  );
}

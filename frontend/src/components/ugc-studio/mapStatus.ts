import type { CanvasTileStatus } from "./types";

/** Normalize backend status strings onto canvas tile states. */
export function mapToCanvasStatus(raw: string | null | undefined): CanvasTileStatus {
  const s = (raw || "pending").toLowerCase();
  if (
    [
      "pending",
      "draft",
      "queued",
      "about_to_start",
      "awaiting_approval",
      "requires_approval",
      "approval",
    ].includes(s)
  ) {
    return "about_to_start";
  }
  if (["running", "generating", "in_progress", "processing"].includes(s)) {
    return "running";
  }
  if (["done", "completed", "success", "finished", "approved"].includes(s)) {
    return "completed";
  }
  if (["cancelled", "stopped", "canceled"].includes(s)) {
    return "stopped";
  }
  if (["failed", "error"].includes(s)) {
    return "failed";
  }
  return "about_to_start";
}

export const STATUS_META: Record<
  CanvasTileStatus,
  { label: string; dot: string; ring: string; bg: string; text: string }
> = {
  about_to_start: {
    label: "Queued",
    dot: "bg-amber-500",
    ring: "ring-amber-200",
    bg: "bg-amber-50",
    text: "text-amber-800",
  },
  running: {
    label: "Running",
    dot: "bg-[#1e40af] animate-pulse",
    ring: "ring-blue-200",
    bg: "bg-blue-50",
    text: "text-blue-800",
  },
  completed: {
    label: "Done",
    dot: "bg-emerald-500",
    ring: "ring-emerald-200",
    bg: "bg-emerald-50",
    text: "text-emerald-800",
  },
  stopped: {
    label: "Stopped",
    dot: "bg-zinc-400",
    ring: "ring-zinc-200",
    bg: "bg-zinc-100",
    text: "text-zinc-600",
  },
  failed: {
    label: "Failed",
    dot: "bg-rose-500",
    ring: "ring-rose-200",
    bg: "bg-rose-50",
    text: "text-rose-800",
  },
};

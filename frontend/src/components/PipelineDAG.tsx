/** Visual DAG pipeline view — React Flow.
 * Each known stage is a node, edges show data flow.
 * Live status from job log. Click a stage to retry from there.
 */
import { useMemo, useCallback } from "react";
import {
  ReactFlow,
  Background,
  BackgroundVariant,
  Handle,
  Position,
  type Node,
  type Edge,
  type NodeProps,
  ReactFlowProvider,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  CheckCircle2,
  XCircle,
  Loader2,
  Clock,
  RefreshCw,
} from "lucide-react";
import type { Job } from "@/lib/api";
import { cn } from "@/lib/cn";

// Pipeline stage definitions — keep in sync with pipeline.py
const STAGES = [
  { id: "init", label: "Init", description: "Setup output dirs" },
  { id: "script", label: "Script", description: "LLM script generation" },
  { id: "voice", label: "Voice", description: "TTS narration" },
  { id: "frames", label: "Frames", description: "Image generation per scene" },
  { id: "lipsync", label: "Lipsync", description: "Sync mouth to audio" },
  { id: "video", label: "Video", description: "Per-scene rendering" },
  { id: "music", label: "Music", description: "Background score" },
  { id: "subtitles", label: "Subtitles", description: "Burn captions" },
  { id: "compose", label: "Compose", description: "Final stitch" },
] as const;

type StageId = (typeof STAGES)[number]["id"];
type Status = "pending" | "running" | "done" | "error" | "cancelled";

const KNOWN_JOB_STATUSES = new Set([
  "pending",
  "running",
  "done",
  "error",
  "cancelled",
]);

function normalizeJobStatus(status: string, log?: string): Status {
  const s = status.toLowerCase();
  if (KNOWN_JOB_STATUSES.has(s)) return s as Status;
  if (s.startsWith("done")) return "done";
  if (s.startsWith("err")) return "error";
  if (log || status) return "running";
  return "pending";
}

interface StageNodeData extends Record<string, unknown> {
  label: string;
  description: string;
  status: Status;
  log?: string;
  duration?: number;
  onRetry?: () => void;
}

const NODE_W = 180;
const NODE_H = 70;

// Determine each stage's status from the job list
function deriveStatuses(jobs: Job[]): Map<StageId, { status: Status; log?: string; updated_at?: number }> {
  const m = new Map<StageId, { status: Status; log?: string; updated_at?: number }>();
  STAGES.forEach((s) => m.set(s.id, { status: "pending" }));

  for (const j of jobs) {
    const id = matchStage(j.stage);
    if (!id) continue;
    // Latest job wins
    m.set(id, {
      status: normalizeJobStatus(j.status, j.log),
      log: j.log || (!KNOWN_JOB_STATUSES.has(j.status.toLowerCase()) ? j.status : undefined),
      updated_at: j.updated_at,
    });
  }
  return m;
}

function matchStage(stage: string): StageId | null {
  const s = stage.toLowerCase();
  for (const def of STAGES) {
    if (s.includes(def.id)) return def.id;
  }
  // common aliases
  if (s.includes("tts") || s.includes("audio")) return "voice";
  if (s.includes("image") || s.includes("frame")) return "frames";
  if (s.includes("sub") || s.includes("caption")) return "subtitles";
  if (s.includes("render")) return "video";
  if (s.includes("stitch") || s.includes("ffmpeg")) return "compose";
  if (s.includes("plan") || s.includes("draft")) return "script";
  return null;
}

// Custom node renderer
function StageNode({ data }: NodeProps<Node<StageNodeData>>) {
  const { status, label, description, onRetry } = data;
  const styles: Record<Status, string> = {
    pending: "bg-zinc-50 ring-zinc-200 text-zinc-500",
    running: "bg-zinc-900/[0.08] ring-zinc-400 text-zinc-800 shadow-glow-violet",
    done: "bg-emerald-500/[0.06] ring-emerald-500/30 text-emerald-200",
    error: "bg-rose-500/[0.08] ring-rose-500/40 text-rose-200",
    cancelled: "bg-amber-500/[0.06] ring-amber-500/30 text-amber-200",
  };

  return (
    <div
      className={cn(
        "relative w-[180px] h-[70px] rounded-xl ring-1 ring-inset px-3 py-2 transition-all",
        styles[status],
      )}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-white/20 !border-0"
      />

      <div className="flex items-center gap-2">
        <StatusIcon status={status} />
        <div className="text-[12.5px] font-semibold truncate">{label}</div>
        {status === "error" && onRetry && (
          <button
            onClick={(e) => {
              e.stopPropagation();
              onRetry();
            }}
            title="Retry from this stage"
            className="ml-auto p-1 rounded-md hover:bg-zinc-100 transition"
          >
            <RefreshCw className="h-3 w-3" />
          </button>
        )}
      </div>
      <div className="text-[10.5px] text-zinc-500 mt-1 line-clamp-2">
        {description}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-white/20 !border-0"
      />
    </div>
  );
}

function StatusIcon({ status }: { status: Status }) {
  switch (status) {
    case "done":
      return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />;
    case "running":
      return <Loader2 className="h-3.5 w-3.5 text-[#1e40af] animate-spin shrink-0" />;
    case "error":
      return <XCircle className="h-3.5 w-3.5 text-rose-400 shrink-0" />;
    case "cancelled":
      return <Clock className="h-3.5 w-3.5 text-amber-400 shrink-0" />;
    default:
      return <Clock className="h-3.5 w-3.5 text-zinc-600 shrink-0" />;
  }
}

const nodeTypes = { stage: StageNode };

interface Props {
  jobs: Job[];
  onRetryFromStage?: (stageId: string) => void;
  className?: string;
}

export function PipelineDAG({ jobs, onRetryFromStage, className }: Props) {
  const statuses = useMemo(() => deriveStatuses(jobs), [jobs]);

  const handleRetry = useCallback(
    (stageId: string) => {
      onRetryFromStage?.(stageId);
    },
    [onRetryFromStage],
  );

  const nodes: Node<StageNodeData>[] = useMemo(
    () =>
      STAGES.map((s, i) => {
        const st = statuses.get(s.id);
        return {
          id: s.id,
          type: "stage",
          position: { x: i * (NODE_W + 40), y: 0 },
          data: {
            label: s.label,
            description: st?.log
              ? truncate(st.log, 50)
              : s.description,
            status: st?.status ?? "pending",
            log: st?.log,
            onRetry: () => handleRetry(s.id),
          },
          draggable: false,
          selectable: true,
        };
      }),
    [statuses, handleRetry],
  );

  const edges: Edge[] = useMemo(
    () =>
      STAGES.slice(0, -1).map((s, i) => {
        const next = STAGES[i + 1];
        const fromStatus = statuses.get(s.id)?.status ?? "pending";
        const toStatus = statuses.get(next.id)?.status ?? "pending";
        const active =
          fromStatus === "done" && toStatus === "running";
        const completed = fromStatus === "done" && toStatus === "done";
        return {
          id: `${s.id}-${next.id}`,
          source: s.id,
          target: next.id,
          animated: active,
          style: {
            stroke: completed
              ? "rgba(16,185,129,0.4)"
              : active
                ? "rgba(124,58,237,0.7)"
                : "rgba(255,255,255,0.06)",
            strokeWidth: 1.5,
          },
        };
      }),
    [statuses],
  );

  return (
    <div className={cn("h-[260px] rounded-xl ring-1 ring-zinc-200 bg-ink-900/30 overflow-hidden", className)}>
      <ReactFlowProvider>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable
          panOnDrag
          zoomOnScroll={false}
          zoomOnPinch
          minZoom={0.5}
          maxZoom={1.5}
          proOptions={{ hideAttribution: true }}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={20}
            size={1}
            color="rgba(255,255,255,0.04)"
          />
        </ReactFlow>
      </ReactFlowProvider>
    </div>
  );
}

function truncate(s: string, max: number): string {
  return s.length > max ? s.slice(0, max - 1) + "…" : s;
}

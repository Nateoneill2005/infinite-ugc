/**
 * Client-side pipeline graph validation + cost estimate (mirrors backend).
 */
import {
  NODE_REGISTRY,
  type PipelineNode,
  type PipelineEdge,
  type PipelineNodeKind,
} from "@/lib/pipeline";

export interface PipelineValidationIssue {
  nodeId: string;
  nodeKind: string;
  message: string;
  severity: "error" | "warning";
}

export interface PipelineEstimate {
  costUsdMin: number;
  costUsdMax: number;
  costLabel: string;
  minutesMin: number;
  minutesMax: number;
  timeLabel: string;
  videoOutputs: number;
}

const NODE_COST: Record<string, { min: number; max: number; minMin: number; maxMin: number }> = {
  script_gen: { min: 0.03, max: 0.08, minMin: 0.3, maxMin: 1 },
  character_ref: { min: 0.1, max: 0.25, minMin: 0.5, maxMin: 2 },
  image_gen: { min: 0.08, max: 0.2, minMin: 0.5, maxMin: 2 },
  video_gen: { min: 0.6, max: 1.5, minMin: 1, maxMin: 4 },
  tts: { min: 0.03, max: 0.1, minMin: 0.2, maxMin: 0.5 },
  lip_sync: { min: 0.35, max: 0.8, minMin: 1, maxMin: 3 },
  caption_gen: { min: 0.01, max: 0.05, minMin: 0.2, maxMin: 1 },
  music: { min: 0.02, max: 0.05, minMin: 0.3, maxMin: 1 },
  lut_filter: { min: 0, max: 0.02, minMin: 0.1, maxMin: 0.5 },
  assembly: { min: 0, max: 0.02, minMin: 0.2, maxMin: 1 },
  export: { min: 0, max: 0, minMin: 0.1, maxMin: 0.3 },
};

function nodeKind(n: PipelineNode): PipelineNodeKind {
  return n.data.kind;
}

function hasMediaParam(params: Record<string, unknown>): boolean {
  return Boolean(
    params.server_path || params.url || params.preview_url,
  );
}

function buildInputMap(edges: PipelineEdge[]): Map<string, Set<string>> {
  const m = new Map<string, Set<string>>();
  for (const e of edges) {
    const key = `${e.target}:${e.targetHandle}`;
    if (!m.has(key)) m.set(key, new Set());
    m.get(key)!.add(`${e.source}:${e.sourceHandle}`);
  }
  return m;
}

function hasCycle(nodes: PipelineNode[], edges: PipelineEdge[]): boolean {
  const ids = new Set(nodes.map((n) => n.id));
  const inDeg = new Map<string, number>();
  const adj = new Map<string, string[]>();
  for (const id of ids) {
    inDeg.set(id, 0);
    adj.set(id, []);
  }
  for (const e of edges) {
    if (!ids.has(e.source) || !ids.has(e.target)) continue;
    adj.get(e.source)!.push(e.target);
    inDeg.set(e.target, (inDeg.get(e.target) || 0) + 1);
  }
  const q = [...ids].filter((id) => inDeg.get(id) === 0);
  let seen = 0;
  while (q.length) {
    const nid = q.shift()!;
    seen++;
    for (const child of adj.get(nid) || []) {
      const d = (inDeg.get(child) || 1) - 1;
      inDeg.set(child, d);
      if (d === 0) q.push(child);
    }
  }
  return seen !== ids.size;
}

export function validatePipelineGraph(
  nodes: PipelineNode[],
  edges: PipelineEdge[],
): PipelineValidationIssue[] {
  const issues: PipelineValidationIssue[] = [];
  if (nodes.length === 0) {
    issues.push({
      nodeId: "",
      nodeKind: "",
      message: "Add at least one node to the canvas",
      severity: "error",
    });
    return issues;
  }

  if (hasCycle(nodes, edges)) {
    issues.push({
      nodeId: "",
      nodeKind: "",
      message: "Graph contains a cycle — remove circular connections",
      severity: "error",
    });
  }

  const inputMap = buildInputMap(edges);

  for (const n of nodes) {
    const kind = nodeKind(n);
    const meta = NODE_REGISTRY[kind];
    const params = n.data.params || {};

    if (kind === "actor_pick" && !hasMediaParam(params)) {
      issues.push({
        nodeId: n.id,
        nodeKind: kind,
        message: "Pick an actor or upload a face photo",
        severity: "error",
      });
    }

    if (kind === "image_upload" && !hasMediaParam(params)) {
      issues.push({
        nodeId: n.id,
        nodeKind: kind,
        message: "Upload an image or paste a URL",
        severity: "warning",
      });
    }

    if (kind === "text_input" && !(params.value as string)?.trim()) {
      issues.push({
        nodeId: n.id,
        nodeKind: kind,
        message: "Text input is empty",
        severity: "warning",
      });
    }

    for (const port of meta.inputs) {
      if (!port.required) continue;
      const key = `${n.id}:${port.id}`;
      if (!inputMap.has(key) || inputMap.get(key)!.size === 0) {
        issues.push({
          nodeId: n.id,
          nodeKind: kind,
          message: `Missing required input: ${port.label}`,
          severity: "error",
        });
      }
    }
  }

  const hasExport = nodes.some((n) => nodeKind(n) === "export");
  if (!hasExport) {
    issues.push({
      nodeId: "",
      nodeKind: "export",
      message: "No Export node — add one to save final output",
      severity: "warning",
    });
  }

  return issues;
}

export function estimatePipelineGraph(
  nodes: PipelineNode[],
): PipelineEstimate {
  let costMin = 0;
  let costMax = 0;
  let minMin = 0;
  let maxMin = 0;
  let videoOutputs = 0;

  for (const n of nodes) {
    const kind = nodeKind(n);
    const c = NODE_COST[kind];
    if (!c) continue;
    costMin += c.min;
    costMax += c.max;
    minMin += c.minMin;
    maxMin += c.maxMin;
    if (kind === "export") videoOutputs += 1;
    if (kind === "video_gen") {
      const scenes = (n.data.params?.num_scenes as number) || 1;
      if (scenes > 1) {
        costMin += c.min * (scenes - 1);
        costMax += c.max * (scenes - 1);
      }
    }
  }

  const fmtCost = (v: number) => `$${v.toFixed(2)}`;
  const costLabel =
    costMin === costMax
      ? fmtCost(costMin)
      : `${fmtCost(costMin)}–${fmtCost(costMax)}`;

  const timeLabel =
    minMin === maxMin
      ? `${Math.round(minMin)} min`
      : `${Math.round(minMin)}–${Math.round(maxMin)} min`;

  return {
    costUsdMin: costMin,
    costUsdMax: costMax,
    costLabel: `~${costLabel}`,
    minutesMin: minMin,
    minutesMax: maxMin,
    timeLabel: `~${timeLabel}`,
    videoOutputs: Math.max(videoOutputs, 1),
  };
}

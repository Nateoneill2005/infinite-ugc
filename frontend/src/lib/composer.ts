/** Variant Composer — types, node defaults, path enumeration.
 *
 * Mental model: build a DAG of script ingredients (character → hook → body → CTA → generate).
 * Each path from source to a Generate sink is one variant. The Cartesian explosion
 * lets you author hundreds of variants from a few dozen nodes.
 */
import type { Node, Edge } from "@xyflow/react";
import { DEFAULT_MODEL, DEFAULT_FORMAT } from "@/lib/formats";

// ── Node kinds ─────────────────────────────────────────────────

export type ComposerNodeKind =
  | "character"
  | "hook"
  | "body"
  | "cta"
  | "product"
  | "setting"
  | "generate";

export interface CharacterNodeData extends Record<string, unknown> {
  kind: "character";
  character_id?: number;
  clone_id?: number;
  name?: string;
  thumbnail_path?: string;
}

export interface TextNodeData extends Record<string, unknown> {
  kind: "hook" | "body" | "cta" | "product" | "setting";
  text: string;
}

export interface GenerateNodeData extends Record<string, unknown> {
  kind: "generate";
  studio: string;
  model: string;
  format: string;
  auto_render: boolean;
}

export type ComposerNodeData =
  | CharacterNodeData
  | TextNodeData
  | GenerateNodeData;

export type ComposerNode = Node<ComposerNodeData>;
export type ComposerEdge = Edge;

// ── Defaults when dragging a new node ──────────────────────────

export function defaultDataFor(kind: ComposerNodeKind): ComposerNodeData {
  switch (kind) {
    case "character":
      return { kind: "character", name: undefined };
    case "hook":
      return { kind: "hook", text: "New hook — type your scroll-stopper here" };
    case "body":
      return {
        kind: "body",
        text: "Body — the middle of your script, 2-3 sentences of escalation",
      };
    case "cta":
      return { kind: "cta", text: "Call to action — what should the viewer do?" };
    case "product":
      return { kind: "product", text: "Product name or reference" };
    case "setting":
      return {
        kind: "setting",
        text: "Setting — where it takes place (e.g. bedroom, car selfie)",
      };
    case "generate":
      return { kind: "generate", studio: "ugc", model: DEFAULT_MODEL, format: DEFAULT_FORMAT, auto_render: false };
  }
}

export const NODE_KINDS_META: Record<
  ComposerNodeKind,
  {
    label: string;
    description: string;
    accent: string;
    iconName: string;
  }
> = {
  character: {
    label: "Character",
    description: "Pick from cast library",
    accent: "from-pink-500 to-rose-500",
    iconName: "User",
  },
  hook: {
    label: "Hook",
    description: "Opening line that stops the scroll",
    accent: "from-violet-500 to-fuchsia-500",
    iconName: "Sparkles",
  },
  body: {
    label: "Body",
    description: "Middle of the script — escalation",
    accent: "from-blue-500 to-cyan-500",
    iconName: "AlignLeft",
  },
  cta: {
    label: "CTA",
    description: "Call to action / punchline",
    accent: "from-amber-500 to-orange-500",
    iconName: "Megaphone",
  },
  product: {
    label: "Product",
    description: "Product reference or hook tie-in",
    accent: "from-emerald-500 to-teal-500",
    iconName: "ShoppingBag",
  },
  setting: {
    label: "Setting",
    description: "Location / activity context",
    accent: "from-zinc-500 to-zinc-600",
    iconName: "MapPin",
  },
  generate: {
    label: "Generate",
    description: "Sink — produces N episodes from all incoming paths",
    accent: "from-purple-600 to-violet-700",
    iconName: "Zap",
  },
};

// ── Path enumeration ───────────────────────────────────────────

/** A single variant — collected node data along one path from sources → sink. */
export interface Variant {
  /** Ordered node IDs along the path. */
  pathIds: string[];
  /** Aggregated data by kind (last wins if duplicate). */
  parts: {
    character?: CharacterNodeData;
    hook?: TextNodeData;
    body?: TextNodeData;
    cta?: TextNodeData;
    product?: TextNodeData;
    setting?: TextNodeData;
    generate?: GenerateNodeData;
  };
}

/** Enumerate all unique paths from any source node to each Generate sink.
 *
 * A "source" is any non-generate node with no incoming edges. The Cartesian
 * explosion across layers happens naturally from the DAG fan-out.
 */
export function enumerateVariants(
  nodes: ComposerNode[],
  edges: ComposerEdge[],
): Variant[] {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const sinks = nodes.filter((n) => n.data.kind === "generate");
  if (sinks.length === 0) return [];

  // Build reverse adjacency: target -> [sources]
  const incoming = new Map<string, string[]>();
  for (const e of edges) {
    if (!incoming.has(e.target)) incoming.set(e.target, []);
    incoming.get(e.target)!.push(e.source);
  }

  const MAX_VARIANTS = 500;
  const variants: Variant[] = [];

  function dfs(currentId: string, pathSoFar: string[]) {
    if (variants.length >= MAX_VARIANTS) return;
    const incomers = incoming.get(currentId) ?? [];
    if (incomers.length === 0) {
      const fullPath = [currentId, ...pathSoFar];
      variants.push(buildVariant(fullPath, byId));
      return;
    }
    for (const src of incomers) {
      if (variants.length >= MAX_VARIANTS) return;
      if (pathSoFar.includes(src) || src === currentId) continue;
      dfs(src, [currentId, ...pathSoFar]);
    }
  }

  for (const sink of sinks) {
    dfs(sink.id, []);
  }

  // Dedupe by path signature
  const seen = new Set<string>();
  return variants.filter((v) => {
    const k = v.pathIds.join("→");
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function buildVariant(
  pathIds: string[],
  byId: Map<string, ComposerNode>,
): Variant {
  const parts: Variant["parts"] = {};
  for (const id of pathIds) {
    const n = byId.get(id);
    if (!n) continue;
    const d = n.data;
    switch (d.kind) {
      case "character":
        parts.character = d;
        break;
      case "hook":
        parts.hook = d;
        break;
      case "body":
        parts.body = d;
        break;
      case "cta":
        parts.cta = d;
        break;
      case "product":
        parts.product = d;
        break;
      case "setting":
        parts.setting = d;
        break;
      case "generate":
        parts.generate = d;
        break;
    }
  }
  return { pathIds, parts };
}

export interface VariantPayloadParts {
  character_id: number | null;
  clone_id: number | null;
  character_name: string | null;
  hook: string | null;
  body: string | null;
  cta: string | null;
  product: string | null;
  setting: string | null;
  studio: string;
  model: string;
  format: string;
  auto_render: boolean;
}

/** Convert a variant into the JSON payload expected by /api/variants/batch. */
export function variantToPayload(v: Variant): VariantPayloadParts {
  return {
    character_id: v.parts.character?.character_id ?? null,
    clone_id: v.parts.character?.clone_id ?? null,
    character_name: v.parts.character?.name ?? null,
    hook: v.parts.hook?.text ?? null,
    body: v.parts.body?.text ?? null,
    cta: v.parts.cta?.text ?? null,
    product: v.parts.product?.text ?? null,
    setting: v.parts.setting?.text ?? null,
    studio: v.parts.generate?.studio ?? "ugc",
    model: v.parts.generate?.model ?? DEFAULT_MODEL,
    format: v.parts.generate?.format ?? DEFAULT_FORMAT,
    auto_render: v.parts.generate?.auto_render ?? false,
  };
}

/** Build a short human-readable title for a variant (for episode title). */
export function variantTitle(v: Variant, idx: number): string {
  const hook = v.parts.hook?.text;
  if (hook) {
    const short = hook.slice(0, 60).replace(/[.!?].*$/, "");
    return `${short}${hook.length > 60 ? "…" : ""} — v${idx + 1}`;
  }
  const char = v.parts.character?.name;
  return `Variant ${idx + 1}${char ? ` — ${char}` : ""}`;
}

// ── LocalStorage persistence ───────────────────────────────────

const LS_KEY = "drama_studio_composer";

export function saveBoard(nodes: ComposerNode[], edges: ComposerEdge[]) {
  try {
    localStorage.setItem(LS_KEY, JSON.stringify({ nodes, edges }));
  } catch {
    // ignore quota errors
  }
}

export function loadBoard(): {
  nodes: ComposerNode[];
  edges: ComposerEdge[];
} | null {
  try {
    const raw = localStorage.getItem(LS_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed.nodes || !parsed.edges) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function clearBoard() {
  try {
    localStorage.removeItem(LS_KEY);
  } catch {
    // ignore
  }
}

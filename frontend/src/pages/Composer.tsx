/** /compose — Variant Composer canvas.
 *
 * Drag Character/Hook/Body/CTA/Generate nodes from the left palette onto the
 * canvas, connect them with edges. Every unique source→sink path becomes a
 * variant. Hit "Generate" → batch-creates N episodes.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  addEdge,
  useNodesState,
  useEdgesState,
  type Connection,
  type Edge,
  type Node,
  type ReactFlowInstance,
  type OnNodesChange,
  type OnEdgesChange,
  ConnectionLineType,
  applyNodeChanges,
  applyEdgeChanges,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  User,
  Sparkles,
  AlignLeft,
  Megaphone,
  ShoppingBag,
  MapPin,
  Zap,
  Plus,
  Trash2,
  Save,
  Wand2,
  Loader2,
  Cpu,
  Network,
} from "lucide-react";
import { Button, Card, toast } from "@/components/ui";
import { GridPattern, NumberTicker } from "@/components/magic";
import { cn } from "@/lib/cn";
import {
  defaultDataFor,
  enumerateVariants,
  variantToPayload,
  variantTitle,
  saveBoard,
  loadBoard,
  clearBoard,
  type ComposerNode,
  type ComposerEdge,
  type ComposerNodeKind,
  type ComposerNodeData,
  NODE_KINDS_META,
} from "@/lib/composer";
import { nodeTypes } from "@/components/composer/nodes";
import { variants as variantsApi } from "@/lib/api";

const PALETTE: { kind: ComposerNodeKind; icon: React.ComponentType<{ className?: string }> }[] = [
  { kind: "character", icon: User },
  { kind: "hook", icon: Sparkles },
  { kind: "body", icon: AlignLeft },
  { kind: "cta", icon: Megaphone },
  { kind: "product", icon: ShoppingBag },
  { kind: "setting", icon: MapPin },
  { kind: "generate", icon: Zap },
];

const STARTER_NODES: ComposerNode[] = [
  {
    id: "char-1",
    type: "character",
    position: { x: 80, y: 200 },
    data: defaultDataFor("character"),
  },
  {
    id: "hook-1",
    type: "hook",
    position: { x: 380, y: 80 },
    data: { ...defaultDataFor("hook"), text: "POV: you just found the secret" } as ComposerNodeData,
  },
  {
    id: "hook-2",
    type: "hook",
    position: { x: 380, y: 220 },
    data: { ...defaultDataFor("hook"), text: "Wait... how does nobody know about this?" } as ComposerNodeData,
  },
  {
    id: "hook-3",
    type: "hook",
    position: { x: 380, y: 360 },
    data: { ...defaultDataFor("hook"), text: "It's 3am and I have a problem" } as ComposerNodeData,
  },
  {
    id: "body-1",
    type: "body",
    position: { x: 680, y: 140 },
    data: { ...defaultDataFor("body"), text: "I've literally been on this for 3 hours straight. The detail is insane." } as ComposerNodeData,
  },
  {
    id: "body-2",
    type: "body",
    position: { x: 680, y: 280 },
    data: { ...defaultDataFor("body"), text: "And the best part is it's completely free. Like, how is this not everywhere?" } as ComposerNodeData,
  },
  {
    id: "cta-1",
    type: "cta",
    position: { x: 980, y: 200 },
    data: { ...defaultDataFor("cta"), text: "Try it — link in bio. Thank me later." } as ComposerNodeData,
  },
  {
    id: "gen-1",
    type: "generate",
    position: { x: 1260, y: 200 },
    data: defaultDataFor("generate"),
  },
];

const STARTER_EDGES: ComposerEdge[] = [
  { id: "e1", source: "char-1", target: "hook-1" },
  { id: "e2", source: "char-1", target: "hook-2" },
  { id: "e3", source: "char-1", target: "hook-3" },
  { id: "e4", source: "hook-1", target: "body-1" },
  { id: "e5", source: "hook-1", target: "body-2" },
  { id: "e6", source: "hook-2", target: "body-1" },
  { id: "e7", source: "hook-2", target: "body-2" },
  { id: "e8", source: "hook-3", target: "body-1" },
  { id: "e9", source: "hook-3", target: "body-2" },
  { id: "e10", source: "body-1", target: "cta-1" },
  { id: "e11", source: "body-2", target: "cta-1" },
  { id: "e12", source: "cta-1", target: "gen-1" },
];

export default function ComposerPage() {
  return (
    <ReactFlowProvider>
      <ComposerCanvas />
    </ReactFlowProvider>
  );
}

function ComposerCanvas() {
  const navigate = useNavigate();
  // Load from LS or starter
  const initial = useMemo(() => {
    const saved = loadBoard();
    return saved ?? { nodes: STARTER_NODES, edges: STARTER_EDGES };
  }, []);

  const [nodes, setNodes] = useNodesState<ComposerNode>(initial.nodes);
  const [edges, setEdges] = useEdgesState<ComposerEdge>(initial.edges);
  const [rfInstance, setRfInstance] = useState<ReactFlowInstance | null>(null);
  const flowWrap = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);

  // Auto-save to localStorage on changes
  useEffect(() => {
    const t = setTimeout(() => saveBoard(nodes, edges), 600);
    return () => clearTimeout(t);
  }, [nodes, edges]);

  // Listen for node data updates from inside node renderers
  useEffect(() => {
    function handleUpdate(e: Event) {
      const ce = e as CustomEvent<{ id: string; data: ComposerNodeData }>;
      setNodes((nds) =>
        nds.map((n) =>
          n.id === ce.detail.id ? { ...n, data: ce.detail.data } : n,
        ),
      );
    }
    function handleDelete(e: Event) {
      const ce = e as CustomEvent<{ id: string }>;
      setNodes((nds) => nds.filter((n) => n.id !== ce.detail.id));
      setEdges((eds) =>
        eds.filter(
          (ed) => ed.source !== ce.detail.id && ed.target !== ce.detail.id,
        ),
      );
    }
    window.addEventListener("composer-node-update", handleUpdate);
    window.addEventListener("composer-node-delete", handleDelete);
    return () => {
      window.removeEventListener("composer-node-update", handleUpdate);
      window.removeEventListener("composer-node-delete", handleDelete);
    };
  }, [setNodes, setEdges]);

  const onConnect = useCallback(
    (params: Connection | Edge) =>
      setEdges((eds) => {
        const next = addEdge(params, eds);
        // Apply styling to the new edge
        return next.map((e) =>
          e.source === params.source && e.target === params.target
            ? {
                ...e,
                animated: true,
                style: { stroke: "rgba(167,139,250,0.5)", strokeWidth: 1.5 },
              }
            : e,
        );
      }),
    [setEdges],
  );

  // Drag from palette → drop on canvas
  function onDragStart(e: React.DragEvent, kind: ComposerNodeKind) {
    e.dataTransfer.setData("application/reactflow", kind);
    e.dataTransfer.effectAllowed = "move";
  }

  function onDragOver(e: React.DragEvent) {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    const kind = e.dataTransfer.getData("application/reactflow") as ComposerNodeKind;
    if (!kind || !rfInstance) return;
    const pos = rfInstance.screenToFlowPosition({
      x: e.clientX,
      y: e.clientY,
    });
    const id = `${kind}-${Date.now()}`;
    const newNode: ComposerNode = {
      id,
      type: kind,
      position: pos,
      data: defaultDataFor(kind),
    };
    setNodes((nds) => [...nds, newNode]);
  }

  // Variants enumerated live
  const variants = useMemo(() => enumerateVariants(nodes, edges), [nodes, edges]);

  async function handleGenerate() {
    if (variants.length === 0) {
      toast({
        title: "No complete paths",
        description: "Connect a chain ending in a Generate node.",
        tone: "amber",
      });
      return;
    }
    setBusy(true);
    try {
      const payload = variants.map((v, i) => ({
        title: variantTitle(v, i),
        ...variantToPayload(v),
      }));
      const r = await variantsApi.batch(payload);
      toast({
        title: `Queued ${r.created} variants`,
        description: r.auto_rendering
          ? "Rendering in background — watch the queue"
          : "Draft episodes created — review then build",
        tone: "emerald",
      });
      navigate("/episodes");
    } catch (e) {
      toast({
        title: "Batch failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  function handleClearBoard() {
    if (!confirm("Clear the entire board?")) return;
    setNodes([]);
    setEdges([]);
    clearBoard();
    toast({ title: "Board cleared", tone: "amber" });
  }

  function handleResetToStarter() {
    if (!confirm("Reset to the starter template?")) return;
    setNodes(STARTER_NODES);
    setEdges(STARTER_EDGES);
  }

  // React Flow's typing is inconsistent across versions — cast to satisfy
  // both our narrower ComposerNode type and RF's wider Node type.
  const onNodesChange: OnNodesChange = (changes) =>
    setNodes(
      (nds) => applyNodeChanges(changes, nds as Node[]) as ComposerNode[],
    );
  const onEdgesChange: OnEdgesChange = (changes) =>
    setEdges((eds) => applyEdgeChanges(changes, eds));

  return (
    <div className="h-full flex">
      {/* Left palette */}
      <div className="w-56 shrink-0 border-r border-zinc-200 bg-ink-950/60 backdrop-blur-xl flex flex-col">
        <div className="px-3 py-3 border-b border-zinc-200">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-zinc-800">
            <Network className="h-3.5 w-3.5 text-[#1e40af]" /> Variant Composer
          </div>
          <p className="text-[11px] text-zinc-500 mt-1 leading-snug">
            Drag nodes onto the canvas, connect them. Every path = 1 variant.
          </p>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
          <div className="px-2 py-1 text-[10px] uppercase tracking-wider text-zinc-600 font-semibold">
            Nodes
          </div>
          {PALETTE.map((p) => {
            const meta = NODE_KINDS_META[p.kind];
            const Icon = p.icon;
            return (
              <div
                key={p.kind}
                draggable
                onDragStart={(e) => onDragStart(e, p.kind)}
                className={cn(
                  "group flex items-center gap-2 p-2 rounded-lg ring-1 ring-inset ring-zinc-200 bg-ink-900/40 hover:bg-ink-900/60 hover:ring-zinc-300 cursor-grab active:cursor-grabbing transition",
                )}
              >
                <div
                  className={cn(
                    "p-1.5 rounded-md bg-gradient-to-br text-white shrink-0",
                    meta.accent,
                  )}
                >
                  <Icon className="h-3 w-3" />
                </div>
                <div className="min-w-0">
                  <div className="text-[11.5px] font-semibold text-zinc-800">
                    {meta.label}
                  </div>
                  <div className="text-[10px] text-zinc-600 truncate">
                    {meta.description}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Board actions */}
        <div className="p-2 space-y-1.5 border-t border-zinc-200">
          <button
            onClick={handleResetToStarter}
            className="w-full text-[11px] text-zinc-500 hover:text-zinc-800 px-2 py-1.5 rounded-md hover:bg-zinc-100 transition"
          >
            Reset to starter
          </button>
          <button
            onClick={handleClearBoard}
            className="w-full text-[11px] text-rose-400/70 hover:text-rose-300 px-2 py-1.5 rounded-md hover:bg-rose-500/[0.06] transition flex items-center justify-center gap-1"
          >
            <Trash2 className="h-2.5 w-2.5" /> Clear board
          </button>
        </div>
      </div>

      {/* Canvas */}
      <div className="flex-1 relative" ref={flowWrap}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onInit={setRfInstance}
          onDragOver={onDragOver}
          onDrop={onDrop}
          nodeTypes={nodeTypes}
          connectionLineType={ConnectionLineType.SmoothStep}
          defaultEdgeOptions={{
            type: "smoothstep",
            animated: true,
            style: { stroke: "rgba(167,139,250,0.45)", strokeWidth: 2 },
          }}
          fitView
          fitViewOptions={{ padding: 0.15 }}
          minZoom={0.2}
          maxZoom={2}
          proOptions={{ hideAttribution: true }}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={24}
            size={1}
            color="rgba(255,255,255,0.04)"
          />
          <Controls
            className="!bg-ink-900/90 !border-zinc-200 !rounded-xl !shadow-lg backdrop-blur-xl"
            position="bottom-right"
          />
          <MiniMap
            position="bottom-left"
            className="!bg-ink-900/90 !rounded-xl !border !border-zinc-200 !shadow-lg backdrop-blur-xl"
            nodeColor={(n) => {
              const k = (n.data as ComposerNodeData)?.kind ?? "hook";
              const map: Record<string, string> = {
                character: "#ec4899",
                hook: "#a78bfa",
                body: "#3b82f6",
                cta: "#f59e0b",
                product: "#10b981",
                setting: "#71717a",
                generate: "#8b5cf6",
              };
              return map[k] ?? "#71717a";
            }}
            maskColor="rgba(10,10,15,0.7)"
          />
        </ReactFlow>

        {/* Top-right: live variant summary */}
        <VariantSummary
          variantCount={variants.length}
          onGenerate={handleGenerate}
          busy={busy}
        />

        {/* Tip overlay when empty */}
        {nodes.length === 0 && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="glass-strong rounded-2xl p-8 max-w-md text-center pointer-events-auto shadow-2xl">
              <div className="inline-flex p-3 rounded-xl bg-zinc-100 ring-1 ring-zinc-200 mb-4">
                <Network className="h-6 w-6 text-[#1e40af]" />
              </div>
              <h3 className="text-[16px] font-semibold text-zinc-900 mb-2">
                Start composing
              </h3>
              <p className="text-[13px] text-zinc-400 mb-6 leading-relaxed">
                Drag nodes from the left palette, connect them with edges.
                Each unique path becomes a script variant.
              </p>
              <div className="flex items-center justify-center gap-3">
                <Button
                  variant="primary"
                  size="md"
                  icon={<Plus className="h-3.5 w-3.5" />}
                  onClick={handleResetToStarter}
                >
                  Load starter template
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Variant summary panel (top-right floater) ──────────────────

function VariantSummary({
  variantCount,
  onGenerate,
  busy,
}: {
  variantCount: number;
  onGenerate: () => void;
  busy: boolean;
}) {
  return (
    <div className="absolute top-4 right-4 z-10">
      <div className="glass-strong rounded-2xl p-4 min-w-[260px] shadow-2xl">
        <div className="relative">
          <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
            <Wand2 className="h-3 w-3 text-[#1e40af]" />
            Variants ready
          </div>
          <div className="flex items-baseline gap-2 mb-3">
            <div className="text-4xl font-bold text-zinc-900 tnum tracking-tighter">
              <NumberTicker value={variantCount} />
            </div>
            <div className="text-[12px] text-zinc-500">
              episode{variantCount === 1 ? "" : "s"}
            </div>
          </div>

          {variantCount === 0 ? (
            <div className="text-[11px] text-zinc-600">
              Connect nodes ending in a Generate sink
            </div>
          ) : (
            <div className="text-[11px] text-zinc-500 mb-3">
              {variantCount === 1
                ? "1 unique path"
                : `${variantCount} unique paths through the graph`}
            </div>
          )}

          <Button
            variant="primary"
            size="md"
            className="w-full"
            icon={busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            onClick={onGenerate}
            disabled={busy || variantCount === 0}
          >
            {busy ? "Queueing..." : `Generate ${variantCount}`}
          </Button>

          <div className="mt-3 pt-2 border-t border-zinc-200 text-[10px] text-zinc-600 flex items-center gap-1.5">
            <Save className="h-2.5 w-2.5" />
            Auto-saved to browser
          </div>
        </div>
      </div>
    </div>
  );
}

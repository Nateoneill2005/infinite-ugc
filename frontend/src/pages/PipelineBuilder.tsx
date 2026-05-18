/** /pipeline — ComfyUI-style visual pipeline builder for AI UGC generation. */
import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  addEdge,
  type Connection,
  type ReactFlowInstance,
  type OnNodesChange,
  type OnEdgesChange,
  ConnectionLineType,
  applyNodeChanges,
  applyEdgeChanges,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  FileText,
  ImageIcon,
  Mic2,
  Wand2,
  User,
  Video,
  Volume2,
  Subtitles,
  Music,
  Palette,
  SplitSquareHorizontal,
  Layers,
  Download,
  Trash2,
  Save,
  Play,
  Loader2,
  ChevronRight,
  ChevronDown,
  RotateCcw,
  FolderOpen,
  CloudUpload,
  Terminal,
  X,
  type LucideIcon,
} from "lucide-react";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import {
  NODE_REGISTRY,
  NODE_CATEGORIES,
  nodesByCategory,
  defaultParams,
  savePipeline,
  loadPipeline,
  clearPipeline,
  STARTER_PIPELINE,
  type PipelineNode,
  type PipelineEdge,
  type PipelineNodeKind,
  type PipelineNodeData,
} from "@/lib/pipeline";
import { pipelineNodeTypes, type NodeExecStatus } from "@/components/pipeline/PipelineNodes";
import { pipelinesApi, type SavedPipeline } from "@/lib/api";

// ── Icon map for palette ──────────────────────────────────────

const PALETTE_ICONS: Record<PipelineNodeKind, LucideIcon> = {
  text_input: FileText,
  image_upload: ImageIcon,
  audio_upload: Mic2,
  script_gen: Wand2,
  character_ref: User,
  image_gen: ImageIcon,
  video_gen: Video,
  tts: Volume2,
  caption_gen: Subtitles,
  music: Music,
  lut_filter: Palette,
  scene_splitter: SplitSquareHorizontal,
  assembly: Layers,
  export: Download,
};

let nodeIdCounter = 100;

function PipelineCanvas() {
  const reactFlowWrapper = useRef<HTMLDivElement>(null);
  const [rfInstance, setRfInstance] = useState<ReactFlowInstance<PipelineNode, PipelineEdge> | null>(null);

  const saved = useMemo(() => loadPipeline(), []);
  const initial = saved ?? STARTER_PIPELINE;

  const [nodes, setNodes] = useState<PipelineNode[]>(initial.nodes);
  const [edges, setEdges] = useState<PipelineEdge[]>(initial.edges);
  const [pipelineName, setPipelineName] = useState(initial.name || "Untitled Pipeline");
  const [paletteOpen, setPaletteOpen] = useState(true);
  const [running, setRunning] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logLines, setLogLines] = useState<string[]>([]);
  const [savedPipelines, setSavedPipelines] = useState<SavedPipeline[]>([]);
  const [savedListOpen, setSavedListOpen] = useState(false);
  const [currentPipelineId, setCurrentPipelineId] = useState<number | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const logEndRef = useRef<HTMLDivElement>(null);

  // ── Node/edge change handlers ─────────────────────────────

  const onNodesChange: OnNodesChange<PipelineNode> = useCallback(
    (changes) => setNodes((nds) => applyNodeChanges(changes, nds)),
    [],
  );
  const onEdgesChange: OnEdgesChange<PipelineEdge> = useCallback(
    (changes) => setEdges((eds) => applyEdgeChanges(changes, eds)),
    [],
  );
  const onConnect = useCallback(
    (conn: Connection) => {
      setEdges((eds) =>
        addEdge(
          { ...conn, type: "smoothstep", animated: true, style: { stroke: "#a78bfa", strokeWidth: 2 } },
          eds,
        ),
      );
    },
    [],
  );

  // ── Drag-from-palette ─────────────────────────────────────

  const onDragOver = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (e: DragEvent) => {
      e.preventDefault();
      const kind = e.dataTransfer.getData("application/pipeline-node-kind") as PipelineNodeKind;
      if (!kind || !NODE_REGISTRY[kind]) return;

      const bounds = reactFlowWrapper.current?.getBoundingClientRect();
      if (!bounds || !rfInstance) return;

      const position = rfInstance.screenToFlowPosition({
        x: e.clientX - bounds.left,
        y: e.clientY - bounds.top,
      });

      const id = `${kind}_${++nodeIdCounter}`;
      const newNode: PipelineNode = {
        id,
        type: kind,
        position,
        data: { kind, params: defaultParams(kind) },
      };
      setNodes((nds) => [...nds, newNode]);
    },
    [rfInstance],
  );

  // ── Listen for node updates/deletes ───────────────────────

  useEffect(() => {
    function handleUpdate(e: Event) {
      const { id, params } = (e as CustomEvent).detail;
      setNodes((nds) =>
        nds.map((n) =>
          n.id === id ? { ...n, data: { ...n.data, params } } : n,
        ),
      );
    }
    function handleDelete(e: Event) {
      const { id } = (e as CustomEvent).detail;
      setNodes((nds) => nds.filter((n) => n.id !== id));
      setEdges((eds) => eds.filter((edge) => edge.source !== id && edge.target !== id));
    }
    window.addEventListener("pipeline-node-update", handleUpdate);
    window.addEventListener("pipeline-node-delete", handleDelete);
    return () => {
      window.removeEventListener("pipeline-node-update", handleUpdate);
      window.removeEventListener("pipeline-node-delete", handleDelete);
    };
  }, []);

  // ── Auto-save to localStorage ─────────────────────────────

  useEffect(() => {
    const timer = setTimeout(() => {
      savePipeline({ nodes, edges, name: pipelineName });
    }, 1000);
    return () => clearTimeout(timer);
  }, [nodes, edges, pipelineName]);

  // ── Auto-scroll log ───────────────────────────────────────

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logLines]);

  // ── Load saved pipelines ──────────────────────────────────

  const loadSavedList = useCallback(async () => {
    try {
      const list = await pipelinesApi.list();
      setSavedPipelines(list);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => { loadSavedList(); }, [loadSavedList]);

  // ── Add node ──────────────────────────────────────────────

  function addNode(kind: PipelineNodeKind) {
    const id = `${kind}_${++nodeIdCounter}`;
    const viewport = rfInstance?.getViewport();
    const x = (viewport ? -viewport.x / (viewport.zoom || 1) : 0) + 400;
    const y = (viewport ? -viewport.y / (viewport.zoom || 1) : 0) + 250;
    setNodes((nds) => [
      ...nds,
      { id, type: kind, position: { x, y }, data: { kind, params: defaultParams(kind) } },
    ]);
  }

  function handleClear() {
    setNodes([]);
    setEdges([]);
    clearPipeline();
    toast({ title: "Canvas cleared" });
  }

  function handleReset() {
    setNodes(STARTER_PIPELINE.nodes);
    setEdges(STARTER_PIPELINE.edges);
    setPipelineName(STARTER_PIPELINE.name || "AI UGC Pipeline");
    setCurrentPipelineId(null);
    toast({ title: "Reset to starter pipeline" });
  }

  // ── Save to backend ───────────────────────────────────────

  async function handleSaveToBackend() {
    const graph = { nodes, edges };
    try {
      if (currentPipelineId) {
        await pipelinesApi.update(currentPipelineId, { name: pipelineName, graph });
        toast({ title: "Pipeline updated", tone: "emerald" });
      } else {
        const saved = await pipelinesApi.create({ name: pipelineName, graph });
        setCurrentPipelineId(saved.id);
        toast({ title: "Pipeline saved to cloud", tone: "emerald" });
      }
      loadSavedList();
    } catch (err) {
      toast({ title: "Save failed", description: String(err), tone: "rose" });
    }
  }

  // ── Load from backend ─────────────────────────────────────

  function handleLoadPipeline(p: SavedPipeline) {
    const g = p.graph as { nodes: PipelineNode[]; edges: PipelineEdge[] };
    setNodes(g.nodes || []);
    setEdges(g.edges || []);
    setPipelineName(p.name);
    setCurrentPipelineId(p.id);
    setSavedListOpen(false);
    toast({ title: `Loaded: ${p.name}` });
  }

  // ── Set exec status on nodes ──────────────────────────────

  function setNodeExecStatus(nodeStatuses: Record<string, string>) {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: {
          ...n.data,
          _execStatus: (nodeStatuses[n.id] as NodeExecStatus) || "idle",
        },
      })),
    );
  }

  function clearExecStatus() {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: { ...n.data, _execStatus: "idle" },
      })),
    );
  }

  // ── Run pipeline via SSE ──────────────────────────────────

  async function handleRun() {
    if (running || nodes.length === 0) return;
    setRunning(true);
    setLogOpen(true);
    setLogLines(["[pipeline] Starting execution..."]);
    setElapsedSec(0);
    clearExecStatus();

    const timer = setInterval(() => setElapsedSec((s) => s + 1), 1000);

    try {
      const graph = { nodes, edges, name: pipelineName };
      const resp = await pipelinesApi.runAdhoc(graph, pipelineName);

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ error: resp.statusText }));
        throw new Error(err.error || resp.statusText);
      }

      const reader = resp.body?.getReader();
      if (!reader) throw new Error("No SSE stream");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const payload = JSON.parse(line.slice(6));

            if (payload.node_status) {
              setNodeExecStatus(payload.node_status);
            }
            if (payload.node_logs) {
              const newLines: string[] = [];
              for (const [nid, msgs] of Object.entries(payload.node_logs)) {
                for (const msg of msgs as string[]) {
                  newLines.push(`[${nid}] ${msg}`);
                }
              }
              if (newLines.length) {
                setLogLines((prev) => [...prev.slice(-200), ...newLines]);
              }
            }
            if (payload.elapsed_s) {
              setElapsedSec(Math.round(payload.elapsed_s));
            }
            if (payload.done) {
              setLogLines((prev) => [
                ...prev,
                `[pipeline] Finished — status: ${payload.status}`,
              ]);
            }
            if (payload.error) {
              setLogLines((prev) => [...prev, `[error] ${payload.error}`]);
            }
          } catch {
            /* malformed SSE line */
          }
        }
      }
    } catch (err) {
      setLogLines((prev) => [...prev, `[error] ${String(err)}`]);
      toast({ title: "Pipeline failed", description: String(err), tone: "rose" });
    } finally {
      clearInterval(timer);
      setRunning(false);
    }
  }

  const nodeCount = nodes.length;
  const edgeCount = edges.length;

  // ── Drag start handler for palette items ──────────────────

  function onPaletteDragStart(e: DragEvent<HTMLButtonElement>, kind: PipelineNodeKind) {
    e.dataTransfer.setData("application/pipeline-node-kind", kind);
    e.dataTransfer.effectAllowed = "move";
  }

  return (
    <div className="flex h-full">
      {/* ── Left Palette ────────────────────────────────────── */}
      <div
        className={cn(
          "shrink-0 h-full border-r border-white/[0.06] bg-zinc-950/80 backdrop-blur-xl overflow-y-auto transition-all",
          paletteOpen ? "w-56" : "w-0 overflow-hidden",
        )}
      >
        <div className="p-3 space-y-3">
          <input
            type="text"
            value={pipelineName}
            onChange={(e) => setPipelineName(e.target.value)}
            className="w-full bg-transparent text-[14px] font-semibold text-zinc-100 focus:outline-none border-b border-transparent focus:border-violet-500/50 pb-1"
          />

          {/* Saved pipelines toggle */}
          <button
            onClick={() => { setSavedListOpen(!savedListOpen); loadSavedList(); }}
            className="w-full flex items-center gap-1.5 text-[10px] text-zinc-500 hover:text-zinc-300 transition"
          >
            <FolderOpen className="h-3 w-3" />
            <span>Saved Pipelines ({savedPipelines.length})</span>
            <ChevronDown className={cn("h-3 w-3 ml-auto transition-transform", savedListOpen && "rotate-180")} />
          </button>

          {savedListOpen && (
            <div className="space-y-0.5 max-h-40 overflow-y-auto">
              {savedPipelines.length === 0 ? (
                <div className="text-[10px] text-zinc-600 px-2 py-1">No saved pipelines</div>
              ) : (
                savedPipelines.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => handleLoadPipeline(p)}
                    className={cn(
                      "w-full text-left px-2 py-1 rounded text-[10px] hover:bg-white/[0.04] transition truncate",
                      currentPipelineId === p.id ? "text-violet-400 bg-violet-500/10" : "text-zinc-400",
                    )}
                  >
                    {p.name}
                  </button>
                ))
              )}
            </div>
          )}

          {/* Node categories */}
          {NODE_CATEGORIES.map((cat) => {
            const catNodes = nodesByCategory(cat.id);
            return (
              <div key={cat.id}>
                <div className="text-[9px] uppercase tracking-wider text-zinc-600 font-semibold mb-1.5">
                  {cat.label}
                </div>
                <div className="space-y-0.5">
                  {catNodes.map((meta) => {
                    const Icon = PALETTE_ICONS[meta.kind];
                    return (
                      <button
                        key={meta.kind}
                        draggable
                        onDragStart={(e) => onPaletteDragStart(e, meta.kind)}
                        onClick={() => addNode(meta.kind)}
                        className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-left hover:bg-white/[0.04] transition group cursor-grab active:cursor-grabbing"
                      >
                        <div className={cn("p-1 rounded bg-gradient-to-br text-white shrink-0", meta.accent)}>
                          <Icon className="h-3 w-3" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-[11px] font-medium text-zinc-300 group-hover:text-zinc-100 truncate">
                            {meta.label}
                          </div>
                          <div className="text-[9px] text-zinc-600 truncate">
                            {meta.description}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}

          <div className="text-[10px] text-zinc-600 border-t border-white/[0.06] pt-3">
            {nodeCount} nodes · {edgeCount} edges
            {currentPipelineId && <span className="ml-1 text-violet-500">· ID #{currentPipelineId}</span>}
          </div>
        </div>
      </div>

      {/* ── Canvas ──────────────────────────────────────────── */}
      <div className="flex-1 flex flex-col h-full">
        <div className="flex-1 relative" ref={reactFlowWrapper}>
          <ReactFlow<PipelineNode, PipelineEdge>
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onInit={setRfInstance}
            onDrop={onDrop}
            onDragOver={onDragOver}
            nodeTypes={pipelineNodeTypes}
            connectionLineType={ConnectionLineType.SmoothStep}
            connectionLineStyle={{ stroke: "#a78bfa", strokeWidth: 2 }}
            fitView
            fitViewOptions={{ padding: 0.2 }}
            snapToGrid
            snapGrid={[16, 16]}
            defaultEdgeOptions={{
              type: "smoothstep",
              animated: true,
              style: { stroke: "#a78bfa50", strokeWidth: 2 },
            }}
            proOptions={{ hideAttribution: true }}
            className="!bg-zinc-950"
          >
            <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="rgba(255,255,255,0.03)" />
            <Controls className="!bg-zinc-900 !border-white/[0.06] !shadow-lg [&>button]:!bg-zinc-800 [&>button]:!border-white/[0.06] [&>button]:!text-zinc-400 [&>button:hover]:!bg-zinc-700" />
            <MiniMap
              className="!bg-zinc-900/80 !border-white/[0.06]"
              nodeColor={(n) => {
                const meta = NODE_REGISTRY[(n.data as PipelineNodeData)?.kind];
                if (!meta) return "#666";
                return meta.category === "input" ? "#94a3b8"
                  : meta.category === "generation" ? "#a78bfa"
                    : meta.category === "post" ? "#fbbf24" : "#34d399";
              }}
              maskColor="rgba(0,0,0,0.7)"
            />
          </ReactFlow>

          {/* ── Top toolbar ──────────────────────────────── */}
          <div className="absolute top-3 left-3 right-3 flex items-center gap-2 pointer-events-none z-10">
            <button
              onClick={() => setPaletteOpen(!paletteOpen)}
              className="pointer-events-auto p-1.5 rounded-md bg-zinc-900/90 ring-1 ring-white/[0.08] text-zinc-400 hover:text-zinc-100 transition"
            >
              <ChevronRight className={cn("h-4 w-4 transition-transform", paletteOpen && "rotate-180")} />
            </button>

            {running && (
              <div className="pointer-events-auto flex items-center gap-1.5 bg-blue-500/10 ring-1 ring-blue-500/30 rounded-md px-2.5 py-1">
                <Loader2 className="h-3 w-3 animate-spin text-blue-400" />
                <span className="text-[11px] text-blue-300 font-medium tabular-nums">{elapsedSec}s</span>
              </div>
            )}

            <div className="flex-1" />

            <div className="pointer-events-auto flex items-center gap-1.5">
              <Button variant="secondary" size="sm" onClick={() => setLogOpen(!logOpen)} title="Toggle log">
                <Terminal className="h-3 w-3 mr-1" />
                Log
              </Button>
              <Button variant="secondary" size="sm" onClick={handleReset}><RotateCcw className="h-3 w-3 mr-1" />Reset</Button>
              <Button variant="secondary" size="sm" onClick={handleClear}><Trash2 className="h-3 w-3 mr-1" />Clear</Button>
              <Button variant="secondary" size="sm" onClick={() => { savePipeline({ nodes, edges, name: pipelineName }); toast({ title: "Saved locally", tone: "emerald" }); }}><Save className="h-3 w-3 mr-1" />Local</Button>
              <Button variant="secondary" size="sm" onClick={handleSaveToBackend}><CloudUpload className="h-3 w-3 mr-1" />Cloud</Button>
              <Button variant="primary" size="sm" onClick={handleRun} disabled={running || nodeCount === 0}>
                {running ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Play className="h-3 w-3 mr-1" />}
                {running ? "Running..." : "Run"}
              </Button>
            </div>
          </div>

          {/* ── Empty state ────────────────────────────────── */}
          {nodeCount === 0 && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10">
              <div className="text-center space-y-3">
                <div className="text-zinc-600 text-[13px]">Drag nodes from the palette to build your pipeline</div>
                <button onClick={handleReset} className="pointer-events-auto text-[12px] text-violet-400 hover:text-violet-300 underline underline-offset-4 transition">
                  Load starter template
                </button>
              </div>
            </div>
          )}
        </div>

        {/* ── Execution Log Panel ──────────────────────────── */}
        {logOpen && (
          <div className="h-48 shrink-0 border-t border-white/[0.06] bg-zinc-950 flex flex-col">
            <div className="flex items-center justify-between px-3 py-1.5 border-b border-white/[0.04]">
              <div className="flex items-center gap-2">
                <Terminal className="h-3 w-3 text-zinc-500" />
                <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Execution Log</span>
                {running && <Loader2 className="h-3 w-3 animate-spin text-blue-400" />}
              </div>
              <button onClick={() => setLogOpen(false)} className="p-0.5 rounded hover:bg-white/[0.06]">
                <X className="h-3 w-3 text-zinc-500" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3 py-2 font-mono text-[10px] leading-relaxed">
              {logLines.length === 0 ? (
                <div className="text-zinc-700 italic">No logs yet — run a pipeline to see output</div>
              ) : (
                logLines.map((line, i) => (
                  <div
                    key={i}
                    className={cn(
                      "py-px",
                      line.includes("[error]") ? "text-red-400"
                        : line.includes("[pipeline]") ? "text-violet-400"
                          : "text-zinc-500",
                    )}
                  >
                    {line}
                  </div>
                ))
              )}
              <div ref={logEndRef} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function PipelineBuilderPage() {
  return (
    <ReactFlowProvider>
      <PipelineCanvas />
    </ReactFlowProvider>
  );
}

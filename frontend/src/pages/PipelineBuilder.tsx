/** /pipeline — Workflow Builder: visual node graph for AI UGC generation (script → video → export). */
import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { useSearchParams } from "react-router-dom";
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
  Users,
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
  SquareStack,
  StopCircle,
  AudioLines,
  DollarSign,
  type LucideIcon,
} from "lucide-react";
import { Button, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";
import { cn } from "@/lib/cn";
import {
  NODE_REGISTRY,
  NODE_CATEGORIES,
  nodesByCategory,
  defaultParams,
  canConnect,
  savePipeline,
  loadPipeline,
  clearPipeline,
  EMPTY_PIPELINE,
  STARTER_PIPELINE,
  type PipelineNode,
  type PipelineEdge,
  type PipelineNodeKind,
  type PipelineNodeData,
} from "@/lib/pipeline";
import { pipelineNodeTypes, type NodeExecStatus } from "@/components/pipeline/PipelineNodes";
import { pipelinesApi, type SavedPipeline } from "@/lib/api";
import { buildPipelineGraphFromStudio, consumeWorkflowHandoff } from "@/lib/workflowHandoff";
import { PIPELINE_TEMPLATES } from "@/lib/pipelineTemplates";
import {
  validatePipelineGraph,
  estimatePipelineGraph,
  type PipelineValidationIssue,
} from "@/lib/pipelineValidate";

// ── Icon map for palette ──────────────────────────────────────

const PALETTE_ICONS: Record<PipelineNodeKind, LucideIcon> = {
  text_input: FileText,
  image_upload: ImageIcon,
  audio_upload: Mic2,
  actor_pick: Users,
  script_gen: Wand2,
  character_ref: User,
  image_gen: ImageIcon,
  video_gen: Video,
  tts: Volume2,
  caption_gen: Subtitles,
  music: Music,
  lut_filter: Palette,
  scene_splitter: SplitSquareHorizontal,
  lip_sync: AudioLines,
  assembly: Layers,
  export: Download,
};

let nodeIdCounter = 100;

function PipelineCanvas() {
  const reactFlowWrapper = useRef<HTMLDivElement>(null);
  const [searchParams, setSearchParams] = useSearchParams();
  const [rfInstance, setRfInstance] = useState<ReactFlowInstance<PipelineNode, PipelineEdge> | null>(null);

  const studioHandoffGraph = useMemo(() => {
    const fromStudio = searchParams.get("from") === "studio";
    const legacyHandoff = searchParams.get("handoff") === "1";
    if (!fromStudio && !legacyHandoff) return null;
    const payload = consumeWorkflowHandoff();
    if (!payload) return null;
    return buildPipelineGraphFromStudio(payload);
  }, [searchParams]);

  const localDraft = useMemo(() => loadPipeline(), []);
  const hasLocalDraft = Boolean(localDraft?.nodes?.length);
  const initial = studioHandoffGraph ?? EMPTY_PIPELINE;

  const [nodes, setNodes] = useState<PipelineNode[]>(initial.nodes);
  const [edges, setEdges] = useState<PipelineEdge[]>(initial.edges);
  const [pipelineName, setPipelineName] = useState(initial.name || EMPTY_PIPELINE.name || "Untitled Pipeline");
  const [paletteOpen, setPaletteOpen] = useState(true);
  const [running, setRunning] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logLines, setLogLines] = useState<string[]>([]);
  const [savedPipelines, setSavedPipelines] = useState<SavedPipeline[]>([]);
  const [savedListOpen, setSavedListOpen] = useState(false);
  const [currentPipelineId, setCurrentPipelineId] = useState<number | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [templatesOpen, setTemplatesOpen] = useState(true);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [cachedOutputs, setCachedOutputs] = useState<Record<string, Record<string, unknown>>>({});
  const cachedOutputsRef = useRef(cachedOutputs);
  cachedOutputsRef.current = cachedOutputs;
  const logEndRef = useRef<HTMLDivElement>(null);

  const estimate = useMemo(() => estimatePipelineGraph(nodes), [nodes]);

  useEffect(() => {
    if (!studioHandoffGraph) return;
    setNodes(studioHandoffGraph.nodes);
    setEdges(studioHandoffGraph.edges);
    setPipelineName(studioHandoffGraph.name || "UGC Studio Workflow");
    savePipeline(studioHandoffGraph);
    setCurrentPipelineId(null);
    toast({
      title: "Loaded from UGC Studio — edit and save to keep",
      description: "Concept, plan, and settings were wired into the graph.",
      tone: "emerald",
    });
    const next = new URLSearchParams(searchParams);
    next.delete("from");
    next.delete("handoff");
    setSearchParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one-shot studio import
  }, [studioHandoffGraph]);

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
      const source = conn.source || "";
      const target = conn.target || "";
      const sourceHandle = conn.sourceHandle || "";
      const targetHandle = conn.targetHandle || "";
      const sourceNode = nodes.find((n) => n.id === source);
      const targetNode = nodes.find((n) => n.id === target);
      const sourceKind = sourceNode?.data.kind;
      const targetKind = targetNode?.data.kind;
      if (!sourceKind || !targetKind || !sourceHandle || !targetHandle) {
        toast({ title: "Invalid connection", description: "Connect matching typed ports.", tone: "amber" });
        return;
      }
      if (!canConnect(sourceKind, sourceHandle, targetKind, targetHandle)) {
        toast({ title: "Type mismatch", description: "Only matching port types can connect.", tone: "amber" });
        return;
      }
      setEdges((eds) =>
        addEdge(
          { ...conn, type: "smoothstep", animated: true, style: { stroke: "#a78bfa", strokeWidth: 2 } },
          eds,
        ),
      );
    },
    [nodes],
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
    function handleRerun(e: Event) {
      const { id } = (e as CustomEvent).detail;
      window.dispatchEvent(
        new CustomEvent("pipeline-request-rerun", { detail: { id } }),
      );
    }
    window.addEventListener("pipeline-node-update", handleUpdate);
    window.addEventListener("pipeline-node-delete", handleDelete);
    window.addEventListener("pipeline-node-rerun", handleRerun);
    return () => {
      window.removeEventListener("pipeline-node-update", handleUpdate);
      window.removeEventListener("pipeline-node-delete", handleDelete);
      window.removeEventListener("pipeline-node-rerun", handleRerun);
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

  // Deep-link: /pipeline?id=123
  useEffect(() => {
    if (studioHandoffGraph) return;
    const raw = searchParams.get("id");
    if (!raw) return;
    const id = Number(raw);
    if (!Number.isFinite(id) || id <= 0) return;
    pipelinesApi
      .get(id)
      .then((p) => {
        const g = p.graph as { nodes: PipelineNode[]; edges: PipelineEdge[] };
        setNodes(g.nodes || []);
        setEdges(g.edges || []);
        setPipelineName(p.name);
        setCurrentPipelineId(p.id);
        toast({ title: `Loaded: ${p.name}`, tone: "emerald" });
      })
      .catch(() => {
        toast({ title: "Could not load pipeline", description: `ID ${raw}`, tone: "rose" });
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one-shot URL load
  }, []);

  function handleLoadLocalDraft() {
    const draft = loadPipeline();
    if (!draft?.nodes?.length) return;
    setNodes(draft.nodes);
    setEdges(draft.edges);
    setPipelineName(draft.name || "Untitled Pipeline");
    setCurrentPipelineId(null);
    setCachedOutputs({});
    toast({ title: "Resumed local draft", tone: "emerald" });
  }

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
    setCachedOutputs({});
    toast({ title: "Reset to starter pipeline" });
  }

  function handleLoadTemplate(templateId: string) {
    const tpl = PIPELINE_TEMPLATES.find((t) => t.id === templateId);
    if (!tpl) return;
    setNodes(tpl.graph.nodes);
    setEdges(tpl.graph.edges);
    setPipelineName(tpl.graph.name || tpl.name);
    setCurrentPipelineId(null);
    setCachedOutputs({});
    toast({ title: `Loaded: ${tpl.name}`, tone: "emerald" });
  }

  function markValidationIssues(issues: PipelineValidationIssue[]) {
    const errorIds = new Set(
      issues.filter((i) => i.severity === "error" && i.nodeId).map((i) => i.nodeId),
    );
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: {
          ...n.data,
          _validationError: errorIds.has(n.id) ? issues.find((i) => i.nodeId === n.id)?.message : undefined,
        },
      })),
    );
  }

  function clearValidationMarks() {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: { ...n.data, _validationError: undefined },
      })),
    );
  }

  function handleExportGraph() {
    try {
      const graph = { name: pipelineName, nodes, edges };
      const blob = new Blob([JSON.stringify(graph, null, 2)], { type: "application/json" });
      const href = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = href;
      anchor.download = `${(pipelineName || "pipeline").trim().replace(/\s+/g, "_").toLowerCase()}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(href);
      toast({ title: "Graph exported", tone: "emerald" });
    } catch (err) {
      toast({ title: "Export failed", description: String(err), tone: "rose" });
    }
  }

  // ── Save to backend ───────────────────────────────────────

  async function handleSaveToBackend() {
    const graph = { nodes, edges };
    try {
      if (currentPipelineId) {
        await pipelinesApi.update(currentPipelineId, { name: pipelineName, graph });
        trackProductEvent("pipeline_save", {
          feature: "pipeline_builder",
          metadata: { pipeline_id: currentPipelineId, node_count: nodes.length },
        });
        toast({ title: "Pipeline updated", tone: "emerald" });
      } else {
        const saved = await pipelinesApi.create({ name: pipelineName, graph });
        setCurrentPipelineId(saved.id);
        trackProductEvent("pipeline_save", {
          feature: "pipeline_builder",
          metadata: { pipeline_id: saved.id, node_count: nodes.length },
        });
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

  function setNodePreviews(previews: Record<string, { type: string; url: string }>) {
    setNodes((nds) =>
      nds.map((n) => {
        const preview = previews[n.id];
        if (!preview) return n;
        return {
          ...n,
          data: {
            ...n.data,
            _outputPreview: preview,
          },
        };
      }),
    );
  }

  function clearExecStatus() {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: { ...n.data, _execStatus: "idle", _outputPreview: undefined },
      })),
    );
  }

  // ── Run pipeline via SSE ──────────────────────────────────

  async function executeRun(opts?: { runFromNode?: string }) {
    if (running || nodes.length === 0) return;

    const localIssues = validatePipelineGraph(nodes, edges);
    const localErrors = localIssues.filter((i) => i.severity === "error");
    if (localErrors.length > 0) {
      markValidationIssues(localErrors);
      toast({
        title: "Fix errors before running",
        description: localErrors[0]?.message,
        tone: "rose",
      });
      return;
    }

    try {
      const remote = await pipelinesApi.validate({ nodes, edges, name: pipelineName });
      if (!remote.valid && remote.errors.length > 0) {
        markValidationIssues(
          remote.errors.map((e) => ({
            nodeId: e.node_id,
            nodeKind: e.kind,
            message: e.message,
            severity: "error" as const,
          })),
        );
        toast({
          title: "Validation failed",
          description: remote.errors[0]?.message,
          tone: "rose",
        });
        return;
      }
    } catch {
      /* proceed with local validation only */
    }

    clearValidationMarks();
    setRunning(true);
    setLogOpen(true);
    setActiveRunId(null);
    setLogLines([
      opts?.runFromNode
        ? `[pipeline] Partial re-run from node: ${opts.runFromNode}`
        : "[pipeline] Starting execution...",
    ]);
    setElapsedSec(0);
    clearExecStatus();

    const timer = setInterval(() => setElapsedSec((s) => s + 1), 1000);
    let finishedRunId: number | null = null;
    const runStartedAt = Date.now();
    let runSucceeded = false;
    const nodeKinds = [...new Set(nodes.map((n) => n.data.kind).filter(Boolean))];
    const outputModels = nodes
      .map((n) => {
        const params = n.data.params as { model?: string } | undefined;
        return params?.model ? { kind: n.data.kind, model: params.model } : null;
      })
      .filter(Boolean);
    trackProductEvent("pipeline_run_start", {
      feature: "pipeline_builder",
      metadata: {
        node_count: nodes.length,
        partial: Boolean(opts?.runFromNode),
        node_kinds: nodeKinds,
        output_models: outputModels,
      },
    });

    try {
      const graph = { nodes, edges, name: pipelineName };
      const resp = await pipelinesApi.runAdhoc(graph, pipelineName, {
        cached_outputs: opts?.runFromNode ? cachedOutputs : undefined,
        run_from_node: opts?.runFromNode,
      });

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

            if (payload.run_id) {
              setActiveRunId(payload.run_id);
              finishedRunId = payload.run_id;
            }
            if (payload.node_status) {
              setNodeExecStatus(payload.node_status);
            }
            if (payload.node_previews) {
              setNodePreviews(payload.node_previews);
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
              runSucceeded = payload.status !== "error" && payload.status !== "failed";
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

      if (finishedRunId) {
        try {
          const run = await pipelinesApi.getRun(finishedRunId);
          const outputs = run.result?.outputs as Record<string, Record<string, unknown>> | undefined;
          if (outputs) setCachedOutputs(outputs);
          if (run.status) {
            runSucceeded = run.status !== "error" && run.status !== "failed" && run.status !== "cancelled";
          }
        } catch {
          /* ignore */
        }
      }
    } catch (err) {
      setLogLines((prev) => [...prev, `[error] ${String(err)}`]);
      toast({ title: "Pipeline failed", description: String(err), tone: "rose" });
    } finally {
      trackProductEvent("pipeline_run_done", {
        feature: "pipeline_builder",
        duration_ms: Date.now() - runStartedAt,
        metadata: { run_id: finishedRunId, success: runSucceeded },
      });
      clearInterval(timer);
      setRunning(false);
      setActiveRunId(null);
    }
  }

  async function handleRun() {
    await executeRun();
  }

  async function handleCancel() {
    if (!activeRunId) return;
    try {
      await pipelinesApi.cancelRun(activeRunId);
      setLogLines((prev) => [...prev, "[pipeline] Cancel requested"]);
      toast({ title: "Stopping pipeline…", tone: "amber" });
    } catch (err) {
      toast({ title: "Cancel failed", description: String(err), tone: "rose" });
    }
  }

  useEffect(() => {
    function onRequestRerun(e: Event) {
      const { id } = (e as CustomEvent).detail;
      const cache = cachedOutputsRef.current;
      if (Object.keys(cache).length === 0) {
        toast({
          title: "Run the full pipeline first",
          description: "Partial re-run needs cached outputs from a prior run.",
          tone: "amber",
        });
        return;
      }
      void executeRun({ runFromNode: id });
    }
    window.addEventListener("pipeline-request-rerun", onRequestRerun);
    return () => window.removeEventListener("pipeline-request-rerun", onRequestRerun);
  });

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
          "shrink-0 h-full border-r border-zinc-800 bg-zinc-950 overflow-y-auto transition-all",
          paletteOpen ? "w-56" : "w-0 overflow-hidden",
        )}
      >
        <div className="p-3 space-y-3">
          <input
            type="text"
            value={pipelineName}
            onChange={(e) => setPipelineName(e.target.value)}
            className="w-full bg-transparent text-[14px] font-semibold text-zinc-100 focus:outline-none border-b border-transparent focus:border-zinc-600 pb-1"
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
                      "w-full text-left px-2 py-1 rounded text-[10px] hover:bg-zinc-800 transition truncate",
                      currentPipelineId === p.id ? "text-violet-300 bg-zinc-800" : "text-zinc-400",
                    )}
                  >
                    {p.name}
                  </button>
                ))
              )}
            </div>
          )}

          {/* Templates gallery */}
          <button
            onClick={() => setTemplatesOpen(!templatesOpen)}
            className="w-full flex items-center gap-1.5 text-[10px] text-zinc-500 hover:text-zinc-300 transition"
          >
            <SquareStack className="h-3 w-3" />
            <span>Templates ({PIPELINE_TEMPLATES.length})</span>
            <ChevronDown className={cn("h-3 w-3 ml-auto transition-transform", templatesOpen && "rotate-180")} />
          </button>

          {templatesOpen && (
            <div className="space-y-1 max-h-48 overflow-y-auto">
              {PIPELINE_TEMPLATES.map((tpl) => (
                <button
                  key={tpl.id}
                  onClick={() => handleLoadTemplate(tpl.id)}
                  className="w-full text-left px-2 py-1.5 rounded-md hover:bg-zinc-800/80 transition border border-transparent hover:border-zinc-700"
                >
                  <div className="text-[11px] font-medium text-zinc-300">{tpl.name}</div>
                  <div className="text-[9px] text-zinc-500 line-clamp-2">{tpl.description}</div>
                  <div className="text-[9px] text-violet-400/80 mt-0.5">
                    {tpl.estCost} · {tpl.estMinutes}
                  </div>
                </button>
              ))}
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
                        className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-left hover:bg-zinc-800/80 transition group cursor-grab active:cursor-grabbing"
                      >
                        <div className={cn("p-1 rounded bg-gradient-to-br text-white shrink-0", meta.accent)}>
                          <Icon className="h-3 w-3" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-[11px] font-medium text-zinc-300 group-hover:text-zinc-100 truncate">
                            {meta.label}
                          </div>
                          <div className="text-[9px] text-zinc-500 truncate">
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

          <div className="text-[10px] text-zinc-500 border-t border-zinc-800 pt-3">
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
            <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="rgba(255,255,255,0.08)" />
            <Controls className="!bg-zinc-900 !border-zinc-700 !shadow-lg [&>button]:!bg-zinc-800 [&>button]:!border-zinc-700 [&>button]:!text-zinc-300 [&>button:hover]:!bg-zinc-700" />
            <MiniMap
              className="!bg-zinc-900/90 !border-zinc-700"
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
              className="pointer-events-auto p-1.5 rounded-md bg-zinc-900/90 ring-1 ring-zinc-700 text-zinc-400 hover:text-zinc-100 transition"
            >
              <ChevronRight className={cn("h-4 w-4 transition-transform", paletteOpen && "rotate-180")} />
            </button>

            {running && (
              <div className="pointer-events-auto flex items-center gap-1.5 bg-blue-500/10 ring-1 ring-blue-500/30 rounded-md px-2.5 py-1">
                <Loader2 className="h-3 w-3 animate-spin text-blue-400" />
                <span className="text-[11px] text-blue-300 font-medium tabular-nums">{elapsedSec}s</span>
              </div>
            )}

            {!running && nodeCount > 0 && (
              <div className="pointer-events-auto flex items-center gap-1.5 bg-zinc-900/90 ring-1 ring-zinc-700 rounded-md px-2.5 py-1">
                <DollarSign className="h-3 w-3 text-emerald-400" />
                <span className="text-[10px] text-zinc-400">
                  {estimate.costLabel} · {estimate.timeLabel} · {estimate.videoOutputs} out
                </span>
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
              <Button variant="secondary" size="sm" onClick={handleExportGraph}><Download className="h-3 w-3 mr-1" />Export JSON</Button>
              <Button variant="secondary" size="sm" onClick={handleSaveToBackend}><CloudUpload className="h-3 w-3 mr-1" />Cloud</Button>
              {running ? (
                <Button variant="secondary" size="sm" onClick={handleCancel} disabled={!activeRunId}>
                  <StopCircle className="h-3 w-3 mr-1" />
                  Stop
                </Button>
              ) : null}
              <Button variant="primary" size="sm" onClick={handleRun} disabled={running || nodeCount === 0}>
                {running ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Play className="h-3 w-3 mr-1" />}
                {running ? "Running..." : "Run"}
              </Button>
            </div>
          </div>

          {/* ── Empty state ────────────────────────────────── */}
          {nodeCount === 0 && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10 px-4 overflow-y-auto py-8">
              <div className="pointer-events-auto w-full max-w-lg space-y-5 text-center">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-200">Start a workflow</h2>
                  <p className="text-[12px] text-zinc-500 mt-1">
                    Pick a template, open a saved pipeline, or drag nodes from the palette.
                  </p>
                </div>

                <div className="text-left space-y-2">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-600 font-semibold px-1">
                    Templates
                  </div>
                  <div className="grid gap-2 sm:grid-cols-1">
                    {PIPELINE_TEMPLATES.map((tpl) => (
                      <button
                        key={tpl.id}
                        type="button"
                        onClick={() => handleLoadTemplate(tpl.id)}
                        className="w-full text-left rounded-lg border border-zinc-800 bg-zinc-900/80 px-3 py-2.5 hover:border-violet-500/40 hover:bg-zinc-800/80 transition"
                      >
                        <div className="text-[12px] font-medium text-zinc-200">{tpl.name}</div>
                        <div className="text-[10px] text-zinc-500 mt-0.5 line-clamp-2">{tpl.description}</div>
                        <div className="text-[9px] text-violet-400/80 mt-1">
                          {tpl.estCost} · {tpl.estMinutes}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="text-left space-y-2">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-600 font-semibold px-1">
                    My workflows
                  </div>
                  {savedPipelines.length === 0 ? (
                    <p className="text-[11px] text-zinc-600 px-1">No saved pipelines yet — build one and use Cloud save.</p>
                  ) : (
                    <div className="space-y-1 max-h-36 overflow-y-auto">
                      {savedPipelines.map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => handleLoadPipeline(p)}
                          className="w-full text-left rounded-md px-3 py-2 text-[11px] text-zinc-300 hover:bg-zinc-800 border border-transparent hover:border-zinc-700 transition truncate"
                        >
                          {p.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {hasLocalDraft && (
                  <button
                    type="button"
                    onClick={handleLoadLocalDraft}
                    className="text-[11px] text-zinc-500 hover:text-violet-300 transition underline underline-offset-4"
                  >
                    Resume unsaved local draft
                  </button>
                )}
              </div>
            </div>
          )}
        </div>

        {/* ── Execution Log Panel ──────────────────────────── */}
        {logOpen && (
          <div className="h-48 shrink-0 border-t border-zinc-800 bg-zinc-950 flex flex-col">
            <div className="flex items-center justify-between px-3 py-1.5 border-b border-zinc-800">
              <div className="flex items-center gap-2">
                <Terminal className="h-3 w-3 text-zinc-500" />
                <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Execution Log</span>
                {running && <Loader2 className="h-3 w-3 animate-spin text-blue-400" />}
              </div>
              <button onClick={() => setLogOpen(false)} className="p-0.5 rounded hover:bg-zinc-800">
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
                        : line.includes("[pipeline]") ? "text-[#1e40af]"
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
